"""Resolve and track the dataset a run targets: the taxi sample or a user URL."""

import logging
import re
import threading
import time
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import unquote, urlparse

from parley.config import settings
from parley.domains.taxi import TAXI_METRICS
from parley.sql import catalog as catalog_mod
from parley.sql.builder import MetricRegistry
from parley.sql.catalog import Catalog
from parley.sql.metrics_gen import analyze_dataset

logger = logging.getLogger(__name__)


class DatasetStatus(StrEnum):
    """Lifecycle of a user-loaded dataset."""

    loading = "loading"
    ready = "ready"
    unsupported = "unsupported"
    error = "error"


@dataclass(frozen=True)
class Dataset:
    """The bundle a run consumes to describe and query one dataset."""

    catalog: Catalog
    source_expr: str
    metrics: MetricRegistry
    description: str


@dataclass
class LoadedDataset:
    """Tracked state of a user-loaded dataset."""

    url: str
    name: str
    status: DatasetStatus
    dataset: Dataset | None = None
    error: str | None = None
    checked_at: float = field(default_factory=time.monotonic)


ERROR_RETRY_SECONDS = 60.0

MAX_NAME_LENGTH = 80
FILE_SUFFIXES = frozenset({"parquet", "snappy", "gz", "gzip", "zst", "zstd", "lz4"})
GENERIC_SEGMENTS = frozenset(
    {
        "data",
        "dataset",
        "datasets",
        "default",
        "download",
        "export",
        "exports",
        "files",
        "latest",
        "main",
        "master",
        "output",
        "parquet",
        "raw",
        "refs",
        "resolve",
        "test",
        "train",
        "validation",
    }
)
GENERIC_PATTERNS = (
    re.compile(r"[\d._-]+"),
    re.compile(r"part[-_]?\d+.*"),
    re.compile(r"[0-9a-f-]{16,}"),
    re.compile(r"(year|month|day|date|dt)=.*"),
)

_registry: dict[str, LoadedDataset] = {}
# One lock per URL.
_url_locks: dict[str, threading.Lock] = {}
_url_locks_guard = threading.Lock()


def _lock_for(url: str) -> threading.Lock:
    """Return the lock dedicated to this URL."""
    with _url_locks_guard:
        return _url_locks.setdefault(url, threading.Lock())


def _is_reusable(state: LoadedDataset) -> bool:
    """Whether a stored state can be returned without reloading the file."""
    if state.status in (DatasetStatus.ready, DatasetStatus.unsupported):
        return True
    if state.status is DatasetStatus.error:
        return time.monotonic() - state.checked_at < ERROR_RETRY_SECONDS
    return False


def dataset_name_from_url(url: str) -> str:
    """Derive a readable display name from a parquet URL."""
    parsed = urlparse(url)
    segments = [unquote(segment) for segment in parsed.path.split("/") if segment]
    name = (
        _huggingface_name(parsed.hostname, segments)
        or _last_meaningful_segment(segments)
        or parsed.hostname
        or "dataset"
    )
    return name[:MAX_NAME_LENGTH]


def _huggingface_name(host: str | None, segments: list[str]) -> str | None:
    """Return `owner/repo` for a Hugging Face dataset file URL."""
    if host != "huggingface.co" or len(segments) < 3 or segments[0] != "datasets":
        return None
    return f"{segments[1]}/{segments[2]}"


def _last_meaningful_segment(segments: list[str]) -> str | None:
    """Return the file stem, or the closest folder name when the stem is generic."""
    if not segments:
        return None
    candidates = [_file_stem(segments[-1]), *reversed(segments[:-1])]
    for candidate in candidates:
        if candidate and not _is_generic(candidate):
            return candidate
    return None


def _file_stem(file_name: str) -> str:
    """Strip `.parquet` and compression suffixes such as `.snappy`."""
    stem = file_name
    while True:
        base, dot, extension = stem.rpartition(".")
        if not dot or extension.lower() not in FILE_SUFFIXES:
            return stem
        stem = base


def _is_generic(segment: str) -> bool:
    """Whether a path segment says nothing about the data (`0000`, `train`, a hash)."""
    lowered = segment.lower()
    return lowered in GENERIC_SEGMENTS or any(
        pattern.fullmatch(lowered) for pattern in GENERIC_PATTERNS
    )


def load_dataset(url: str) -> LoadedDataset:
    """Load, analyze and register a dataset, reusing a stored result when possible."""
    existing = _registry.get(url)
    if existing is not None and _is_reusable(existing):
        return existing
    with _lock_for(url):
        # Another thread may have loaded it while we waited.
        existing = _registry.get(url)
        if existing is not None and _is_reusable(existing):
            return existing
        state = _load_uncached(url)
        _registry[url] = state
        return state


def _load_uncached(url: str) -> LoadedDataset:
    """Read the schema and run the LLM analysis; failures become an `error` state."""
    name = dataset_name_from_url(url)
    description = f"the dataset {name}"
    _registry[url] = LoadedDataset(url=url, name=name, status=DatasetStatus.loading)

    try:
        catalog = catalog_mod.get_custom_catalog(url)
    except Exception as exc:
        logger.warning("dataset read failed url=%r: %s", url, exc)
        return LoadedDataset(
            url=url, name=name, status=DatasetStatus.error, error=str(exc)
        )

    try:
        analysis = analyze_dataset(catalog.all_columns, description)
    except Exception:
        logger.warning("dataset analysis failed url=%r", url, exc_info=True)
        return LoadedDataset(
            url=url,
            name=name,
            status=DatasetStatus.error,
            error="The dataset could not be analyzed. Try again in a minute.",
        )

    if not analysis.queryable:
        logger.info("dataset unsupported url=%r reason=%s", url, analysis.reason)
        return LoadedDataset(
            url=url, name=name, status=DatasetStatus.unsupported, error=analysis.reason
        )

    dataset = Dataset(
        catalog=catalog,
        source_expr=catalog_mod.source_expr_for([url]),
        metrics=analysis.metrics,
        description=description,
    )
    logger.info("dataset ready url=%r metrics=%d", url, len(dataset.metrics.expressions))
    return LoadedDataset(url=url, name=name, status=DatasetStatus.ready, dataset=dataset)


def get_state(url: str) -> LoadedDataset | None:
    """Return the stored state of a URL, if any."""
    return _registry.get(url)


def resolve_dataset(parquet_url: str | None = None) -> Dataset:
    """Return the queryable dataset for a URL, or the taxi sample."""
    if not parquet_url:
        return Dataset(
            catalog=catalog_mod.get_catalog(),
            source_expr=catalog_mod.source_expr(),
            metrics=TAXI_METRICS,
            description=settings.dataset_description,
        )
    state = load_dataset(parquet_url)
    if state.status is not DatasetStatus.ready or state.dataset is None:
        raise RuntimeError(state.error or "dataset is not ready")
    return state.dataset
