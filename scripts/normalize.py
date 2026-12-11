"""Turn the raw downloads in data/raw into clean, linked tables in data/processed.

Inputs (never modified):
  - bhulekh_khatauni_798_transcribed.csv (+ .meta.json)  land record, typed up from the PDF
  - osm_overpass_mataur.json, osm_overpass_water_wide.json  OpenStreetMap features
  - nasa_power_2026_10.json                                daily climate

Outputs (CSV, one per table):
  district, tehsil, village, parcel, owner, parcel_owner,
  infrastructure, climate_observation, provenance

Every value we change on the way in gets a row in provenance.csv:
  what it was (original_value), what it became (normalized_value), and which rule did it.
"""
import json
import math
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

# Parcel location: a single point given in the Heuro challenge brief.
# It is the village centroid, NOT the plot boundary (BhuNaksha polygon not fetched).
PARCEL_LAT, PARCEL_LON = 29.137756, 77.716220
PARCEL_ID = "P_118661_798"  # village code + khasra, the ID style used in the Heuro brief

provenance = []  # filled as we go; written out at the end


def prov(entity, entity_id, field, source, source_url, access_date, original, normalized, rule):
    """Record one 'we got X from here and turned it into Y because of rule Z' row."""
    provenance.append({
        "entity": entity, "entity_id": entity_id, "field": field,
        "source": source, "source_url": source_url, "access_date": access_date,
        "original_value": original, "normalized_value": normalized, "rule": rule,
    })


def load_meta(name):
    return json.loads((RAW / name).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 1. Devanagari -> Latin (simple, approximate transliteration for search/display)
# ---------------------------------------------------------------------------
CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t",
    "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
    "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
VOWELS = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai",
          "ओ": "o", "औ": "au", "ऋ": "ri"}
MATRAS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "ai",
          "ो": "o", "ौ": "au", "ृ": "ri"}
VIRAMA, ANUSVARA, CHANDRABINDU, NUKTA = "्", "ं", "ँ", "़"
WORD_FIXES = {"सिंह": "Singh"}  # common spellings the rules below get wrong


def _translit_word(word):
    if word in WORD_FIXES:
        return WORD_FIXES[word]
    if word.endswith("सिंह") and len(word) > 4:  # joined names like 'सुखवीरसिंह' -> Sukhvirsingh
        return _translit_word(word[:-4]) + "singh"
    # Break the word into syllables: [consonant, vowel, vowel_is_inherent, nasal]
    syl = []
    for ch in word:
        if ch in CONSONANTS:
            syl.append([CONSONANTS[ch], "a", True, ""])
        elif ch in VOWELS:
            syl.append(["", VOWELS[ch], False, ""])
        elif ch in MATRAS and syl:
            syl[-1][1], syl[-1][2] = MATRAS[ch], False
        elif ch == VIRAMA and syl:
            syl[-1][1], syl[-1][2] = "", False
        elif ch in (ANUSVARA, CHANDRABINDU) and syl:
            syl[-1][3] = "n"
        elif ch == NUKTA:
            continue
        else:
            syl.append([ch, "", False, ""])
    # Hindi drops the silent 'a' at the end of a word ("चरन" -> charan, not charana),
    # except after a cluster ending in r/y/v ("पुष्पेन्द्र" -> Pushpendra, but "सलेकचन्द" -> Salekchand) ...
    keeps_a = not syl[-2][1] and syl[-1][0] in ("r", "y", "v") if len(syl) > 1 else True
    if len(syl) > 1 and syl[-1][2] and not syl[-1][3] and not keeps_a:
        syl[-1][1] = ""
    # ... and inside a word between two pronounced vowels (VCaCV -> VCCV), right to left.
    for i in range(len(syl) - 2, 0, -1):
        cur, prev, nxt = syl[i], syl[i - 1], syl[i + 1]
        if cur[2] and cur[1] == "a" and not cur[3] and prev[1] and nxt[1] and nxt[0]:
            cur[1] = ""
    return "".join(cons + vowel + nasal for cons, vowel, _, nasal in syl).capitalize()


def transliterate(text):
    """Approximate Hindi -> Latin, e.g. 'अंकित चौहान' -> 'Ankit Chauhan'."""
    if not text:
        return ""
    return " ".join(_translit_word(w) for w in text.split())


