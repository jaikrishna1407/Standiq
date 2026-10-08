"""Source-registry loading and collector resolution."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .models import SourceDefinition


BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY_PATH = BACKEND_DIR / "data" / "source_registry.json"

REQUIRED_FIELDS = (
    "source_id",
    "source_name",
    "source_type",
    "official_domain",
    "data_type",
    "access_method",
    "update_frequency",
    "collector",
)


class RegistryError(ValueError):
    """Raised when the source registry or collector configuration is invalid."""


def _source_url(item: dict[str, Any]) -> str:
    return str(
        item.get("url")
        or item.get("source_url")
        or f"https://{item['official_domain']}"
    )


def validate_source_definition(item: dict[str, Any]) -> list[str]:
    errors = [field for field in REQUIRED_FIELDS if not item.get(field)]

    domain = str(item.get("official_domain") or "")
    if domain and "://" in domain:
        errors.append("official_domain must not include a URL scheme")

    if item.get("url") and not urlparse(str(item["url"])).scheme:
        errors.append("url must be absolute")

    return errors


def _to_source(item: dict[str, Any]) -> SourceDefinition:
    errors = validate_source_definition(item)

    if errors:
        identity = item.get("source_id", "<unknown>")
        raise RegistryError(
            f"Invalid source '{identity}': {', '.join(errors)}"
        )

    known = {
        "source_id",
        "source_name",
        "source_type",
        "official_domain",
        "data_type",
        "access_method",
        "update_frequency",
        "enabled",
        "collector",
        "url",
        "source_url",
        "parser",
    }

    return SourceDefinition(
        source_id=str(item["source_id"]),
        source_name=str(item["source_name"]),
        source_type=str(item["source_type"]),
        official_domain=str(item["official_domain"]),
        data_type=str(item["data_type"]),
        access_method=str(item["access_method"]),
        update_frequency=str(item["update_frequency"]),
        enabled=bool(item.get("enabled", True)),
        collector=str(item["collector"]),
        source_url=_source_url(item),
        parser=item.get("parser"),
        metadata={
            key: value
            for key, value in item.items()
            if key not in known
        },
    )


def load_registry(
    path: str | Path = DEFAULT_REGISTRY_PATH,
) -> dict[str, SourceDefinition]:
    registry_path = Path(path)

    if not registry_path.exists():
        raise RegistryError(
            f"Source registry not found: {registry_path}"
        )

    raw = json.loads(
        registry_path.read_text(encoding="utf-8")
    )

    if not isinstance(raw, dict) or not isinstance(
        raw.get("sources"), list
    ):
        raise RegistryError(
            "Registry must contain a 'sources' list."
        )

    registry: dict[str, SourceDefinition] = {}

    for item in raw["sources"]:
        if not isinstance(item, dict):
            raise RegistryError(
                "Every source definition must be an object."
            )

        source = _to_source(item)

        if source.source_id in registry:
            raise RegistryError(
                f"Duplicate source_id: {source.source_id}"
            )

        registry[source.source_id] = source

    return registry


def get_source(
    source_id: str,
    path: str | Path = DEFAULT_REGISTRY_PATH,
) -> SourceDefinition:
    registry = load_registry(path)

    try:
        return registry[source_id]
    except KeyError as exc:
        raise RegistryError(
            f"Unknown source_id: {source_id}"
        ) from exc


def source_status(
    source: SourceDefinition,
) -> dict[str, Any]:
    return {
        "source_id": source.source_id,
        "enabled": source.enabled,
        "cadence": source.update_frequency,
        "collector": source.collector,
    }


def _resolve_adapter(source: SourceDefinition):
    """Resolve a canonical ingestion adapter for a source."""

    adapter_modules = [
        f"backend.ingestion.adapters.{source.collector}",
    ]

    for module_name in adapter_modules:
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue

        function_name = f"collect_{source.collector}"
        adapter = getattr(module, function_name, None)

        if callable(adapter):
            return adapter

    return None


def _resolve_legacy_collector(source: SourceDefinition):
    """Resolve the existing legacy collector."""

    candidates: list[str] = []

    if source.parser:
        parser = source.parser.replace("\\", "/")

        if parser.endswith(".py"):
            parser = parser[:-3]

        parser = parser.strip("/").replace("/", ".")

        if parser.startswith("backend."):
            candidates.append(parser)
        elif parser.startswith("scripts."):
            candidates.append(f"backend.{parser}")
        else:
            candidates.append(parser)

    collector = source.collector.strip()

    if "." in collector:
        candidates.append(collector)

    candidates.append(
        f"backend.scripts.collectors.{collector}"
    )

    candidates.append(
        f"scripts.collectors.{collector}"
    )

    candidates.append(collector)

    unique: list[str] = []

    for candidate in candidates:
        if candidate and candidate not in unique:
            unique.append(candidate)

    import_errors: dict[str, str] = {}

    for module_name in unique:
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            import_errors[module_name] = str(exc)
            continue

        entrypoint = (
            getattr(module, "collect", None)
            or getattr(module, "main", None)
        )

        if callable(entrypoint):
            return entrypoint

    details = "\n".join(
        f"  - {name}: {error}"
        for name, error in import_errors.items()
    )

    raise RegistryError(
        f"No collector entrypoint could be resolved for "
        f"'{source.collector}'.\n"
        f"Tried:\n"
        + "\n".join(f"  - {name}" for name in unique)
        + (
            f"\nImport errors:\n{details}"
            if details
            else ""
        )
    )


def resolve_collector(source: SourceDefinition):
    """
    Resolve the canonical adapter first.

    Falls back to the legacy collector only when no canonical adapter exists.
    """

    adapter = _resolve_adapter(source)

    if adapter is not None:
        return adapter

    return _resolve_legacy_collector(source)