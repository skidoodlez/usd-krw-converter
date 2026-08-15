from __future__ import annotations

import httpx
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(
    title="USD to KRW Converter",
    description="Small demo API that looks up and converts USD to KRW.",
    version="1.0.0",
)

FX_API_URL = "https://api.frankfurter.dev/v1/latest"


def fetch_usd_krw_rate() -> float:
    """Fetch the current USD -> KRW exchange rate from the upstream FX provider."""
    try:
        response = httpx.get(FX_API_URL, params={"from": "USD", "to": "KRW"}, timeout=5.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Unable to reach exchange rate provider") from exc

    rate = response.json().get("rates", {}).get("KRW")
    if rate is None:
        raise HTTPException(status_code=502, detail="Exchange rate provider returned an unexpected response")
    return rate


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "usd-krw-converter", "docs": "/docs"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/rate")
def get_rate() -> dict[str, str | float]:
    rate = fetch_usd_krw_rate()
    return {"base": "USD", "target": "KRW", "rate": rate}


@app.get("/convert")
def convert(amount: float = Query(..., gt=0, description="Amount in USD to convert")) -> dict[str, float]:
    rate = fetch_usd_krw_rate()
    return {"amount_usd": amount, "rate": rate, "amount_krw": round(amount * rate, 2)}
