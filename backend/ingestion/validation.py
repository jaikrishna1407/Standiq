"""Structured validation helpers for ingestion runs."""

from __future__ import annotations

from typing import Any, Iterable

from .hashing import sha256_bytes
from .models import (
    RawSnapshot,
    SourceDefinition,
    ValidationResult,
    ValidationStatus,
)


def required_field(
    value: Any,
    *,
    name: str,
) -> ValidationResult:
    if value is None or (
        isinstance(value, str) and not value.strip()
    ):
        return ValidationResult(
            check="required_field",
            status=ValidationStatus.FAILED,
            message=f"Required field '{name}' is missing.",
            field=name,
            expected="non-empty value",
            actual=value,
        )

    return ValidationResult(
        check="required_field",
        status=ValidationStatus.PASSED,
        message=f"Required field '{name}' is present.",
        field=name,
        expected="non-empty value",
        actual=value,
    )


def validate_source(
    source: SourceDefinition,
) -> list[ValidationResult]:
    checks: list[ValidationResult] = []

    for field_name in (
        "source_id",
        "source_name",
        "official_domain",
        "data_type",
        "collector",
    ):
        checks.append(
            required_field(
                getattr(source, field_name),
                name=field_name,
            )
        )

    return checks


def validate_snapshot(
    snapshot: RawSnapshot,
    content: bytes | None = None,
) -> list[ValidationResult]:
    checks: list[ValidationResult] = [
        required_field(
            snapshot.snapshot_id,
            name="snapshot_id",
        ),
        required_field(
            snapshot.source_id,
            name="source_id",
        ),
        required_field(
            snapshot.source_url,
            name="source_url",
        ),
        required_field(
            snapshot.content_hash,
            name="content_hash",
        ),
        required_field(
            snapshot.storage_path,
            name="storage_path",
        ),
    ]

    if snapshot.byte_size <= 0:
        checks.append(
            ValidationResult(
                check="non_empty_snapshot",
                status=ValidationStatus.FAILED,
                message="Snapshot contains no bytes.",
                field="byte_size",
                expected="> 0",
                actual=snapshot.byte_size,
            )
        )
    else:
        checks.append(
            ValidationResult(
                check="non_empty_snapshot",
                status=ValidationStatus.PASSED,
                message="Snapshot contains content.",
                field="byte_size",
                expected="> 0",
                actual=snapshot.byte_size,
            )
        )

    if content is not None:
        actual_hash = sha256_bytes(content)

        if actual_hash != snapshot.content_hash:
            checks.append(
                ValidationResult(
                    check="hash_consistency",
                    status=ValidationStatus.FAILED,
                    message=(
                        "Snapshot content hash does not "
                        "match stored hash."
                    ),
                    field="content_hash",
                    expected=snapshot.content_hash,
                    actual=actual_hash,
                )
            )
        else:
            checks.append(
                ValidationResult(
                    check="hash_consistency",
                    status=ValidationStatus.PASSED,
                    message=(
                        "Snapshot content hash is consistent."
                    ),
                    field="content_hash",
                    expected=snapshot.content_hash,
                    actual=actual_hash,
                )
            )

    return checks


def validate_record_count(
    records: Iterable[Any],
    expected: int | None = None,
) -> ValidationResult:
    values = list(records)
    actual = len(values)

    if expected is not None and actual != expected:
        return ValidationResult(
            check="record_count",
            status=ValidationStatus.FAILED,
            message=(
                "Record count does not match "
                "the expected count."
            ),
            field="record_count",
            expected=expected,
            actual=actual,
        )

    if actual == 0:
        return ValidationResult(
            check="record_count",
            status=ValidationStatus.WARNING,
            message="No records were produced.",
            field="record_count",
            expected="> 0",
            actual=actual,
        )

    return ValidationResult(
        check="record_count",
        status=ValidationStatus.PASSED,
        message="Record count is valid.",
        field="record_count",
        expected=(
            expected
            if expected is not None
            else "> 0"
        ),
        actual=actual,
    )


def validation_status(
    results: list[ValidationResult],
) -> ValidationStatus:
    if any(
        result.status == ValidationStatus.FAILED
        for result in results
    ):
        return ValidationStatus.FAILED

    if any(
        result.status == ValidationStatus.WARNING
        for result in results
    ):
        return ValidationStatus.WARNING

    return ValidationStatus.PASSED