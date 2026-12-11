"""Download OpenStreetMap features around the Mataur parcel via the Overpass API.

Fetches major roads, railway lines and stations, and waterways within 3 km of the
parcel, and saves the API response byte-for-byte plus a provenance file.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
LAT, LON, RADIUS_M = 29.137756, 77.716220, 3000

QUERY = f"""[out:json][timeout:120];
(
  way(around:{RADIUS_M},{LAT},{LON})["highway"~"^(motorway|trunk|primary)$"];
  way(around:{RADIUS_M},{LAT},{LON})["railway"="rail"];
  node(around:{RADIUS_M},{LAT},{LON})["railway"="station"];
  way(around:{RADIUS_M},{LAT},{LON})["railway"="station"];
  way(around:{RADIUS_M},{LAT},{LON})["waterway"~"^(canal|drain|river)$"];
);
out geom tags;"""

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
DATA_FILE = RAW_DIR / "osm_overpass_mataur.json"
META_FILE = RAW_DIR / "osm_overpass_mataur.meta.json"


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    access_date = datetime.now(timezone.utc).isoformat()
    resp = requests.post(
        OVERPASS_URL,
        data={"data": QUERY},
        headers={"User-Agent": "heuro-takehome-data-fetch/1.0"},
        timeout=180,
    )

    # Raw bytes, exactly as the server sent them.
    DATA_FILE.write_bytes(resp.content)

    meta = {
        "source": "OpenStreetMap via Overpass API",
        "source_url": OVERPASS_URL,
        "query": QUERY,
        "access_date": access_date,
        "http_status": resp.status_code,
        "license": "ODbL 1.0 (c) OpenStreetMap contributors",
    }
    META_FILE.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"HTTP {resp.status_code}; saved {len(resp.content)} bytes to {DATA_FILE}")
    resp.raise_for_status()


if __name__ == "__main__":
    main()
