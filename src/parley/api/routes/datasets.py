import asyncio
import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from parley.datasets import DatasetStatus, load_dataset
from parley.errors import InvalidDataset
from parley.guards import validate_parquet_url

logger = logging.getLogger(__name__)

router = APIRouter()


def _state_payload(url: str) -> dict:
    """Load a dataset and serialize its state for the API."""
    state = load_dataset(url)
    body: dict = {"url": state.url, "name": state.name, "status": state.status.value}
    if state.status is DatasetStatus.ready and state.dataset is not None:
        dataset = state.dataset
        body["coverage"] = dataset.catalog.coverage()
        body["total_rows"] = dataset.catalog.total_rows
        body["columns"] = [
            {"name": name, "type": typ}
            for name, typ in dataset.catalog.all_columns.items()
        ]
        body["metrics"] = [
            {"name": name, "description": desc}
            for name, desc in dataset.metrics.descriptions.items()
        ]
    if state.error:
        body["error"] = state.error
    return body


@router.get("/datasets/preview")
async def preview_dataset(url: str) -> JSONResponse:
    """Validate and load a dataset URL, then return its schema and metrics."""

    try:
        clean = await asyncio.to_thread(validate_parquet_url, url)
    except InvalidDataset as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    body = await asyncio.to_thread(_state_payload, clean)
    if body["status"] == DatasetStatus.error.value:
        raise HTTPException(
            status_code=422, detail=body.get("error", "Could not read that parquet file.")
        )
    return JSONResponse(body, headers={"Cache-Control": "private, no-store"})
