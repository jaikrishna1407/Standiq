#!/usr/bin/env python3
"""
restore_production_data.py — Production-safe dataset restoration and download script.

Ensures that the authoritative BIS datasets are present before FastAPI starts:
1. bis_standards_master.json (via local .gz decompress, STANDARDS_MASTER_URL, or build fallback)
2. standard_qco_links.json (via local file or .gz)
3. structured_lims_lookup.sqlite3 (via LIMS_DB_URL or local presence)

Safe to run multiple times (idempotent).
"""

from __future__ import annotations

import gzip
import hashlib
import os
import shutil
import sys
import urllib.request
from pathlib import Path


CHUNK_SIZE = 8 * 1024 * 1024  # 8 MB

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
NORMALIZED_DIR = DATA_DIR / "normalized"
STANDARDS_DIR = NORMALIZED_DIR / "standards"
PROCESSED_DIR = DATA_DIR / "processed"

STANDARDS_MASTER_PATH = STANDARDS_DIR / "bis_standards_master.json"
STANDARDS_MASTER_GZ_PATH = STANDARDS_DIR / "bis_standards_master.json.gz"
QCO_LINKS_PATH = STANDARDS_DIR / "standard_qco_links.json"
QCO_LINKS_GZ_PATH = STANDARDS_DIR / "standard_qco_links.json.gz"
LIMS_DB_PATH = PROCESSED_DIR / "structured_lims_lookup.sqlite3"


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, dest: Path, expected_sha: str | None = None) -> bool:
    """Stream-download url to dest with progress and optional checksum."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_suffix(".download.tmp")
    print(f"Downloading from {url} to {dest}...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "StandIQ-Production-Build/1.0"})
        with urllib.request.urlopen(req) as resp, tmp_path.open("wb") as out_fh:
            total_str = resp.headers.get("Content-Length", "")
            total = int(total_str) if total_str.isdigit() else None
            downloaded = 0
            while True:
                chunk = resp.read(CHUNK_SIZE)
                if not chunk:
                    break
                out_fh.write(chunk)
                downloaded += len(chunk)
                if total:
                    pct = (downloaded * 100) // total
                    print(f"\r  {downloaded / 1_048_576:.1f} MB / {total / 1_048_576:.1f} MB ({pct}%)", end="", flush=True)
                else:
                    print(f"\r  {downloaded / 1_048_576:.1f} MB", end="", flush=True)
        print()

        if expected_sha:
            actual_sha = sha256_of_file(tmp_path)
            if actual_sha.lower() != expected_sha.lower():
                print(f"Checksum mismatch for {dest}! Expected {expected_sha}, got {actual_sha}", file=sys.stderr)
                tmp_path.unlink(missing_ok=True)
                return False

        tmp_path.rename(dest)
        return True
    except Exception as exc:
        print(f"Download failed for {url}: {exc}", file=sys.stderr)
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return False


def decompress_gzip(gz_path: Path, dest_path: Path) -> bool:
    """Decompress a .gz file to dest_path."""
    if not gz_path.is_file():
        return False
    print(f"Restoring {dest_path.name} from compressed archive {gz_path.name}...")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(".restore.tmp")
    try:
        with gzip.open(gz_path, "rb") as f_in, tmp_path.open("wb") as f_out:
            shutil.copyfileobj(f_in, f_out, length=CHUNK_SIZE)
        tmp_path.rename(dest_path)
        size_mb = dest_path.stat().st_size / 1_048_576
        print(f"Successfully restored {dest_path.name} ({size_mb:.1f} MB)")
        return True
    except Exception as exc:
        print(f"Failed to decompress {gz_path}: {exc}", file=sys.stderr)
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return False


def ensure_standards_master() -> bool:
    """Ensure bis_standards_master.json is present and non-empty."""
    if STANDARDS_MASTER_PATH.is_file() and STANDARDS_MASTER_PATH.stat().st_size > 1024:
        size_mb = STANDARDS_MASTER_PATH.stat().st_size / 1_048_576
        print(f"Standards master present: {STANDARDS_MASTER_PATH} ({size_mb:.1f} MB)")
        return True

    # 1. Try local .gz archive
    if STANDARDS_MASTER_GZ_PATH.is_file():
        if decompress_gzip(STANDARDS_MASTER_GZ_PATH, STANDARDS_MASTER_PATH):
            return True

    # 2. Try remote URL if configured
    master_url = os.environ.get("STANDARDS_MASTER_URL", "").strip()
    if master_url:
        master_sha = os.environ.get("STANDARDS_MASTER_SHA256", "").strip() or None
        if master_url.endswith(".gz"):
            tmp_gz = STANDARDS_MASTER_GZ_PATH
            if download_file(master_url, tmp_gz, master_sha):
                return decompress_gzip(tmp_gz, STANDARDS_MASTER_PATH)
        else:
            if download_file(master_url, STANDARDS_MASTER_PATH, master_sha):
                return True

    # 3. Check if catalogue or other source files exist to build it
    catalogue_file = STANDARDS_DIR / "bis_standards_catalogue.json"
    if catalogue_file.is_file():
        try:
            print("Attempting to build standards master from catalogue...")
            from scripts.build_standards_master import main as build_master
            build_master()
            if STANDARDS_MASTER_PATH.is_file():
                return True
        except Exception as exc:
            print(f"Failed to build master from catalogue: {exc}")

    print("WARNING: bis_standards_master.json could not be restored.", file=sys.stderr)
    return False


def ensure_qco_links() -> bool:
    """Ensure standard_qco_links.json is present."""
    if QCO_LINKS_PATH.is_file() and QCO_LINKS_PATH.stat().st_size > 100:
        return True

    if QCO_LINKS_GZ_PATH.is_file():
        return decompress_gzip(QCO_LINKS_GZ_PATH, QCO_LINKS_PATH)

    qco_url = os.environ.get("QCO_LINKS_URL", "").strip()
    if qco_url:
        return download_file(qco_url, QCO_LINKS_PATH)

    return False


def ensure_lims_db() -> bool:
    """Ensure structured_lims_lookup.sqlite3 is present or downloaded."""
    if LIMS_DB_PATH.is_file() and LIMS_DB_PATH.stat().st_size > 1024:
        size_mb = LIMS_DB_PATH.stat().st_size / 1_048_576
        print(f"LIMS database present: {LIMS_DB_PATH} ({size_mb:.1f} MB)")
        return True

    lims_url = os.environ.get("LIMS_DB_URL", "").strip()
    if lims_url:
        lims_sha = os.environ.get("LIMS_DB_SHA256", "").strip() or None
        return download_file(lims_url, LIMS_DB_PATH, lims_sha)

    print("Note: LIMS database not found and LIMS_DB_URL not set (LIMS lookups will be empty).")
    return False


def ensure_production_datasets() -> dict[str, bool]:
    """Top-level entry point to restore all necessary production datasets."""
    STANDARDS_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    status = {
        "standards_master": ensure_standards_master(),
        "qco_links": ensure_qco_links(),
        "lims_db": ensure_lims_db(),
    }
    return status


def main() -> int:
    print("=== StandIQ Production Dataset Restoration ===")
    status = ensure_production_datasets()
    print("Restore summary:", status)
    if not status["standards_master"]:
        print("ERROR: Standards master dataset is missing!", file=sys.stderr)
        return 1
    print("All required datasets verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
