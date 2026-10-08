"""Canonical ingestion foundation for StandIQ."""

from .hashing import sha256_bytes, sha256_file, sha256_text

from .models import (
    DocumentVersion,
    IngestionRun,
    LineageRelation,
    LineageRelationship,
    Manifest,
    RawSnapshot,
    RunStatus,
    SourceDefinition,
    ValidationResult,
    ValidationStatus,
)

from .registry import (
    RegistryError,
    get_source,
    load_registry,
    resolve_collector,
)

from .snapshots import SnapshotStore

from .validation import (
    validate_record_count,
    validate_snapshot,
    validate_source,
    validation_status,
)

__all__ = [
    "DocumentVersion",
    "IngestionRun",
    "LineageRelation",
    "LineageRelationship",
    "Manifest",
    "RawSnapshot",
    "RunStatus",
    "SourceDefinition",
    "ValidationResult",
    "ValidationStatus",
    "RegistryError",
    "SnapshotStore",
    "get_source",
    "load_registry",
    "resolve_collector",
    "sha256_bytes",
    "sha256_file",
    "sha256_text",
    "validate_record_count",
    "validate_snapshot",
    "validate_source",
    "validation_status",
]