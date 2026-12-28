import pytest
from fastapi.testclient import TestClient

from parley.api.app import app
from parley.api.v1.contract import HTTP_METHODS, load_spec

SPEC = load_spec()
client = TestClient(app)


def spec_operations() -> list[tuple[str, str]]:
    """Every (method, concrete path) of the v1 contract."""
    operations = []
    for path, path_item in SPEC["paths"].items():
        if not path.startswith("/v1/"):
            continue
        concrete_path = path.replace("{dataset_id}", "ds_x").replace(
            "{conversation_id}", "cv_x"
        )
        for method in path_item:
            if method in HTTP_METHODS:
                operations.append((method, concrete_path))
    return operations


@pytest.mark.parametrize(("method", "path"), spec_operations())
def test_every_contract_operation_is_routed(method: str, path: str) -> None:
    """No operation of the spec falls through to 404 or 405."""
    response = client.request(method, path, follow_redirects=False)

    assert response.status_code not in (404, 405)


def test_unbuilt_operation_returns_not_implemented() -> None:
    """A stub answers 501 in the v1 error format."""
    response = client.get("/v1/datasets/ds_x")

    assert response.status_code == 501
    assert response.json()["error"]["code"] == "not_implemented"


def test_served_spec_is_the_hand_written_contract() -> None:
    """/openapi.json returns the YAML file, not a FastAPI-generated spec."""
    response = client.get("/openapi.json")

    assert response.json() == SPEC


def test_docs_page_is_served() -> None:
    """Swagger UI is available for the contract."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "/openapi.json" in response.text
