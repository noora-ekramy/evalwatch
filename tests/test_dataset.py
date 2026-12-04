from __future__ import annotations

import json
from pathlib import Path

import pytest

from evalwatch import Dataset, DatasetError, TestCase, load_dataset

EXAMPLES = Path(__file__).parent.parent / "examples" / "datasets"


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def jsonl(*rows: object) -> str:
    return "\n".join(json.dumps(r) for r in rows) + "\n"


# --- loading ---------------------------------------------------------------------------------


@pytest.mark.parametrize("example", sorted(EXAMPLES.iterdir()), ids=lambda p: p.name)
def test_bundled_examples_load(example: Path) -> None:
    assert len(load_dataset(example)) > 0


def test_yaml_with_header() -> None:
    ds = load_dataset(EXAMPLES / "support_faq.yaml")
    assert ds.name == "support-faq"
    assert ds.description.startswith("Questions a support assistant")
    case = ds["return-window"]
    assert case.expected == "30 days from delivery"
    assert case.relevant_ids == ("policy-returns",)
    assert case.context[0].startswith("Items can be returned")


def test_jsonl_with_structured_input_and_expected() -> None:
    ds = load_dataset(EXAMPLES / "order_agent.jsonl")
    assert ds.name == "order_agent"
    case = ds["cancel-order"]
    assert case.input == {"message": "Cancel my order 10433 please", "user_id": "u-17"}
    assert case.expected == {"tool": "cancel_order", "args": {"order_id": "10433"}}


def test_plain_yaml_list(tmp_path: Path) -> None:
    path = write(tmp_path, "s.yml", "- id: a\n  input: hi\n- id: b\n  input: bye\n")
    assert [c.id for c in load_dataset(path)] == ["a", "b"]


def test_json_list(tmp_path: Path) -> None:
    path = write(tmp_path, "s.json", json.dumps([{"id": "a", "input": "hi"}]))
    assert load_dataset(path).cases == (TestCase(id="a", input="hi"),)


def test_jsonl_skips_blank_lines(tmp_path: Path) -> None:
    path = write(tmp_path, "s.jsonl", '\n{"id": "a", "input": "x"}\n\n')
    assert len(load_dataset(path)) == 1


def test_expected_may_be_list_of_acceptable_answers(tmp_path: Path) -> None:
    path = write(
        tmp_path, "s.jsonl", jsonl({"id": "a", "input": "x", "expected": ["30", "thirty"]})
    )
    assert load_dataset(path)["a"].expected == ["30", "thirty"]


def test_name_override(tmp_path: Path) -> None:
    path = write(tmp_path, "s.jsonl", jsonl({"id": "a", "input": "x"}))
    assert load_dataset(path, name="custom").name == "custom"


# --- dataset helpers -------------------------------------------------------------------------


def make_dataset() -> Dataset:
    return Dataset(
        name="d",
        cases=(
            TestCase(id="1", input="a", tags=("returns",)),
            TestCase(id="2", input="b", tags=("returns", "electronics")),
            TestCase(id="3", input="c", tags=("shipping",)),
        ),
    )


def test_filter_by_tags() -> None:
    ds = make_dataset()
    assert [c.id for c in ds.filter(tags=["returns"])] == ["1", "2"]
    assert [c.id for c in ds.filter(tags=["returns"], exclude_tags=["electronics"])] == ["1"]
    assert [c.id for c in ds.filter(exclude_tags=["returns"])] == ["3"]


def test_tag_counts_and_lookup() -> None:
    ds = make_dataset()
    assert ds.tag_counts() == {"returns": 2, "electronics": 1, "shipping": 1}
    assert ds["3"].input == "c"
    with pytest.raises(KeyError):
        ds["missing"]


# --- validation errors -----------------------------------------------------------------------


def problems_for(tmp_path: Path, name: str, text: str) -> list[str]:
    with pytest.raises(DatasetError) as exc:
        load_dataset(write(tmp_path, name, text))
    return exc.value.problems


