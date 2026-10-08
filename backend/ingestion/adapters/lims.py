"""Adapter for the existing BIS LIMS collector."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.scripts.collectors import lims as legacy_lims


def collect_lims() -> dict[str, Any]:
    """
    Collect BIS LIMS laboratory data through the existing collector functions.

    This adapter does not call legacy_lims.main(), because that function writes
    directly to the legacy raw/normalized/manifest locations.

    Instead, it reuses the collector's fetching and parsing logic and returns
    the collected pages and records to the canonical ingestion orchestrator.
    """

    raw_pages: list[dict[str, Any]] = []
    all_laboratories: list[dict[str, Any]] = []

    with legacy_lims.requests.Session() as session:
        first_html = legacy_lims.fetch_page(
            session,
            legacy_lims.LABS_URL,
        )

        total_pages = legacy_lims.get_total_pages(first_html)

        raw_pages.append(
            {
                "page": 1,
                "url": legacy_lims.LABS_URL,
                "content": first_html,
            }
        )

        all_laboratories.extend(
            legacy_lims.parse_laboratories(
                first_html,
                1,
            )
        )

        for page_number in range(2, total_pages + 1):
            url = (
                f"{legacy_lims.LABS_URL}"
                f"?page={page_number}"
            )

            legacy_lims.time.sleep(
                legacy_lims.REQUEST_DELAY_SECONDS
            )

            html = legacy_lims.fetch_page(
                session,
                url,
            )

            raw_pages.append(
                {
                    "page": page_number,
                    "url": url,
                    "content": html,
                }
            )

            all_laboratories.extend(
                legacy_lims.parse_laboratories(
                    html,
                    page_number,
                )
            )

    unique_labs: dict[str, dict[str, Any]] = {}

    for laboratory in all_laboratories:
        lab_code = laboratory.get("lab_code")

        if lab_code:
            unique_labs[lab_code] = laboratory

    laboratories = list(unique_labs.values())

    payload = {
        "source": {
            "source_id": "bis_lims",
            "source_name": (
                "BIS Laboratory Information "
                "Management System"
            ),
            "source_url": legacy_lims.LABS_URL,
            "category": "RECOGNIZED",
            "retrieved_at": datetime.now(
                timezone.utc
            ).isoformat(),
        },
        "statistics": {
            "pages": total_pages,
            "records_collected": len(all_laboratories),
            "unique_laboratories": len(laboratories),
        },
        "laboratories": laboratories,
        "raw_pages": raw_pages,
    }

    return {
        "content": json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
        ),
        "content_type": "application/json",
        "metadata": {
            "source_id": "bis_lims",
            "source_url": legacy_lims.LABS_URL,
            "page_count": total_pages,
            "record_count": len(laboratories),
            "raw_page_count": len(raw_pages),
            "collector": "lims",
        },
        "parser_version": "2.0",
        "schema_version": "1.0",
        "record_count": len(laboratories),
    }