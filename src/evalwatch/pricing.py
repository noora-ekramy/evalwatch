"""Token prices, used to turn token counts into cost per request.

evalwatch ships no built-in prices: they change often, and a stale price would make every
cost number wrong without anyone noticing. Pass your own table, in code or as a file::

    # prices.yaml — USD per 1M tokens
    gpt-example-mini: {input: 0.15, output: 0.60}
    claude-example:   {input: 3.00, output: 15.00}
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

__all__ = ["ModelPrice", "PricingError", "PricingTable", "load_pricing"]


class PricingError(ValueError):
    """Raised when a pricing table is malformed."""


@dataclass(frozen=True)
class ModelPrice:
    """USD per one million tokens."""

    input: float
    output: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input + output_tokens * self.output) / 1_000_000


class PricingTable:
    """Maps model names to prices. Unknown models have no cost rather than a guessed one."""

    def __init__(self, prices: Mapping[str, ModelPrice | Mapping[str, Any]] | None = None) -> None:
        self._prices: dict[str, ModelPrice] = {}
        for model, price in (prices or {}).items():
            self._prices[model] = price if isinstance(price, ModelPrice) else _parse(model, price)

    def __contains__(self, model: object) -> bool:
        return model in self._prices

    def __len__(self) -> int:
        return len(self._prices)

    def cost(
        self, model: str | None, input_tokens: int | None, output_tokens: int | None
    ) -> float | None:
        """Cost in USD, or ``None`` if the model is unpriced or token counts are missing."""
        if model is None or input_tokens is None or output_tokens is None:
            return None
        price = self._prices.get(model)
        return None if price is None else price.cost(input_tokens, output_tokens)


def load_pricing(path: str | Path) -> PricingTable:
    """Load a pricing table from a ``.yaml``, ``.yml`` or ``.json`` file."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise PricingError(f"{path}: could not parse pricing file") from exc
    if not isinstance(data, Mapping):
        raise PricingError(f"{path}: expected a mapping of model name to prices")
    try:
        return PricingTable(data)
    except PricingError as exc:
        raise PricingError(f"{path}: {exc}") from None


def _parse(model: str, raw: Any) -> ModelPrice:
    if not isinstance(raw, Mapping) or set(raw) != {"input", "output"}:
        raise PricingError(f"{model!r}: expected {{input: <usd per 1M>, output: <usd per 1M>}}")
    values = []
    for key in ("input", "output"):
        value = raw[key]
        if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
            raise PricingError(f"{model!r}: '{key}' must be a non-negative number")
        values.append(float(value))
    return ModelPrice(*values)
