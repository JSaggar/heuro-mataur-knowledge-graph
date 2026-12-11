"""Create the 'heuro' database, build the schema, load data/processed CSVs, build the graph.

Run order:  python scripts/normalize.py  ->  python scripts/load_db.py
Re-running is safe: the schema script drops and recreates everything.
"""
import re
from pathlib import Path

import pandas as pd

from db import DB_NAME, query, run_file, run_psql

ROOT = Path(__file__).resolve().parent.parent
PROCESSED = ROOT / "data" / "processed"
SQL = ROOT / "sql"

# Load order matters: parents before children (foreign keys).
TABLES = ["state", "district", "tehsil", "village", "parcel", "owner", "parcel_owner",
          "infrastructure", "climate_observation", "provenance"]


def ensure_database():
    exists = query(f"SELECT 1 AS ok FROM pg_database WHERE datname = '{DB_NAME}'", database="postgres")
    if exists.empty:
        run_psql(["-c", f"CREATE DATABASE {DB_NAME} ENCODING 'UTF8' TEMPLATE template0"], database="postgres")
        print(f"created database {DB_NAME}")


def copy_csv(table):
    """Bulk-load one CSV with psql's \\copy. Empty cells become NULL."""
    path = PROCESSED / f"{table}.csv"
    cols = list(pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns)
    sql = (f"\\copy {table} ({', '.join(cols)}) FROM '{path.as_posix()}' "
           f"WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')")
    run_psql(["-c", sql])


def load_vertices():
    """Split each asset's WKT into its points so SQL can measure distance to every vertex."""
    infra = pd.read_csv(PROCESSED / "infrastructure.csv", dtype=str, encoding="utf-8-sig").fillna("")
    rows = []
    for asset_id, wkt in zip(infra["asset_id"], infra["geom_wkt"]):
        for seq, (lon, lat) in enumerate(re.findall(r"(-?\d+\.?\d*) (-?\d+\.?\d*)", wkt)):
            rows.append(f"{asset_id},{seq},{lat},{lon}")
    csv_text = "asset_id,seq,latitude,longitude\n" + "\n".join(rows) + "\n"
    run_psql(["-c", "\\copy infrastructure_vertex FROM pstdin WITH (FORMAT csv, HEADER true)"],
             stdin_text=csv_text)
    return len(rows)


def main():
    ensure_database()
    run_file(SQL / "01_schema.sql")
    for t in TABLES:
        copy_csv(t)
    n_vertices = load_vertices()
    run_file(SQL / "02_build_graph.sql")

    counts = query(" UNION ALL ".join(
        f"SELECT '{t}' AS table_name, count(*) AS rows FROM {t}"
        for t in TABLES + ["infrastructure_vertex", "kg_node", "kg_edge"]))
    print(counts.to_string(index=False))
    print(f"({n_vertices} vertices loaded)")


if __name__ == "__main__":
    main()
