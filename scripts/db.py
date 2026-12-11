"""Tiny helper to talk to PostgreSQL through the psql command-line tool.

Why psql instead of a Python driver: it ships with PostgreSQL, so nothing extra to install.
Connection settings come from environment variables (defaults below). The password is never
in this code: psql reads it from the user's own pgpass file
(%APPDATA%/postgresql/pgpass.conf on Windows, ~/.pgpass on Linux/macOS).
"""
import io
import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd

DB_NAME = os.environ.get("PGDATABASE", "heuro")
CONN_ENV = {
    "PGHOST": os.environ.get("PGHOST", "localhost"),
    "PGPORT": os.environ.get("PGPORT", "5432"),
    "PGUSER": os.environ.get("PGUSER", "postgres"),
    "PGCLIENTENCODING": "UTF8",
}


def psql_path():
    """Find psql on PATH, or in the default Windows install folder."""
    found = shutil.which("psql")
    if found:
        return found
    for exe in sorted(Path("C:/Program Files/PostgreSQL").glob("*/bin/psql.exe"), reverse=True):
        return str(exe)
    raise FileNotFoundError("psql not found: install PostgreSQL or add its bin folder to PATH")


def run_psql(args, database=DB_NAME, stdin_text=None):
    """Run psql with the given arguments; stop on the first SQL error."""
    cmd = [psql_path(), "-X", "-w", "-v", "ON_ERROR_STOP=1", "-d", database, *args]
    env = {**os.environ, **CONN_ENV}
    res = subprocess.run(cmd, input=stdin_text, capture_output=True, text=True,
                         encoding="utf-8", env=env)
    if res.returncode != 0:
        raise RuntimeError(f"psql failed ({' '.join(args[:2])}):\n{res.stderr.strip()}")
    return res.stdout


def run_file(sql_file, database=DB_NAME):
    return run_psql(["-q", "-f", str(sql_file)], database)


def query(sql, database=DB_NAME):
    """Run one SELECT and return the result as a pandas DataFrame."""
    out = run_psql(["--csv", "-c", sql], database)
    return pd.read_csv(io.StringIO(out), dtype=str, keep_default_na=False) if out.strip() else pd.DataFrame()