# ---------------------------------------------------------------------------
# 2. Places: state / district / tehsil / village
#    Codes are the ones the Heuro brief lists as pre-verified, cross-checked on Bhulekh.
# ---------------------------------------------------------------------------
BHULEKH = "UP Bhulekh"
BHULEKH_URL = "https://upbhulekh.gov.in/"
BRIEF = "Heuro challenge brief v2"


def build_places(access_date):
    state = pd.DataFrame([{"state_code": "09", "name": "Uttar Pradesh", "name_hi": "उत्तर प्रदेश"}])
    district = pd.DataFrame([{"district_code": "138", "name": "Meerut", "name_hi": "मेरठ",
                              "state_code": "09"}])
    tehsil = pd.DataFrame([{"tehsil_code": "00732", "name": "Sardhana", "name_hi": "सरधना",
                            "district_code": "138"}])
    village = pd.DataFrame([{"village_code": "118661", "name": "Mataur", "name_hi": "मटौर",
                             "pargana": "Daurala", "tehsil_code": "00732",
                             "census_area_ha": 489.94}])
    prov("district", "138", "district_code", BHULEKH, BHULEKH_URL, access_date,
         "Serial 55 | Meerut | 138", "138", "use the 'District Code' column, not the serial number")
    prov("tehsil", "00732", "tehsil_code", BRIEF, "", "", "Sardhana (00732)", "00732",
         "codes kept as text so leading zeros survive")
    prov("village", "118661", "name", BHULEKH, BHULEKH_URL, access_date,
         "मटौर / Mataur (मटौर)-118661 (दौराला)", "Mataur",
         "split 'name-code (pargana)' label; Latin name in title case, Devanagari kept in name_hi")
    prov("village", "118661", "census_area_ha", BRIEF, "", "", "489.94 hectares (4.90 km²)", "489.94",
         "hectare is the canonical area unit")
    return state, district, tehsil, village


# ---------------------------------------------------------------------------
# 3. Parcel + owners (from the khatauni)
# ---------------------------------------------------------------------------
RESIDENCE_WORDS = {"नि.ग्राम", "नि. ग्राम", "ग्रामवासी", "मटौर"}  # all mean "lives in this village"


def parse_owner(line_no, owner_raw):
    """Split 'name / father-or-husband / residence' and pull out honorifics and minors."""
    name, relation, residence = [p.strip() for p in owner_raw.split("/")]
    row = {"line_no": line_no, "owner_raw": owner_raw, "honorific": "", "is_minor": False,
           "age_years": None, "relation_type": "child_or_spouse_of", "guardian_name": ""}

    # Rule: 'श्रीमति' (Smt., married woman) is a title, not part of the name.
    if name.startswith("श्रीमति"):
        row["honorific"] = "Smt"
        name = name.replace("श्रीमति", "", 1).strip()

    # Rule: 'नाबा0 आयु 8 वर्ष' = minor (नाबालिग), age 8 years.
    m = re.search(r"नाबा0\s*आयु\s*(\d+)\s*वर्ष", name)
    if m:
        row["is_minor"], row["age_years"] = True, int(m.group(1))
        name = name[: m.start()].strip()

    # Rule: 'X सं0 Y माता स्वंय' = father X, guardian (संरक्षक) Y who is the mother herself.
    if " सं0 " in relation:
        relation, guardian = relation.split(" सं0 ", 1)
        row["guardian_name"] = re.sub(r"(श्रीमति|माता|स्वंय)", "", guardian).strip()

    # Rule: 'पुत्री X' = daughter of X.
    if relation.startswith("पुत्री"):
        row["relation_type"] = "daughter_of"
        relation = relation.replace("पुत्री", "", 1).strip()

    row["owner_name"] = name
    row["relation_name"] = relation.strip()
    row["residence_raw"] = residence
    row["residence_village_code"] = "118661" if residence in RESIDENCE_WORDS else ""
    return row


