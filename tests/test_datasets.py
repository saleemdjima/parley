import pytest

from parley import datasets
from parley.config import settings
from parley.datasets import DatasetStatus, resolve_dataset
from parley.domains.taxi import TAXI_METRICS
from parley.errors import InvalidDataset
from parley.guards import validate_parquet_url
from parley.sql import metrics_gen
from parley.sql.builder import MetricRegistry
from parley.sql.catalog import Catalog
from parley.sql.metrics_gen import DatasetAnalysis


def _public_dns(monkeypatch) -> None:
    monkeypatch.setattr(
        "parley.guards.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))],
    )


def _private_dns(monkeypatch, ip: str = "169.254.169.254") -> None:
    monkeypatch.setattr(
        "parley.guards.socket.getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", (ip, 0))],
    )




def test_validate_parquet_url_accepts_public_https(monkeypatch) -> None:
    _public_dns(monkeypatch)
    url = "https://example.com/data/trips.parquet"
    assert validate_parquet_url(url) == url


def test_validate_parquet_url_rejects_non_https(monkeypatch) -> None:
    _public_dns(monkeypatch)
    with pytest.raises(InvalidDataset):
        validate_parquet_url("http://example.com/trips.parquet")


def test_validate_parquet_url_rejects_non_parquet(monkeypatch) -> None:
    _public_dns(monkeypatch)
    with pytest.raises(InvalidDataset):
        validate_parquet_url("https://example.com/trips.csv")


def test_validate_parquet_url_rejects_quote_injection(monkeypatch) -> None:
    _public_dns(monkeypatch)
    with pytest.raises(InvalidDataset):
        validate_parquet_url("https://example.com/a'.parquet")


def test_validate_parquet_url_blocks_internal_host(monkeypatch) -> None:
    _private_dns(monkeypatch)
    with pytest.raises(InvalidDataset):
        validate_parquet_url("https://metadata.internal/trips.parquet")


def test_validate_parquet_url_respects_feature_flag(monkeypatch) -> None:
    monkeypatch.setattr(settings, "allow_custom_datasets", False)
    with pytest.raises(InvalidDataset):
        validate_parquet_url("https://example.com/trips.parquet")




def test_expression_is_safe_allows_columns_and_aggregates() -> None:
    cols = {"FARE_AMOUNT", "TIP_AMOUNT"}
    assert metrics_gen._expression_is_safe("AVG(fare_amount)", cols)
    assert metrics_gen._expression_is_safe(
        "SUM(tip_amount) / NULLIF(SUM(fare_amount), 0)", cols
    )


def test_expression_is_safe_rejects_unknown_identifier_and_injection() -> None:
    cols = {"FARE_AMOUNT"}
    assert not metrics_gen._expression_is_safe("AVG(other_table.col)", cols)
    assert not metrics_gen._expression_is_safe("(SELECT 1)", cols)
    assert not metrics_gen._expression_is_safe("COUNT(*) ; DROP TABLE t", cols)


def test_analyze_dataset_keeps_only_safe_metrics(monkeypatch) -> None:
    payload = metrics_gen._Analysis(
        queryable=True,
        reason="tabular numeric data",
        metrics=[
            metrics_gen._Metric(
                name="avg fare", expression="AVG(fare_amount)", description="average fare"
            ),
            metrics_gen._Metric(
                name="evil", expression="(SELECT secret FROM other)", description="nope"
            ),
        ],
    )
    monkeypatch.setattr(metrics_gen.llm, "extract", lambda *a, **k: payload)
    analysis = metrics_gen.analyze_dataset({"fare_amount": "DOUBLE"}, "a dataset")
    assert analysis.queryable is True
    assert analysis.metrics.expressions == {"avg_fare": "AVG(fare_amount)"}


def test_analyze_dataset_respects_not_queryable(monkeypatch) -> None:
    payload = metrics_gen._Analysis(
        queryable=False, reason="single opaque blob column", metrics=[]
    )
    monkeypatch.setattr(metrics_gen.llm, "extract", lambda *a, **k: payload)
    analysis = metrics_gen.analyze_dataset({"blob": "BLOB"}, "a dataset")
    assert analysis.queryable is False
    assert "blob" in analysis.reason


def test_analyze_dataset_propagates_llm_error(monkeypatch) -> None:
    def boom(*a, **k):
        raise RuntimeError("llm down")

    monkeypatch.setattr(metrics_gen.llm, "extract", boom)
    with pytest.raises(RuntimeError):
        metrics_gen.analyze_dataset({"x": "INT"}, "a dataset")




def _fake_catalog() -> Catalog:
    cols = {"fare_amount": "DOUBLE"}
    return Catalog(
        sources=[],
        columns=cols,
        all_columns=cols,
        total_rows=10,
        year_min=None,
        year_max=None,
    )


