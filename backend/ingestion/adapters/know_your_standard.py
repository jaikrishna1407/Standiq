"""Canonical adapter for the BIS Know Your Standard source."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from backend.scripts.collectors import (
    collect_standard_details as legacy_details,
)
from backend.scripts.collectors import (
    collect_standards_catalogue as legacy_catalogue,
)


# Existing verified local BIS details.
LOCAL_DETAILS = Path(
    "backend/data/normalized/standards/"
    "bis_standards_details.json"
)


def _load_existing_details() -> dict[str, dict[str, Any]]:
    """Load previously collected BIS standard details."""

    if not LOCAL_DETAILS.exists():
        return {}

    try:
        data = json.loads(
            LOCAL_DETAILS.read_text(
                encoding="utf-8"
            )
        )
    except Exception:
        return {}

    if not isinstance(data, dict):
        return {}

    return {
        str(key): value
        for key, value in data.items()
        if isinstance(value, dict)
    }


def collect_know_your_standard() -> dict[str, Any]:
    """Collect current BIS catalogue and incrementally refresh details.

    Existing local details are reused. Detail requests are made only
    for standards that are missing from the local verified dataset.
    """

    retrieved_at = datetime.now(
        timezone.utc
    ).isoformat()

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0",
            "Accept": (
                "application/json, text/plain, */*"
            ),
            "Content-Type": "application/json",
            "Origin": (
                "https://standards.bis.gov.in"
            ),
            "Referer": (
                "https://standards.bis.gov.in/"
            ),
        }
    )

    # ---------------------------------------------------------
    # 1. Collect the current BIS catalogue.
    # ---------------------------------------------------------

    catalogue_records: list[dict[str, Any]] = []
    page = 1
    page_count = 0

    while True:
        response = (
            legacy_catalogue.request_page(
                session,
                page,
            )
        )

        page_count += 1

        for raw_record in response.get(
            "data",
            [],
        ):
            record = (
                legacy_catalogue.normalize_record(
                    raw_record
                )
            )

            if record:
                catalogue_records.append(
                    record
                )

        if not response.get(
            "hasMore",
            False,
        ):
            break

        page = int(
            response.get(
                "page",
                page,
            )
        ) + 1

    # Deduplicate by BIS standard ID.
    unique_catalogue: dict[
        str,
        dict[str, Any],
    ] = {}

    for record in catalogue_records:
        standard_id = record.get(
            "standard_id"
        )

        if standard_id is not None:
            unique_catalogue[
                str(standard_id)
            ] = record

    standards = list(
        unique_catalogue.values()
    )

    # ---------------------------------------------------------
    # 2. Load existing verified details.
    # ---------------------------------------------------------

    existing_details = (
        _load_existing_details()
    )

    # ---------------------------------------------------------
    # 3. Fetch details ONLY for missing standards.
    # ---------------------------------------------------------

    details = dict(
        existing_details
    )

    missing_records = [
        record
        for record in standards
        if str(
            record.get("standard_id")
        ) not in details
    ]

    fetched_count = 0
    reused_count = 0
    failed_count = 0

    for record in standards:
        standard_id = record.get(
            "standard_id"
        )

        if standard_id is None:
            continue

        key = str(standard_id)

        if key in existing_details:
            reused_count += 1
            continue

        try:
            detail_payload = (
                legacy_details.fetch_details(
                    session,
                    standard_id,
                )
            )

            details[key] = {
                "standard_id": standard_id,
                "standard_number": record.get(
                    "standard_number"
                ),
                "details": detail_payload,
                "retrieved_at": retrieved_at,
            }

            fetched_count += 1

        except Exception as exc:
            failed_count += 1

            # Preserve failure information in the
            # canonical payload without aborting the
            # entire catalogue ingestion.
            details[key] = {
                "standard_id": standard_id,
                "standard_number": record.get(
                    "standard_number"
                ),
                "details": [],
                "retrieved_at": retrieved_at,
                "error": str(exc),
            }

    # ---------------------------------------------------------
    # 4. Build canonical payload.
    # ---------------------------------------------------------

    payload = {
        "source": {
            "source_id": (
                "bis_know_your_standard"
            ),
            "source_name": (
                "BIS Know Your Standard"
            ),
            "source_url": (
                legacy_catalogue.URL
            ),
            "category": (
                "STANDARD_METADATA"
            ),
            "retrieved_at": retrieved_at,
        },
        "statistics": {
            "catalogue_records": len(
                standards
            ),
            "detail_records": len(
                details
            ),
            "pages": page_count,
            "existing_details_reused": (
                reused_count
            ),
            "new_details_fetched": (
                fetched_count
            ),
            "detail_failures": (
                failed_count
            ),
            "missing_before_fetch": (
                len(missing_records)
            ),
        },
        "standards": standards,
        "details": details,
    }

    return {
        "content": json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
        ),
        "content_type": (
            "application/json"
        ),
        "metadata": {
            "source_id": (
                "bis_know_your_standard"
            ),
            "source_url": (
                legacy_catalogue.URL
            ),
            "page_count": page_count,
            "catalogue_record_count": (
                len(standards)
            ),
            "detail_record_count": (
                len(details)
            ),
            "existing_details_reused": (
                reused_count
            ),
            "new_details_fetched": (
                fetched_count
            ),
            "detail_failures": (
                failed_count
            ),
            "collector": (
                "know_your_standard"
            ),
        },
        "parser_version": "2.0",
        "schema_version": "1.0",
        "record_count": len(standards),
    }