def build_parcel_and_owners():
    meta = load_meta("bhulekh_khatauni_798_transcribed.meta.json")
    h, acc = meta["header_facts"], meta["access_date"]

    parcel = pd.DataFrame([{
        "parcel_id": PARCEL_ID, "khasra_no": h["khasra_no"], "khata_no": h["khata_no"],
        "bhulekh_unique_code": h["gata_unique_code"], "village_code": "118661",
        "area": 0.025, "area_unit": "hectare", "area_sq_m": 250.0,
        "land_category": h["land_category"], "fasli_year": 1434,
        "land_revenue_inr": float(h["land_revenue_raw"]),
        "latitude": PARCEL_LAT, "longitude": PARCEL_LON,
        "geometry_status": "estimated",
        "geometry_note": "village centroid from Heuro brief, not the plot boundary; BhuNaksha polygon not fetched",
    }])
    prov("parcel", PARCEL_ID, "area", BHULEKH, BHULEKH_URL, acc, h["total_area_raw"], "0.025 hectare",
         "parse number, unit 'हे0' -> hectare (canonical); also area_sq_m = ha * 10000")
    prov("parcel", PARCEL_ID, "khasra_no", BHULEKH, BHULEKH_URL, acc, "798 : 1186610798000012", "798",
         "split search result 'khasra : unique code'; khasra as text, unique code kept separately")
    prov("parcel", PARCEL_ID, "fasli_year", BHULEKH, BHULEKH_URL, acc, h["fasli_year"], "1434",
         "keep fasli year number; covers 1 Jul 2026 - 30 Jun 2027")
    prov("parcel", PARCEL_ID, "latitude/longitude", BRIEF, "", "", "29.1378° N, 77.7162° E (29.137756, 77.716220)",
         f"{PARCEL_LAT}, {PARCEL_LON}", "approximate village centroid from brief; labelled estimated")

    raw = pd.read_csv(RAW / "bhulekh_khatauni_798_transcribed.csv", dtype=str)
    owners, links = [], []
    for r in raw.itertuples(index=False):
        o = parse_owner(int(r.line_no), r.owner_raw)
        owner_id = f"OWNER_798_{o['line_no']:03d}"
        o.update(owner_id=owner_id, owner_type="individual", owner_name_script="Devanagari",
                 owner_name_latin=transliterate(o["owner_name"]),
                 relation_name_latin=transliterate(o["relation_name"]))
        owners.append(o)

        num, den = (int(x) for x in r.share_raw.split("/"))
        links.append({"parcel_id": PARCEL_ID, "owner_id": owner_id, "share_raw": r.share_raw,
                      "share_num": num, "share_den": den, "share_fraction": num / den,
                      "area_ha": float(r.area_ha_raw), "area_sq_m": round(float(r.area_ha_raw) * 10000, 2)})
        prov("owner", owner_id, "owner_name", BHULEKH, BHULEKH_URL, acc, r.owner_raw,
             f"{o['owner_name']} / {o['owner_name_latin']}",
             "split name/relation/residence; strip honorific & minor note; approximate Latin transliteration")
        prov("parcel_owner", owner_id, "share_fraction", BHULEKH, BHULEKH_URL, acc, r.share_raw,
             f"{num / den:.4f}", "fraction 'n/250' -> decimal")

    owner = pd.DataFrame(owners)
    owner["age_years"] = owner["age_years"].astype("Int64")  # whole years, blank if unknown
    # A guardian who is also an owner on this parcel gets linked by id (useful for the graph).
    by_name = dict(zip(owner["owner_name"], owner["owner_id"]))
    owner["guardian_owner_id"] = owner["guardian_name"].map(by_name).fillna("")
    owner["guardian_name_latin"] = owner["guardian_name"].map(transliterate)

    parcel_owner = pd.DataFrame(links)
    # Sanity checks: shares add to 1 and owner areas add to the parcel area.
    assert abs(parcel_owner["share_fraction"].sum() - 1) < 1e-9, "shares do not add up to 1"
    assert abs(parcel_owner["area_ha"].sum() - 0.025) < 1e-9, "owner areas do not add up"

    cols = ["owner_id", "line_no", "owner_type", "honorific", "owner_name", "owner_name_script",
            "owner_name_latin", "relation_type", "relation_name", "relation_name_latin",
            "is_minor", "age_years", "guardian_name", "guardian_name_latin", "guardian_owner_id",
            "residence_raw", "residence_village_code", "owner_raw"]
    return parcel, owner[cols], parcel_owner


# ---------------------------------------------------------------------------
# 4. Infrastructure from OpenStreetMap, with distance to the parcel point
# ---------------------------------------------------------------------------
def to_xy_km(lat, lon):
    """Flat x/y in km around the parcel (fine for a few km)."""
    x = (lon - PARCEL_LON) * 111.320 * math.cos(math.radians(PARCEL_LAT))
    y = (lat - PARCEL_LAT) * 110.574
    return x, y


