"""Lineage records for immutable ingestion versions."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from .models import (
    DocumentVersion,
    LineageRelation,
    LineageRelationship,
    RawSnapshot,
)


def create_document_version(
    *,
    document_id: str,
    source_id: str,
    snapshot: RawSnapshot,
    schema_version: str,
    parser_version: str,
    status: str = "pending_verification",
    effective_from: str | None = None,
    effective_to: str | None = None,
    parent_version_id: str | None = None,
    record_count: int | None = None,
    metadata: dict | None = None,
) -> DocumentVersion:
    return DocumentVersion(
        version_id=str(uuid4()),
        document_id=document_id,
        source_id=source_id,
        snapshot_id=snapshot.snapshot_id,
        content_hash=snapshot.content_hash,
        schema_version=schema_version,
        parser_version=parser_version,
        status=status,
        effective_from=effective_from,
        effective_to=effective_to,
        parent_version_id=parent_version_id,
        record_count=record_count,
        metadata=dict(metadata or {}),
    )


def create_relationship(
    *,
    relation: LineageRelation,
    from_version_id: str,
    to_version_id: str,
    source_id: str,
    evidence_snapshot_id: str,
    reason: str | None = None,
) -> LineageRelationship:
    return LineageRelationship(
        relationship_id=str(uuid4()),
        relation=relation,
        from_version_id=from_version_id,
        to_version_id=to_version_id,
        source_id=source_id,
        evidence_snapshot_id=evidence_snapshot_id,
        reason=reason,
    )


def write_lineage_record(
    record: DocumentVersion | LineageRelationship,
    output_path: str | Path,
) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if hasattr(record, "__dataclass_fields__"):
        from .models import to_primitive

        payload = to_primitive(record)
    else:
        raise TypeError("Lineage record must be a supported dataclass.")

    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                payload,
                ensure_ascii=False,
            )
            + "\n"
        )