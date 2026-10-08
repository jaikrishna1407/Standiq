"""Canonical adapter for the BIS QCO collector."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from backend.scripts.collectors import qco as legacy_qco


def collect_qco() -> dict[str, Any]:
    retrieved_at = datetime.now(timezone.utc).isoformat()

    pages, records = legacy_qco.collect_pages(retrieved_at)

    discovered = legacy_qco.discover_notifications(records)

    notification_results = legacy_qco.download_notifications(
        discovered,
        retrieved_at,
    )

    payload = {
        "source": "BIS",
        "source_type": "BIS_OFFICIAL",
        "retrieved_at": retrieved_at,
        "pages": pages,
        "records": records,
        "notifications": notification_results,
    }

    return {
        "content": json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
        ),
        "content_type": "application/json",
        "metadata": {
            "source_id": "bis_qco",
            "record_count": len(records),
            "page_count": len(pages),
            "notification_candidates": len(discovered),
            "notification_downloads": sum(
                x.get("status") == "downloaded"
                for x in notification_results
            ),
            "notification_failures": sum(
                x.get("status") == "failed"
                for x in notification_results
            ),
        },
        "parser_version": "1.0",
        "schema_version": "1.0",
        "record_count": len(records),
    }
