"""Estimación del gasto de la API de Anthropic (precios configurables) y límite mensual.

IMPORTANTE: los precios por defecto son una ESTIMACIÓN (USD por millón de tokens). Verifíquelos en
anthropic.com/pricing y ajústelos en settings.json ("prices") si cambian o si usa otros modelos.
"""
from __future__ import annotations

from datetime import datetime

DEFAULT_PRICES = {"haiku": [1.0, 5.0], "sonnet": [3.0, 15.0], "opus": [5.0, 25.0]}
SEARCH_COST = 0.01                      # USD por búsqueda web (10 USD por cada 1000)


def price_for(model: str, prices: dict | None = None) -> tuple[float, float]:
    prices = {**DEFAULT_PRICES, **(prices or {})}
    m = (model or "").lower()
    for fam in ("haiku", "sonnet", "opus"):
        if fam in m:
            return tuple(prices[fam])
    return tuple(prices["sonnet"])      # modelo desconocido: precio de Sonnet (criterio conservador)


def estimate_cost(model: str, usage: dict, prices: dict | None = None) -> float:
    pin, pout = price_for(model, prices)
    return ((usage.get("input", 0) * pin + usage.get("output", 0) * pout
             + usage.get("cache_read", 0) * pin * 0.10 + usage.get("cache_write", 0) * pin * 1.25) / 1e6
            + usage.get("searches", 0) * SEARCH_COST)


def month_start(now: datetime | None = None) -> float:
    n = now or datetime.now()
    return datetime(n.year, n.month, 1).timestamp()


def day_start(now: datetime | None = None) -> float:
    n = now or datetime.now()
    return datetime(n.year, n.month, n.day).timestamp()


def summary(memory, settings, now: datetime | None = None) -> dict:
    today = memory.usage_since(day_start(now))
    month = memory.usage_since(month_start(now))
    lim = float(settings.monthly_limit_usd or 0)
    return {"today": today, "month": month, "limit": lim, "pct": (month["cost"] / lim * 100) if lim > 0 else 0.0,
            "by_model": memory.usage_by_model(month_start(now))}


def spoken(memory, settings) -> str:
    s = summary(memory, settings)
    t = f"Hoy ha gastado unos {s['today']['cost']:.2f} dólares en {s['today']['calls']} consultas, y este mes {s['month']['cost']:.2f}."
    if s["limit"] > 0:
        t += f" Es el {s['pct']:.0f} por ciento de su límite de {s['limit']:.0f} dólares."
    return t + " Es una estimación."
