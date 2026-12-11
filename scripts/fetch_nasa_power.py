"""Download NASA POWER daily climate data for the Mataur parcel (Oct 2026).

Saves the API response byte-for-byte (untouched) plus a small provenance file
recording where and when it came from.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

SOURCE_URL = (
    "https://power.larc.nasa.gov/api/temporal/daily/point"
    "?parameters=T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN&community=AG"
    "&longitude=77.7162&latitude=29.1378&start=20261001&end=20261031&format=JSON"
)

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
DATA_FILE = RAW_DIR / "nasa_power_2026_10.json"
META_FILE = RAW_DIR / "nasa_power_2026_10.meta.json"


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    access_date = datetime.now(timezone.utc).isoformat()
    resp = requests.get(SOURCE_URL, timeout=120)

    # Raw bytes, exactly as the server sent them.
    DATA_FILE.write_bytes(resp.content)

    meta = {
        "source": "NASA POWER",
        "source_url": SOURCE_URL,
        "access_date": access_date,
        "http_status": resp.status_code,
    }
    META_FILE.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"HTTP {resp.status_code}; saved {len(resp.content)} bytes to {DATA_FILE}")
    resp.raise_for_status()


if __name__ == "__main__":
    main()
