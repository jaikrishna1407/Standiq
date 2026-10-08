"""Immutable local raw-snapshot storage for the canonical ingestion layer."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .hashing import sha256_bytes
from .models import RawSnapshot


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class SnapshotStore:
    """
    Storage-neutral snapshot store.

    This implementation uses the local filesystem.
    A future R2 implementation can provide the same interface without
    changing the ingestion orchestrator.
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _source_dir(self, source_id: str) -> Path:
        return self.root / "raw" / source_id

    def _snapshot_path(
        self,
        source_id: str,
        snapshot_id: str,
        suffix: str = ".bin",
    ) -> Path:
        return self._source_dir(source_id) / f"{snapshot_id}{suffix}"

    def _metadata_path(self, source_id: str, snapshot_id: str) -> Path:
        return self._source_dir(source_id) / f"{snapshot_id}.json"

    def find_by_hash(
        self,
        source_id: str,
        content_hash: str,
    ) -> RawSnapshot | None:
        source_dir = self._source_dir(source_id)

        if not source_dir.exists():
            return None

        for metadata_path in source_dir.glob("*.json"):
            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError):
                continue

            if metadata.get("content_hash") != content_hash:
                continue

            required = {
                "snapshot_id",
                "source_id",
                "source_url",
                "retrieved_at",
                "content_hash",
                "content_type",
                "storage_path",
                "run_id",
                "byte_size",
            }

            if not required.issubset(metadata):
                continue

            return RawSnapshot(
                snapshot_id=str(metadata["snapshot_id"]),
                source_id=str(metadata["source_id"]),
                source_url=str(metadata["source_url"]),
                retrieved_at=str(metadata["retrieved_at"]),
                content_hash=str(metadata["content_hash"]),
                content_type=str(metadata["content_type"]),
                storage_path=str(metadata["storage_path"]),
                run_id=str(metadata["run_id"]),
                byte_size=int(metadata["byte_size"]),
                metadata=dict(metadata.get("metadata") or {}),
            )

        return None

    def save(
        self,
        *,
        source_id: str,
        source_url: str,
        content: bytes,
        content_type: str,
        run_id: str,
        retrieved_at: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RawSnapshot:
        retrieved_at = retrieved_at or datetime.now(timezone.utc).isoformat()
        content_hash = sha256_bytes(content)

        existing = self.find_by_hash(source_id, content_hash)
        if existing is not None:
            return existing

        snapshot_id = (
            f"{utc_timestamp()}-{content_hash[:16]}"
        )

        source_dir = self._source_dir(source_id)
        source_dir.mkdir(parents=True, exist_ok=True)

        data_path = self._snapshot_path(source_id, snapshot_id)
        metadata_path = self._metadata_path(source_id, snapshot_id)

        # Exclusive creation prevents accidental overwrites.
        with data_path.open("xb") as handle:
            handle.write(content)

        snapshot = RawSnapshot(
            snapshot_id=snapshot_id,
            source_id=source_id,
            source_url=source_url,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            content_type=content_type,
            storage_path=str(data_path),
            run_id=run_id,
            byte_size=len(content),
            metadata=dict(metadata or {}),
        )

        metadata_path.write_text(
            json.dumps(
                {
                    "snapshot_id": snapshot.snapshot_id,
                    "source_id": snapshot.source_id,
                    "source_url": snapshot.source_url,
                    "retrieved_at": snapshot.retrieved_at,
                    "content_hash": snapshot.content_hash,
                    "content_type": snapshot.content_type,
                    "storage_path": snapshot.storage_path,
                    "run_id": snapshot.run_id,
                    "byte_size": snapshot.byte_size,
                    "metadata": snapshot.metadata,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return snapshot