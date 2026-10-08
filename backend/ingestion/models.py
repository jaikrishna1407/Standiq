"""Typed, storage-neutral records used by the canonical ingestion layer."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunStatus(str, Enum):
    PLANNED = "planned"
    RUNNING = "running"
    UNCHANGED = "unchanged"
    CHANGED = "changed"
    FAILED = "failed"


class ValidationStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"


class LineageRelation(str, Enum):
    SUPERSEDES = "SUPERSEDES"
    AMENDS = "AMENDS"
    CORRIGENDUM_OF = "CORRIGENDUM_OF"
    EXTENDS = "EXTENDS"
    EXEMPTS = "EXEMPTS"
    DERIVED_FROM = "DERIVED_FROM"


@dataclass(frozen=True)
class SourceDefinition:
    source_id: str
    source_name: str
    source_type: str
    official_domain: str
    data_type: str
    access_method: str
    update_frequency: str
    enabled: bool
    collector: str
    source_url: str | None = None
    parser: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionRun:
    run_id: str
    source_id: str
    started_at: str = field(default_factory=utc_now)
    completed_at: str | None = None
    status: RunStatus = RunStatus.PLANNED
    dry_run: bool = False
    collector: str | None = None
    snapshot_id: str | None = None
    manifest_path: str | None = None
    changed: bool | None = None
    error: str | None = None


@dataclass(frozen=True)
class RawSnapshot:
    snapshot_id: str
    source_id: str
    source_url: str
    retrieved_at: str
    content_hash: str
    content_type: str
    storage_path: str
    run_id: str
    byte_size: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Manifest:
    manifest_id: str
    source_id: str
    run_id: str
    snapshot_id: str
    source_url: str
    retrieved_at: str
    content_hash: str
    parser_version: str
    schema_version: str
    status: str
    record_count: int | None
    validation_status: ValidationStatus
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationResult:
    check: str
    status: ValidationStatus
    message: str
    field: str | None = None
    expected: Any = None
    actual: Any = None


@dataclass(frozen=True)
class DocumentVersion:
    version_id: str
    document_id: str
    source_id: str
    snapshot_id: str
    content_hash: str
    schema_version: str
    parser_version: str
    status: str
    effective_from: str | None = None
    effective_to: str | None = None
    parent_version_id: str | None = None
    record_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LineageRelationship:
    relationship_id: str
    relation: LineageRelation
    from_version_id: str
    to_version_id: str
    source_id: str
    evidence_snapshot_id: str
    created_at: str = field(default_factory=utc_now)
    reason: str | None = None


def to_primitive(value: Any) -> Any:
    """Serialize dataclasses/enums recursively without a persistence dependency."""
    if isinstance(value, Enum):
        return value.value
    if hasattr(value, "__dataclass_fields__"):
        return {key: to_primitive(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): to_primitive(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_primitive(item) for item in value]
    return value
