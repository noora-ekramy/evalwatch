from pathlib import Path

import pytest

from evalwatch import ModelPrice, PricingTable, load_pricing
from evalwatch.pricing import PricingError

EXAMPLE = Path(__file__).parent.parent / "examples" / "prices.example.yaml"


def test_cost_per_million_tokens() -> None:
    table = PricingTable({"m": {"input": 2.0, "output": 10.0}})
    assert table.cost("m", 1_000, 500) == pytest.approx(0.002 + 0.005)


def test_unknown_model_or_missing_tokens_has_no_cost() -> None:
    table = PricingTable({"m": ModelPrice(1, 1)})
    assert table.cost("other", 10, 10) is None
    assert table.cost(None, 10, 10) is None
    assert table.cost("m", None, 10) is None


def test_load_example_file() -> None:
    table = load_pricing(EXAMPLE)
    assert "example-small" in table
    assert len(table) == 2


@pytest.mark.parametrize(
    "text",
    [
        "m: {input: 1}",
        "m: {input: -1, output: 1}",
        "m: {input: yes, output: 1}",
        "m: {input: '1', output: 1}",
        "m: 3",
    ],
)
def test_rejects_malformed_prices(tmp_path: Path, text: str) -> None:
    path = tmp_path / "p.yaml"
    path.write_text(text)
    with pytest.raises(PricingError, match="'m'"):
        load_pricing(path)


def test_rejects_non_mapping_file(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    path.write_text("[1, 2]")
    with pytest.raises(PricingError, match="expected a mapping"):
        load_pricing(path)