def distance_km(element):
    """Shortest distance from the parcel point to a node, or to any segment of a way.
    This is a Python cross-check; the database computes the official number."""
    if "lat" in element:
        return math.hypot(*to_xy_km(element["lat"], element["lon"]))
    pts = [to_xy_km(g["lat"], g["lon"]) for g in element.get("geometry", []) if g]
    best = min(math.hypot(x, y) for x, y in pts)
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):  # closest point on each segment
        dx, dy = x2 - x1, y2 - y1
        seg2 = dx * dx + dy * dy
        t = 0 if seg2 == 0 else max(0, min(1, -(x1 * dx + y1 * dy) / seg2))
        best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return best


def to_wkt(elements):
    """OSM pieces -> one WKT shape: POINT for a node, LINESTRING / MULTILINESTRING for ways."""
    if len(elements) == 1 and "lat" in elements[0]:
        return f"POINT({elements[0]['lon']} {elements[0]['lat']})"
    lines = ["(" + ", ".join(f"{g['lon']} {g['lat']}" for g in e["geometry"] if g) + ")"
             for e in elements if e.get("geometry")]
    return f"LINESTRING{lines[0]}" if len(lines) == 1 else f"MULTILINESTRING({', '.join(lines)})"


def normalize_road_ref(ref):
    """'NH334' / 'NH 334' / 'nh-334' -> 'NH-334'."""
    m = re.match(r"^\s*NH[\s-]*(\d+[A-Z]?)\s*$", ref, re.I)
    return f"NH-{m.group(1).upper()}" if m else ref


def build_infrastructure():
    osm_url = "https://overpass-api.de/api/interpreter"
    feats = []
    for fname in ("osm_overpass_mataur.json", "osm_overpass_water_wide.json"):
        meta = load_meta(fname.replace(".json", ".meta.json"))
        for e in json.loads((RAW / fname).read_text(encoding="utf-8"))["elements"]:
            if e["type"] == "relation":
                continue  # relations came without geometry; their member ways are already here
            feats.append((e, meta["access_date"], fname))

    # Each asset = a test on the OSM tags. Several OSM pieces (ways) can make one asset.
    targets = [
        ("ROAD_NH334", "Road", "NH-334", "NH-58",
         lambda t: t.get("highway") == "trunk" and normalize_road_ref(t.get("ref", "")) == "NH-334"),
        ("RAIL_STN_DRLA", "RailwayStation", "Daurala (DRLA)", "",
         lambda t: t.get("railway") == "station" and t.get("ref") == "DRLA"),
        ("RAIL_EDFC", "RailwayLine", "Eastern Dedicated Freight Corridor", "EDFC",
         lambda t: t.get("railway") == "rail" and "Freight Corridor" in t.get("name", "")),
        ("WATER_KALI_NADI", "WaterBody", "Kali Nadi", "",
         lambda t: t.get("waterway") == "river" and t.get("name") == "Kali Nadi"),
        ("WATER_CANAL_NEAREST", "WaterBody", "Unnamed irrigation canal (nearest mapped)", "",
         lambda t: t.get("waterway") == "canal"),
        ("POWER_MATAUR_SS", "PowerSubstation", "Mataur substation", "",
         lambda t: t.get("power") == "substation" and t.get("name") == "Mataur"),
    ]

    rows = []
    for asset_id, kind, name, alt, test in targets:
        seen, matches = set(), []
        for e, acc, fname in feats:
            if test(e.get("tags", {})) and (e["type"], e["id"]) not in seen:
                seen.add((e["type"], e["id"]))
                matches.append((distance_km(e), e, acc, fname))
        if not matches:
            continue
        matches.sort(key=lambda m: m[0])
        if asset_id == "WATER_CANAL_NEAREST":
            matches = matches[:1]  # canals are unnamed: keep only the closest piece
        dist, nearest, acc, fname = matches[0]
        t = nearest.get("tags", {})
        rows.append({
            "asset_id": asset_id, "asset_type": kind, "name": name, "alt_name": alt,
            "osm_ref_raw": t.get("ref", ""), "osm_name_raw": t.get("name", ""),
            "osm_ids": ";".join(f"{m[1]['type']}/{m[1]['id']}" for m in matches),
            "osm_piece_count": len(matches),
            "distance_km_python": round(dist, 3),
            "attributes": (f"voltage {t['voltage']} V" if kind == "PowerSubstation"
                           else f"usage {t['usage']}" if "usage" in t else ""),
            "status": "verified (OSM)",
            "geom_wkt": to_wkt([m[1] for m in matches]),
        })
        if asset_id == "ROAD_NH334":
            prov("infrastructure", asset_id, "name", "OpenStreetMap (Overpass)", osm_url, acc,
                 f"NH-58 / {t.get('ref', '')}", "NH-334 (alt: NH-58)",
                 "road ref -> 'NH-<number>'; old designation NH-58 kept as alias (per brief; OSM has no NH-58 tag)")
        prov("infrastructure", asset_id, "geometry", "OpenStreetMap (Overpass)", osm_url, acc,
             f"{len(matches)} OSM piece(s) from {fname}", "one WKT shape",
             "merge OSM ways of one asset; WGS84 lon/lat")

    rows.append({"asset_id": "WATER_MATAUR_CANAL", "asset_type": "WaterBody",
                 "name": "Mataur Canal / Daurala Distributary", "alt_name": "",
                 "osm_ref_raw": "", "osm_name_raw": "", "osm_ids": "", "osm_piece_count": 0,
                 "distance_km_python": None, "attributes": "",
                 "status": "unknown: named in brief, not found in OSM within 8 km", "geom_wkt": ""})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 5. Climate (NASA POWER daily)
