"""Canonical adapter for BIS Hallmarking data sources."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

import requests
from bs4 import BeautifulSoup


ACTIVE_URL = (
    "https://huid.manakonline.in/MANAK/AHCListForWebsite"
)

SUSPENDED_URL = (
    "https://huid.manakonline.in/MANAK/"
    "AHCSuspendCancelledAppsForWebsite"
)


def _clean(value: str) -> str:
    """Normalize whitespace in scraped text."""

    return re.sub(r"\s+", " ", value or "").strip()


def _cells(row: Any) -> list[str]:
    """Return normalized cell text from an HTML table row."""

    return [
        _clean(cell.get_text(" ", strip=True))
        for cell in row.find_all(["th", "td"])
    ]


def _parse_active(html: str) -> list[dict[str, Any]]:
    """Parse the active AHC registry."""

    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")

    if table is None:
        return []

    rows = table.find_all("tr")
    records: list[dict[str, Any]] = []

    for row in rows[1:]:
        values = _cells(row)

        if len(values) < 4:
            continue

        records.append(
            {
                "sl_no": values[0],
                "ahc_details": values[1],
                "contact_person_details": values[2],
                "status": values[3],
                "registry_status": "operative",
            }
        )

    return records


def _parse_suspended(html: str) -> list[dict[str, Any]]:
    """Parse the suspended/cancelled AHC registry."""

    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")

    if not tables:
        return []

    # The first table is the actual suspended/cancelled registry.
    table = tables[0]

    rows = table.find_all("tr")
    records: list[dict[str, Any]] = []

    for row in rows[1:]:
        values = _cells(row)

        if len(values) < 8:
            continue

        records.append(
            {
                "sl_no": values[0],
                "recognition_no": values[1],
                "ahc_name_address": values[2],
                "region": values[3],
                "center_type": values[4],
                "suspended_cancelled_date": values[5],
                "current_status": values[6],
                "activity_log": values[7],
                "registry_status": "suspended_or_cancelled",
            }
        )

    return records


def _fetch(
    session: requests.Session,
    url: str,
) -> str:
    """Fetch an official BIS/HUID page."""

    response = session.get(
        url,
        timeout=60,
    )

    response.raise_for_status()

    return response.text


def collect_hallmarking() -> dict[str, Any]:
    """Collect the official BIS Hallmarking AHC registries."""

    retrieved_at = datetime.now(
        timezone.utc
    ).isoformat()

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0",
            "Accept": (
                "text/html,application/xhtml+xml,"
                "application/xml;q=0.9,*/*;q=0.8"
            ),
        }
    )

    active_html = _fetch(
        session,
        ACTIVE_URL,
    )

    suspended_html = _fetch(
        session,
        SUSPENDED_URL,
    )

    active_records = _parse_active(
        active_html
    )

    suspended_records = _parse_suspended(
        suspended_html
    )

    payload = {
        "source": {
            "source_id": "bis_hallmarking",
            "source_name": "BIS Hallmarking",
            "retrieved_at": retrieved_at,
        },
        "registries": {
            "active": active_records,
            "suspended_cancelled": suspended_records,
        },
        "statistics": {
            "active_records": len(active_records),
            "suspended_cancelled_records": len(
                suspended_records
            ),
            "total_records": (
                len(active_records)
                + len(suspended_records)
            ),
        },
    }

    return {
        "content": json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
        ),
        "content_type": "application/json",
        "metadata": {
            "source_id": "bis_hallmarking",
            "source_urls": [
                ACTIVE_URL,
                SUSPENDED_URL,
            ],
            "active_records": len(active_records),
            "suspended_cancelled_records": len(
                suspended_records
            ),
            "collector": "hallmarking",
        },
        "parser_version": "1.0",
        "schema_version": "1.0",
        "record_count": (
            len(active_records)
            + len(suspended_records)
        ),
    }