"""Canonical ingestion orchestrator for StandIQ."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.ingestion.hashing import sha256_text
from backend.ingestion.lineage import (
    create_document_version,
    write_lineage_record,
)
from backend.ingestion.models import (
    IngestionRun,
    Manifest,
    to_primitive,
    RunStatus,
    ValidationStatus,
)
from backend.ingestion.registry import (
    get_source,
    resolve_collector,
)
from backend.ingestion.snapshots import SnapshotStore
from backend.ingestion.validation import (
    validate_record_count,
    validate_snapshot,
    validate_source,
    validation_status,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(
            to_primitive(value),
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )


def _run_to_dict(run: IngestionRun) -> dict[str, Any]:
    data = asdict(run)

    if isinstance(data.get("status"), RunStatus):
        data["status"] = data["status"].value

    return data


def run_source(
    source_id: str,
    *,
    registry_path: str | Path | None = None,
    storage_root: str | Path | None = None,
    dry_run: bool = True,
) -> IngestionRun:
    """Run one registered source through the canonical ingestion pipeline."""

    if registry_path is None:
        source = get_source(source_id)
    else:
        source = get_source(
            source_id,
            path=registry_path,
        )

    run = IngestionRun(
        run_id=str(uuid.uuid4()),
        source_id=source.source_id,
        dry_run=dry_run,
        collector=source.collector,
    )

    source_results = validate_source(source)

    failed_results = [
        result
        for result in source_results
        if result.status == ValidationStatus.FAILED
    ]

    if failed_results:
        run.status = RunStatus.FAILED
        run.error = "; ".join(
            result.message
            for result in failed_results
        )
        run.completed_at = utc_now()
        return run

    collector = resolve_collector(source)

    if dry_run:
        run.status = RunStatus.PLANNED
        run.completed_at = utc_now()
        return run

    result = collector()

    if not isinstance(result, dict):
        raise TypeError(
            "Canonical ingestion adapter must return a dictionary."
        )

    if "content" not in result:
        raise ValueError(
            "Canonical ingestion adapter result is missing 'content'."
        )

    content = result["content"]

    if isinstance(content, bytes):
        content_bytes = content
        content_text = content.decode("utf-8")
    else:
        content_text = str(content)
        content_bytes = content_text.encode("utf-8")

    content_hash = sha256_text(content_text)

    storage = Path(
        storage_root
        or (
            Path(__file__).resolve().parents[1]
            / "data"
            / "ingestion"
        )
    )

    snapshot_store = SnapshotStore(storage)

    snapshot = snapshot_store.save(
        source_id=source.source_id,
        source_url=source.source_url or "",
        content=content_bytes,
        content_type=str(
            result.get(
                "content_type",
                "application/octet-stream",
            )
        ),
        run_id=run.run_id,
        metadata=result.get("metadata", {}),
    )

    snapshot_results = validate_snapshot(snapshot)

    record_count = result.get("record_count")

    record_results = []

    if record_count is not None:
        records_for_validation = result.get("records")

        if records_for_validation is None:
            records_for_validation = list(
                range(int(record_count))
            )

        record_results.append(
            validate_record_count(
                records_for_validation,
                int(record_count),
            )
        )

    validation_results = (
        snapshot_results + record_results
    )

    overall_status = validation_status(
        validation_results
    )

    if overall_status == ValidationStatus.FAILED:
        run.status = RunStatus.FAILED
        run.snapshot_id = snapshot.snapshot_id
        run.changed = True
        run.error = "; ".join(
            validation.message
            for validation in validation_results
            if validation.status == ValidationStatus.FAILED
        )
        run.completed_at = utc_now()
        return run

    parser_version = str(
        result.get(
            "parser_version",
            "unknown",
        )
    )

    schema_version = str(
        result.get(
            "schema_version",
            "1.0",
        )
    )

    manifest = Manifest(
        manifest_id=str(uuid.uuid4()),
        source_id=source.source_id,
        run_id=run.run_id,
        snapshot_id=snapshot.snapshot_id,
        source_url=source.source_url or "",
        retrieved_at=utc_now(),
        content_hash=content_hash,
        parser_version=parser_version,
        schema_version=schema_version,
        status="validated",
        record_count=record_count,
        validation_status=overall_status,
        metadata=result.get("metadata", {}),
    )

    manifest_path = (
        storage
        / "manifests"
        / source.source_id
        / f"{manifest.manifest_id}.json"
    )

    _write_json(
        manifest_path,
        manifest,
    )

    document_id = str(
        result.get(
            "document_id",
            source.source_id,
        )
    )

    document_version = create_document_version(
        document_id=document_id,
        source_id=source.source_id,
        snapshot=snapshot,
        schema_version=schema_version,
        parser_version=parser_version,
        status="validated",
        record_count=record_count,
        metadata=result.get("metadata", {}),
    )

    lineage_path = (
        storage
        / "lineage"
        / source.source_id
        / f"{document_version.version_id}.json"
    )

    write_lineage_record(
        document_version,
        lineage_path,
    )

    run.snapshot_id = snapshot.snapshot_id
    run.manifest_path = str(manifest_path)
    run.changed = True
    run.status = RunStatus.CHANGED
    run.completed_at = utc_now()

    return run


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Run StandIQ canonical ingestion."
    )

    parser.add_argument(
        "--source",
        required=True,
        help="Registered source ID.",
    )

    parser.add_argument(
        "--execute",
        action="store_true",
        help="Execute collection instead of dry-run.",
    )

    parser.add_argument(
        "--registry",
        default=None,
        help="Optional source registry path.",
    )

    parser.add_argument(
        "--storage-root",
        default=None,
        help="Optional ingestion storage root.",
    )

    args = parser.parse_args()

    run = run_source(
        args.source,
        registry_path=args.registry,
        storage_root=args.storage_root,
        dry_run=not args.execute,
    )

    print(
        json.dumps(
            _run_to_dict(run),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