# ---------------------------------------------------------------------------
def build_climate():
    meta = load_meta("nasa_power_2026_10.meta.json")
    d = json.loads((RAW / "nasa_power_2026_10.json").read_text(encoding="utf-8"))
    p, fill = d["properties"]["parameter"], d["header"]["fill_value"]

    def clean(v):  # Rule: NASA uses -999 for "missing" -> store as empty (null)
        return None if v == fill else v

    rows = []
    for day in sorted(p["T2M"]):
        solar_mj = clean(p["ALLSKY_SFC_SW_DWN"][day])
        rows.append({
            "observation_id": f"NASA_POWER_{day}", "parcel_id": PARCEL_ID,
            "source": "NASA POWER", "observation_date": f"{day[:4]}-{day[4:6]}-{day[6:]}",
            "temp_c": clean(p["T2M"][day]),
            "precip_mm": clean(p["PRECTOTCORR"][day]),
            "solar_mj_m2": solar_mj,
            # Rule: 1 kWh = 3.6 MJ, so MJ/m2/day / 3.6 = kWh/m2/day
            "solar_kwh_m2": None if solar_mj is None else round(solar_mj / 3.6, 3),
            "land_cover": None, "ndvi": None,  # AppEEARS/GIBS not acquired (needs Earthdata login)
        })
    df = pd.DataFrame(rows)
    for field, orig, new, rule in [
        ("observation_date", "20261001", "2026-10-01", "YYYYMMDD -> ISO date"),
        ("temp_c / precip_mm / solar", "-999.0", "NULL", "NASA fill value -> explicit null (none in Oct 2026)"),
        ("solar_kwh_m2", f"{p['ALLSKY_SFC_SW_DWN']['20261001']} MJ/m^2/day",
         f"{round(p['ALLSKY_SFC_SW_DWN']['20261001'] / 3.6, 3)} kWh/m^2/day", "divide by 3.6"),
    ]:
        prov("climate_observation", "NASA_POWER_202610xx", field, "NASA POWER", meta["source_url"],
             meta["access_date"], orig, new, rule)
    return df


# ---------------------------------------------------------------------------
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    acc = load_meta("bhulekh_khatauni_798.meta.json")["access_date"]
    state, district, tehsil, village = build_places(acc)
    parcel, owner, parcel_owner = build_parcel_and_owners()
    tables = {
        "state": state, "district": district, "tehsil": tehsil, "village": village,
        "parcel": parcel, "owner": owner, "parcel_owner": parcel_owner,
        "infrastructure": build_infrastructure(), "climate_observation": build_climate(),
    }
    tables["provenance"] = pd.DataFrame(provenance)
    for name, df in tables.items():
        # utf-8-sig so Excel shows the Hindi text correctly
        df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8-sig")
        print(f"{name:20s} {len(df):3d} rows")


if __name__ == "__main__":
    main()
