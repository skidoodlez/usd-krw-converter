from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _mock_response(json_data: dict, status_code: int = 200) -> MagicMock:
    mock = MagicMock()
    mock.status_code = status_code
    mock.json.return_value = json_data
    if status_code >= 400:
        mock.raise_for_status.side_effect = httpx.HTTPStatusError("error", request=MagicMock(), response=mock)
    else:
        mock.raise_for_status.return_value = None
    return mock


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "usd-krw-converter"


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@patch("app.main.httpx.get")
def test_get_rate(mock_get):
    mock_get.return_value = _mock_response({"rates": {"KRW": 1350.5}})
    response = client.get("/rate")
    assert response.status_code == 200
    body = response.json()
    assert body["base"] == "USD"
    assert body["target"] == "KRW"
    assert body["rate"] == 1350.5


@patch("app.main.httpx.get")
def test_convert(mock_get):
    mock_get.return_value = _mock_response({"rates": {"KRW": 1350.0}})
    response = client.get("/convert", params={"amount": 100})
    assert response.status_code == 200
    body = response.json()
    assert body["amount_usd"] == 100
    assert body["amount_krw"] == 135000.0


def test_convert_rejects_non_positive_amount():
    response = client.get("/convert", params={"amount": -5})
    assert response.status_code == 422


def test_convert_requires_amount():
    response = client.get("/convert")
    assert response.status_code == 422


@patch("app.main.httpx.get")
def test_rate_upstream_network_failure(mock_get):
    mock_get.side_effect = httpx.RequestError("boom", request=MagicMock())
    response = client.get("/rate")
    assert response.status_code == 502


@patch("app.main.httpx.get")
def test_rate_upstream_unexpected_payload(mock_get):
    mock_get.return_value = _mock_response({"rates": {}})
    response = client.get("/rate")
    assert response.status_code == 502
