"""Create and populate the versioned Qdrant collection from local BIS chunks.

The script never contacts Firebase.

Embedding strategy:
- Reuse existing local embeddings whenever chunk_id matches.
- Generate embeddings only for missing chunks.
- Upload all knowledge chunks to Qdrant using deterministic UUIDs.
- Save a checkpoint after every successfully acknowledged batch.
- Automatically retry transient Qdrant connection failures.
- Recreate the Qdrant client after connection failures.
- Safe to resume after interruption.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import ijson
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.embedding_runtime import (
    EMBEDDING_DIMENSIONS,
    load_embedding_model,
)


CHUNKS = (
    ROOT
    / "data"
    / "processed"
    / "knowledge_chunks.json"
)

EXISTING_EMBEDDINGS = (
    ROOT
    / "data"
    / "processed"
    / "local_knowledge_embeddings.jsonl"
)

CHECKPOINT = (
    ROOT
    / "data"
    / "manifests"
    / "qdrant_upload_checkpoint.json"
)

DEFAULT_COLLECTION = "bis_knowledge_v1"

BATCH_SIZE = 32

MAX_UPLOAD_RETRIES = 8

RETRY_BASE_SECONDS = 5

QDRANT_TIMEOUT = 180

POINT_NAMESPACE = uuid.UUID(
    "1d0ad988-74ce-5bd9-99de-1f8ff941ce6e"
)


def chunk_hash() -> str:
    """Return SHA256 of the complete knowledge chunk file."""

    digest = hashlib.sha256()

    with CHUNKS.open("rb") as handle:
        for block in iter(
            lambda: handle.read(1024 * 1024),
            b"",
        ):
            digest.update(block)

    return digest.hexdigest()


def point_id(chunk_id: str) -> str:
    """Return a deterministic UUID for a chunk."""

    return str(
        uuid.uuid5(
            POINT_NAMESPACE,
            chunk_id,
        )
    )


def load_existing_embeddings() -> dict[
    str,
    list[float],
]:
    """Load existing local embeddings indexed by chunk_id."""

    if not EXISTING_EMBEDDINGS.exists():
        print(
            "No existing embedding file found. "
            "All embeddings will need to be generated."
        )
        return {}

    embeddings: dict[
        str,
        list[float],
    ] = {}

    print(
        "Loading existing embeddings from: "
        f"{EXISTING_EMBEDDINGS}"
    )

    with EXISTING_EMBEDDINGS.open(
        "r",
        encoding="utf-8",
    ) as handle:

        for line_number, line in enumerate(
            handle,
            start=1,
        ):
            line = line.strip()

            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "Invalid JSON in embedding file "
                    f"at line {line_number}: {exc}"
                ) from exc

            chunk_id = record.get("chunk_id")
            embedding = record.get("embedding")

            if (
                not chunk_id
                or not isinstance(
                    embedding,
                    list,
                )
            ):
                continue

            if len(embedding) != EMBEDDING_DIMENSIONS:
                raise RuntimeError(
                    "Embedding dimension mismatch for "
                    f"chunk {chunk_id}: expected "
                    f"{EMBEDDING_DIMENSIONS}, got "
                    f"{len(embedding)}"
                )

            embeddings[str(chunk_id)] = [
                float(value)
                for value in embedding
            ]

    print(
        f"Loaded {len(embeddings):,} existing embeddings."
    )

    return embeddings


def safe_payload(
    chunk: dict[str, Any],
) -> dict[str, Any]:
    """Keep only JSON/Qdrant-safe source-visible fields."""

    metadata = {
        key: value
        for key, value in (
            chunk.get("metadata") or {}
        ).items()
        if isinstance(
            value,
            (str, int, float, bool),
        )
        or value is None
    }

    return {
        "chunk_id": str(
            chunk["chunk_id"]
        ),
        "document_id": str(
            chunk.get("document_id") or ""
        ),
        "document_type": str(
            chunk.get("document_type")
            or "unknown"
        ),
        "standard_id": str(
            chunk.get("standard_id") or ""
        ),
        "standard_number": str(
            chunk.get("standard_number") or ""
        ),
        "title": str(
            chunk.get("title") or ""
        ),
        "product": str(
            chunk.get("product") or ""
        ),
        "lab_name": str(
            chunk.get("lab_name") or ""
        ),
        "lab_code": str(
            chunk.get("lab_code") or ""
        ),
        "source": str(
            chunk.get("source") or "BIS"
        ),
        "source_url": str(
            chunk.get("source_url") or ""
        ),
        "chunk_index": int(
            chunk.get("chunk_index") or 0
        ),
        "chunk_count": int(
            chunk.get("chunk_count") or 1
        ),
        "text": str(
            chunk.get("text") or ""
        ),
        "metadata": metadata,
    }


def batches(
    handle: Any,
    size: int,
) -> Iterator[list[dict[str, Any]]]:
    """Stream knowledge chunks in batches."""

    batch: list[dict[str, Any]] = []

    for chunk in ijson.items(
        handle,
        "chunks.item",
    ):
        if (
            not chunk.get("chunk_id")
            or not chunk.get("text")
        ):
            continue

        batch.append(chunk)

        if len(batch) == size:
            yield batch
            batch = []

    if batch:
        yield batch


def create_client(
    url: str,
    api_key: str | None,
) -> QdrantClient:
    """Create a fresh Qdrant client."""

    return QdrantClient(
        url=url,
        api_key=api_key or None,
        timeout=QDRANT_TIMEOUT,
    )


def ensure_collection(
    client: QdrantClient,
    collection: str,
) -> None:
    """Create collection and required payload indexes."""

    if not client.collection_exists(collection):
        print(
            f"Creating Qdrant collection: {collection}"
        )

        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(
                size=EMBEDDING_DIMENSIONS,
                distance=Distance.COSINE,
            ),
        )

    index_fields = (
        "document_type",
        "standard_number",
        "standard_id",
        "lab_code",
        "source",
        "document_id",
    )

    for field in index_fields:
        try:
            client.create_payload_index(
                collection_name=collection,
                field_name=field,
                field_schema=PayloadSchemaType.KEYWORD,
                wait=True,
            )
        except Exception as exc:
            message = str(exc).lower()

            if (
                "already exists" not in message
                and "already exist" not in message
            ):
                raise


def load_checkpoint(
    collection: str,
    source_sha256: str,
    recreate: bool,
) -> int:
    """Return number of chunks already uploaded."""

    if recreate:
        return 0

    if not CHECKPOINT.exists():
        return 0

    try:
        previous = json.loads(
            CHECKPOINT.read_text(
                encoding="utf-8"
            )
        )
    except Exception:
        return 0

    if (
        previous.get("collection")
        != collection
        or previous.get("source_sha256")
        != source_sha256
    ):
        return 0

    return int(
        previous.get(
            "completed",
            0,
        )
    )


def save_checkpoint(
    collection: str,
    source_sha256: str,
    completed: int,
    reused_embeddings: int,
    generated_embeddings: int,
) -> None:
    """Persist upload progress."""

    CHECKPOINT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = {
        "collection": collection,
        "dimensions": EMBEDDING_DIMENSIONS,
        "completed": completed,
        "source_sha256": source_sha256,
        "reused_embeddings": reused_embeddings,
        "generated_embeddings": generated_embeddings,
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    CHECKPOINT.write_text(
        json.dumps(
            payload,
            indent=2,
        ),
        encoding="utf-8",
    )


def generate_missing_embeddings(
    embedder: Any,
    missing_chunks: list[dict[str, Any]],
) -> list[list[float]]:
    """Generate embeddings one text at a time."""

    vectors: list[list[float]] = []

    for chunk in missing_chunks:
        text = str(
            chunk["text"]
        )

        vector = embedder.encode(
            text
        )

        vector_list = [
            float(value)
            for value in vector
        ]

        if len(vector_list) != (
            EMBEDDING_DIMENSIONS
        ):
            raise RuntimeError(
                "Generated embedding has "
                f"{len(vector_list)} dimensions; "
                f"expected "
                f"{EMBEDDING_DIMENSIONS}."
            )

        vectors.append(
            vector_list
        )

    return vectors


def upload_with_retry(
    client: QdrantClient,
    url: str,
    api_key: str | None,
    collection: str,
    points: list[PointStruct],
) -> QdrantClient:
    """Upload a batch with automatic retry/reconnection."""

    current_client = client

    for attempt in range(
        1,
        MAX_UPLOAD_RETRIES + 1,
    ):
        try:
            current_client.upsert(
                collection_name=collection,
                points=points,
                wait=True,
            )

            return current_client

        except Exception as exc:

            if attempt >= MAX_UPLOAD_RETRIES:
                print(
                    "Qdrant upload failed after "
                    f"{MAX_UPLOAD_RETRIES} attempts."
                )
                raise

            wait_seconds = (
                RETRY_BASE_SECONDS
                * (2 ** (attempt - 1))
            )

            # Prevent an excessively long single wait.
            wait_seconds = min(
                wait_seconds,
                120,
            )

            print(
                f"Qdrant upload attempt "
                f"{attempt}/{MAX_UPLOAD_RETRIES} "
                f"failed: {type(exc).__name__}: "
                f"{exc}"
            )

            print(
                f"Retrying in "
                f"{wait_seconds} seconds..."
            )

            time.sleep(
                wait_seconds
            )

            print(
                "Reconnecting to Qdrant..."
            )

            try:
                current_client.close()
            except Exception:
                pass

            current_client = create_client(
                url,
                api_key,
            )

            # Verify the new connection before retrying.
            current_client.get_collections()

    return current_client


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Upload BIS knowledge chunks to Qdrant "
            "while reusing existing local embeddings."
        )
    )

    parser.add_argument(
        "--url",
        default=os.getenv(
            "QDRANT_URL"
        ),
    )

    parser.add_argument(
        "--api-key",
        default=os.getenv(
            "QDRANT_API_KEY"
        ),
    )

    parser.add_argument(
        "--collection",
        default=os.getenv(
            "QDRANT_COLLECTION",
            DEFAULT_COLLECTION,
        ),
    )

    parser.add_argument(
        "--recreate",
        action="store_true",
        help=(
            "Delete and rebuild only the named "
            "Qdrant collection."
        ),
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
    )

    args = parser.parse_args()

    if not args.url:
        raise SystemExit(
            "QDRANT_URL or --url is required."
        )

    if not CHUNKS.exists():
        raise SystemExit(
            f"Knowledge chunks not found: {CHUNKS}"
        )

    if args.batch_size <= 0:
        raise SystemExit(
            "--batch-size must be greater than zero."
        )

    print(
        "\n=== StandIQ Qdrant Upload ==="
    )

    print(
        f"Collection: {args.collection}"
    )

    print(
        f"Chunks: {CHUNKS}"
    )

    print(
        "Existing embeddings: "
        f"{EXISTING_EMBEDDINGS}"
    )

    print(
        "Embedding dimensions: "
        f"{EMBEDDING_DIMENSIONS}"
    )

    print(
        f"Batch size: {args.batch_size}"
    )

    client = create_client(
        args.url,
        args.api_key,
    )

    # Verify connectivity.
    client.get_collections()

    if (
        args.recreate
        and client.collection_exists(
            args.collection
        )
    ):
        print(
            f"Deleting existing collection: "
            f"{args.collection}"
        )

        client.delete_collection(
            args.collection
        )

    ensure_collection(
        client,
        args.collection,
    )

    source_sha256 = chunk_hash()

    completed = load_checkpoint(
        collection=args.collection,
        source_sha256=source_sha256,
        recreate=args.recreate,
    )

    existing_embeddings = (
        load_existing_embeddings()
    )

    print(
        f"Checkpoint completed: "
        f"{completed:,}"
    )

    print(
        "Reusable embeddings available: "
        f"{len(existing_embeddings):,}"
    )

    embedder = None

    processed = 0

    reused_count = 0

    generated_count = 0

    with CHUNKS.open("rb") as handle:

        for batch in batches(
            handle,
            args.batch_size,
        ):
            next_processed = (
                processed + len(batch)
            )

            if next_processed <= completed:
                processed = next_processed
                continue

            points: list[
                PointStruct
            ] = []

            vectors: dict[
                int,
                list[float],
            ] = {}

            missing_chunks: list[
                tuple[
                    int,
                    dict[str, Any],
                ]
            ] = []

            for index, chunk in enumerate(
                batch
            ):

                chunk_id = str(
                    chunk["chunk_id"]
                )

                existing_vector = (
                    existing_embeddings.get(
                        chunk_id
                    )
                )

                if existing_vector is not None:

                    vectors[index] = (
                        existing_vector
                    )

                    reused_count += 1

                else:

                    missing_chunks.append(
                        (
                            index,
                            chunk,
                        )
                    )

            if missing_chunks:

                if embedder is None:

                    print(
                        "Loading embedding model "
                        "for missing chunks..."
                    )

                    embedder = (
                        load_embedding_model()
                    )

                generated_vectors = (
                    generate_missing_embeddings(
                        embedder,
                        [
                            chunk
                            for _, chunk
                            in missing_chunks
                        ],
                    )
                )

                for (
                    (index, _),
                    vector,
                ) in zip(
                    missing_chunks,
                    generated_vectors,
                ):

                    vectors[index] = vector

                    generated_count += 1

            for index, chunk in enumerate(
                batch
            ):

                chunk_id = str(
                    chunk["chunk_id"]
                )

                points.append(
                    PointStruct(
                        id=point_id(
                            chunk_id
                        ),
                        vector=vectors[
                            index
                        ],
                        payload=safe_payload(
                            chunk
                        ),
                    )
                )

            # The checkpoint is updated ONLY after this
            # operation succeeds.
            client = upload_with_retry(
                client=client,
                url=args.url,
                api_key=args.api_key,
                collection=args.collection,
                points=points,
            )

            processed = next_processed

            save_checkpoint(
                collection=args.collection,
                source_sha256=source_sha256,
                completed=processed,
                reused_embeddings=reused_count,
                generated_embeddings=generated_count,
            )

            print(
                f"Uploaded {processed:,} chunks | "
                f"reused={reused_count:,} | "
                f"generated={generated_count:,}"
            )

    info = client.get_collection(
        args.collection
    )

    print(
        "\n=== Upload Complete ==="
    )

    print(
        f"Collection: {args.collection}"
    )

    print(
        f"Qdrant points: "
        f"{info.points_count}"
    )

    print(
        "Existing embeddings reused: "
        f"{reused_count:,}"
    )

    print(
        "New embeddings generated: "
        f"{generated_count:,}"
    )

    print(
        "Total processed: "
        f"{processed:,}"
    )


if __name__ == "__main__":
    main()