def test_reports_every_problem_with_location(tmp_path: Path) -> None:
    text = jsonl(
        {"id": "ok", "input": "fine"},
        {"input": "no id"},
        {"id": "no-input"},
        {"id": "bad-tags", "input": "x", "tags": "returns"},
    )
    problems = problems_for(tmp_path, "s.jsonl", text)
    assert problems == [
        "line 2: 'id' is required and must be a non-empty string",
        "line 3 (id='no-input'): 'input' is required",
        "line 4 (id='bad-tags'): 'tags' must be a list of strings",
    ]


def test_duplicate_ids(tmp_path: Path) -> None:
    text = jsonl({"id": "a", "input": "x"}, {"id": "a", "input": "y"})
    assert problems_for(tmp_path, "s.jsonl", text) == [
        "line 2: duplicate id 'a' (first used at line 1)"
    ]


def test_unknown_field_suggests_fix(tmp_path: Path) -> None:
    text = jsonl({"id": "a", "input": "x", "expcted": "y"})
    assert problems_for(tmp_path, "s.jsonl", text) == [
        "line 1 (id='a'): unknown field 'expcted' (did you mean 'expected'?)"
    ]


def test_invalid_json_line(tmp_path: Path) -> None:
    problems = problems_for(tmp_path, "s.jsonl", '{"id": "a", "input": "x"}\n{oops}\n')
    assert len(problems) == 1
    assert problems[0].startswith("line 2: invalid JSON")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("input", "   ", "'input' must be a non-empty string or a mapping"),
        ("input", 5, "'input' must be a non-empty string or a mapping"),
        ("expected", 5, "'expected' must be a string, a list of strings, or a mapping"),
        ("expected", [], "'expected' must be a string, a list of strings, or a mapping"),
        ("context", ["ok", 3], "'context' must be a list of strings"),
        ("relevant_ids", "doc-1", "'relevant_ids' must be a list of strings"),
        ("metadata", ["x"], "'metadata' must be a mapping"),
    ],
)
def test_field_types(tmp_path: Path, field: str, value: object, message: str) -> None:
    case = {"id": "a", "input": "x", field: value}
    assert problems_for(tmp_path, "s.jsonl", jsonl(case)) == [f"line 1 (id='a'): {message}"]


def test_case_must_be_mapping(tmp_path: Path) -> None:
    assert problems_for(tmp_path, "s.yaml", "- just a string\n") == [
        "case 1: expected a mapping, got str"
    ]


def test_yaml_header_problems(tmp_path: Path) -> None:
    assert problems_for(tmp_path, "s.yaml", "name: x\ncase: []\n") == [
        "top level: unknown field 'case' (did you mean 'cases'?)",
        "top level: missing 'cases'",
    ]


def test_yaml_syntax_error(tmp_path: Path) -> None:
    problems = problems_for(tmp_path, "s.yaml", "- id: a\n  input: [unclosed\n")
    assert problems[0].startswith("could not parse YAML")


def test_not_a_list(tmp_path: Path) -> None:
    assert problems_for(tmp_path, "s.json", '"hello"') == [
        "expected a list of cases, or a mapping with a 'cases' list"
    ]


def test_empty_file(tmp_path: Path) -> None:
    assert problems_for(tmp_path, "s.jsonl", "\n\n") == ["no test cases found"]


def test_unsupported_suffix_and_missing_file(tmp_path: Path) -> None:
    assert "unsupported file type '.csv'" in problems_for(tmp_path, "s.csv", "id,input\n")[0]
    with pytest.raises(DatasetError, match="file not found"):
        load_dataset(tmp_path / "nope.jsonl")


def test_error_message_lists_problems(tmp_path: Path) -> None:
    path = write(tmp_path, "s.jsonl", jsonl({"input": "x"}, {"id": "b"}))
    with pytest.raises(DatasetError) as exc:
        load_dataset(path)
    assert str(exc.value).startswith(f"{path}: 2 problems\n  - line 1:")


def test_duplicate_id_reported_even_when_first_case_is_invalid(tmp_path: Path) -> None:
    text = jsonl({"id": "a", "input": 5}, {"id": "a", "input": "y"})
    assert problems_for(tmp_path, "s.jsonl", text) == [
        "line 1 (id='a'): 'input' must be a non-empty string or a mapping",
        "line 2: duplicate id 'a' (first used at line 1)",
    ]