def test_resolve_dataset_default_is_taxi(monkeypatch) -> None:
    monkeypatch.setattr(datasets.catalog_mod, "get_catalog", _fake_catalog)
    monkeypatch.setattr(
        datasets.catalog_mod, "source_expr", lambda: "read_parquet('taxi.parquet')"
    )
    dataset = resolve_dataset(None)
    assert dataset.metrics is TAXI_METRICS
    assert "taxi" in dataset.description.lower()


def _analysis(queryable: bool, reason: str = "") -> DatasetAnalysis:
    return DatasetAnalysis(
        queryable=queryable,
        reason=reason,
        metrics=MetricRegistry(expressions={}, descriptions={}),
    )


def test_load_dataset_tracks_ready_state(monkeypatch) -> None:
    datasets._registry.clear()
    monkeypatch.setattr(
        datasets.catalog_mod, "get_custom_catalog", lambda url: _fake_catalog()
    )
    monkeypatch.setattr(datasets, "analyze_dataset", lambda cols, desc: _analysis(True))
    url = "https://example.com/x.parquet"
    state = datasets.load_dataset(url)
    assert state.status is DatasetStatus.ready
    assert datasets.get_state(url).status is DatasetStatus.ready
    assert resolve_dataset(url).source_expr == f"read_parquet('{url}')"


def test_load_dataset_marks_unsupported_when_llm_declines(monkeypatch) -> None:
    datasets._registry.clear()
    monkeypatch.setattr(
        datasets.catalog_mod, "get_custom_catalog", lambda url: _fake_catalog()
    )
    monkeypatch.setattr(
        datasets, "analyze_dataset", lambda cols, desc: _analysis(False, "not tabular")
    )
    url = "https://example.com/weird.parquet"
    state = datasets.load_dataset(url)
    assert state.status is DatasetStatus.unsupported
    assert state.error == "not tabular"
    with pytest.raises(RuntimeError):
        resolve_dataset(url)


def test_load_dataset_tracks_error_state(monkeypatch) -> None:
    datasets._registry.clear()

    def boom(url: str) -> Catalog:
        raise RuntimeError("bad parquet")

    monkeypatch.setattr(datasets.catalog_mod, "get_custom_catalog", boom)
    url = "https://example.com/broken.parquet"
    state = datasets.load_dataset(url)
    assert state.status is DatasetStatus.error
    assert "bad parquet" in state.error
    with pytest.raises(RuntimeError):
        resolve_dataset(url)




class _CountingAnalysis:
    """Fake analyze_dataset that counts LLM calls."""

    def __init__(self, result: DatasetAnalysis | Exception) -> None:
        self.result = result
        self.calls = 0

    def __call__(self, cols: dict[str, str], desc: str) -> DatasetAnalysis:
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def test_unsupported_verdict_is_final(monkeypatch) -> None:
    datasets._registry.clear()
    monkeypatch.setattr(
        datasets.catalog_mod, "get_custom_catalog", lambda url: _fake_catalog()
    )
    analysis = _CountingAnalysis(_analysis(False, "not tabular"))
    monkeypatch.setattr(datasets, "analyze_dataset", analysis)
    url = "https://example.com/final.parquet"

    datasets.load_dataset(url)
    second = datasets.load_dataset(url)

    assert second.status is DatasetStatus.unsupported
    assert analysis.calls == 1


def test_load_dataset_llm_failure_is_retryable(monkeypatch) -> None:
    datasets._registry.clear()
    monkeypatch.setattr(
        datasets.catalog_mod, "get_custom_catalog", lambda url: _fake_catalog()
    )
    analysis = _CountingAnalysis(RuntimeError("llm down"))
    monkeypatch.setattr(datasets, "analyze_dataset", analysis)
    url = "https://example.com/outage.parquet"

    state = datasets.load_dataset(url)
    assert state.status is DatasetStatus.error
    with pytest.raises(RuntimeError):
        resolve_dataset(url)

    datasets.load_dataset(url)
    assert analysis.calls == 1

    monkeypatch.setattr(datasets, "ERROR_RETRY_SECONDS", 0.0)
    analysis.result = _analysis(True)
    assert datasets.load_dataset(url).status is DatasetStatus.ready
    assert analysis.calls == 2


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://huggingface.co/datasets/mstz/titanic/resolve/"
            "refs%2Fconvert%2Fparquet/survival/train/0000.parquet",
            "mstz/titanic",
        ),
        (
            "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet",
            "yellow_tripdata_2024-01",
        ),
        (
            "https://raw.githubusercontent.com/acme/shop/main/data/orders.parquet",
            "orders",
        ),
        (
            "https://bucket.s3.amazonaws.com/sales/2024/part-00000-1a2b3c4d.snappy.parquet",
            "sales",
        ),
        (
            "https://storage.googleapis.com/lake/events/dt=2024-01-01/0000.parquet",
            "events",
        ),
        ("https://example.com/Ventes%20France.parquet?download=1", "Ventes France"),
        ("https://example.com/data/0000.parquet", "example.com"),
    ],
)
def test_dataset_name_from_url(url: str, expected: str) -> None:
    assert datasets.dataset_name_from_url(url) == expected
