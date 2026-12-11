# Normalization rules

These rules are applied by `scripts/normalize.py`, which turns `data/raw/` into `data/processed/`.
The raw files are never edited. Every change is logged in `data/processed/provenance.csv`, which records the original value, the new value and which rule changed it.

## Places
| # | Rule | Example |
|---|------|---------|
| P1 | The district key is Bhulekh's **District Code**, not the serial number in its list | `55 \| Meerut \| 138` → `district_code = 138` |
| P2 | Codes are stored as text so leading zeros survive (state 09, tehsil 00732, from the brief) | Sardhana → `00732` |
| P3 | Village labels are split into name, code and pargana | `Mataur (मटौर)-118661 (दौराला)` → name Mataur, code 118661, pargana Daurala |

## Parcel
| # | Rule | Example |
|---|------|---------|
| L1 | The parcel ID is `P_<village code>_<khasra>`, the style used in the brief. Bhulekh's unique gata code is kept in its own column | `P_118661_798`; `1186610798000012` |
| L2 | Hectare is the main area unit, and square metres = ha × 10,000 | `0.025000 हे0` → 0.025 ha, 250 m² |
| L3 | The fasli (revenue) year is kept as a number, and its date range is noted | 1434 = 1 Jul 2026 – 30 Jun 2027 |
| L4 | The location is the village centroid from the brief, with `geometry_status = estimated`. BhuNaksha returned 403 Forbidden, so we have no plot polygon | 29.137756, 77.716220 |

## Owners (from the khatauni)
| # | Rule | Example |
|---|------|---------|
| O1 | Each owner line is split on `/` into **name / father-or-husband / residence** | `भूप सिंह / सलेकचन्द / ग्रामवासी` |
| O2 | The title `श्रीमति` (Smt.) is moved to an `honorific` column and taken out of the name | `श्रीमति शान्ति देवी` → honorific Smt, name शान्ति देवी |
| O3 | `नाबा0 आयु N वर्ष` means a minor aged N, giving `is_minor = true` and `age_years = N` | `अवंतिका नाबा0 आयु 8 वर्ष` → minor, 8 |
| O4 | `X सं0 Y माता स्वंय` means father X and guardian Y (the mother herself). If the guardian is also an owner, the two are linked by `guardian_owner_id` | guardian Anuradha Chauhan = owner 13 |
| O5 | `पुत्री X` means daughter of X (`relation_type = daughter_of`). Other lines say only "child or spouse of" | `पुत्री ब्रजभूषण` |
| O6 | `नि.ग्राम`, `नि. ग्राम`, `ग्रामवासी` and `मटौर` all mean "lives in this village" and map to village 118661 | |
| O7 | Names get an approximate Latin spelling for search and display. The Hindi is the official version | `अंकित चौहान` → Ankit Chauhan |
| O8 | Shares `n/250` become `share_num`, `share_den` and `share_fraction`. A check fails the run if the shares don't add up to 1 or the owner areas don't add up to 0.025 ha | `62/250` → 0.248 |
| O9 | Every owner is `owner_type = individual` (there are no companies or trusts on this plot) | |

## Infrastructure (OpenStreetMap)
| # | Rule | Example |
|---|------|---------|
| I1 | Highway numbers are written as `NH-<number>` | `NH334`, `NH 334` → `NH-334` |
| I2 | NH-334 is stored with the alias **NH-58**, following the Heuro brief and the 2010 highway renumbering. OSM's tags don't confirm this alias | |
| I3 | Many small OSM pieces (ways) of one road, railway or river are combined into a single feature, and all their IDs are kept in `osm_ids` | 7 pieces → NH-334 |
| I4 | Distance is computed in SQL (`earthdistance`, from the parcel point to the nearest vertex of the asset) and checked against Python (point to nearest segment). They agree within about 30 m | NH-334: 251 m (SQL) vs 245 m |
| I5 | The canals are unnamed, so we keep only the nearest one. Anything named "Mataur Canal / Daurala Distributary" is recorded as **not found in OSM within 8 km**. We do not invent it | |

## Climate (NASA POWER)
| # | Rule | Example |
|---|------|---------|
| C1 | `-999` is NASA's code for "missing" and becomes empty (null). There were none in October 2026 | |
| C2 | Dates `YYYYMMDD` become `YYYY-MM-DD` | `20261001` → `2026-10-01` |
| C3 | Sunlight is in MJ/m²/day. Dividing by 3.6 gives kWh/m²/day, and both columns are kept | 19.67 MJ → 5.464 kWh |
| C4 | Column names are made readable: T2M → `temp_c`, PRECTOTCORR → `precip_mm`, ALLSKY_SFC_SW_DWN → `solar_mj_m2` / `solar_kwh_m2` | |

## Known gaps
- The owner table was **typed by hand** from the khatauni, because the PDF is a scanned image. Check 2–3 rows against the PDF.
- The plot boundary from BhuNaksha hasn't been fetched yet, so the parcel is a single point.
