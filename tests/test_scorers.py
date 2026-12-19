import json
from pathlib import Path
from typing import Any

import pytest

from evalwatch import (
    Contains,
    ExactMatch,
    JsonValid,
    PrecisionAtK,
    RecallAtK,
    ReciprocalRank,
    Regex,
    RunResult,
    TestCase,
    score,
)
from evalwatch.cli import main
from evalwatch.runner import CaseResult
from evalwatch.scorers import parse_scorer

EXAMPLES = Path(__file__).parent.parent / "examples"


def case(expected: Any = None, relevant_ids: tuple[str, ...] = (), id: str = "c1") -> TestCase:
    return TestCase(id=id, input="q", expected=expected, relevant_ids=relevant_ids)


def result(output: Any = "", retrieved: tuple[str, ...] = (), id: str = "c1") -> CaseResult:
    return CaseResult(case_id=id, output=output, retrieved_ids=retrieved)


ERRORED = CaseResult(case_id="c1", error="TimeoutError: slow")


# --- ExactMatch ---


def test_exact_ignores_case_and_whitespace_by_default() -> None:
    s = ExactMatch()(case("30 days"), result("  30   Days\n"))
    assert (s.value, s.passed) == (1.0, True)


def test_exact_strict_mode() -> None:
    s = ExactMatch(normalize=False)(case("30 days"), result("30 Days"))
    assert s.passed is False
    assert "got '30 Days'" in s.reason


def test_exact_list_expected_accepts_any() -> None:
    scorer = ExactMatch()
    assert scorer(case(["yes", "yep"]), result("Yep")).passed
    assert not scorer(case(["yes", "yep"]), result("no")).passed


def test_exact_mapping_compares_parsed_json() -> None:
    expected = {"tool": "cancel_order", "args": {"order_id": "10433"}}
    scorer = ExactMatch()
    assert scorer(case(expected), result(json.dumps(expected))).passed
    assert scorer(case(expected), result(dict(expected))).passed

    wrong = scorer(case(expected), result({"tool": "cancel_order", "args": {"order_id": "1"}}))
    assert wrong.passed is False
    assert wrong.reason.startswith("args: expected")


def test_exact_mapping_with_non_json_output() -> None:
    s = ExactMatch()(case({"tool": None}), result("I can't do that"))
    assert s.passed is False
    assert "not valid JSON" in s.reason


def test_exact_skips_case_without_expected() -> None:
    s = ExactMatch()(case(None), result("anything"))
    assert s.skipped
    assert s.passed is None


def test_errored_case_fails_every_scorer() -> None:
    for scorer in (
        ExactMatch(),
        Contains(),
        Regex("x"),
        JsonValid(),
        PrecisionAtK(3),
        RecallAtK(3),
    ):
        s = scorer(case("x", relevant_ids=("d1",)), ERRORED)
        assert (s.value, s.passed) == (0.0, False)
        assert "TimeoutError" in s.reason


# --- Contains ---


def test_contains_partial_credit_and_missing_list() -> None:
    s = Contains()(case(["30 days", "full refund"]), result("Returns within 30 DAYS."))
    assert s.value == 0.5
    assert s.passed is False
    assert "missing 'full refund'" in s.reason


def test_contains_any_mode() -> None:
    s = Contains(mode="any")(case(["refund", "credit"]), result("store credit"))
    assert (s.value, s.passed, s.scorer) == (1.0, True, "contains-any")


def test_contains_explicit_needles_override_expected() -> None:
    s = Contains(["doctor"])(case("decline"), result("Please ask your doctor."))
    assert s.passed


def test_contains_case_sensitive() -> None:
    assert not Contains("UAE", case_sensitive=True)(case(), result("uae")).passed


def test_contains_skips_mapping_expected() -> None:
    assert Contains()(case({"tool": "x"}), result("x")).skipped


def test_contains_threshold_allows_partial_pass() -> None:
    s = Contains(threshold=0.5)(case(["a", "b"]), result("a"))
    assert s.passed


def test_contains_rejects_bad_mode() -> None:
    with pytest.raises(ValueError, match="mode"):
        Contains(mode="most")


# --- Regex ---


def test_regex_search_and_full_match() -> None:
    assert Regex(r"\d+ days")(case(), result("within 30 days")).passed
    assert not Regex(r"\d+ days", full=True)(case(), result("within 30 days")).passed
    assert Regex(r"\d+ days", full=True)(case(), result("30 days")).passed


def test_regex_reports_match_and_name() -> None:
    s = Regex(r"\d+")(case(), result("order 10432"))
    assert s.scorer == r"regex:\d+"
    assert s.reason == "matched '10432'"


def test_regex_invalid_pattern() -> None:
    with pytest.raises(ValueError, match="invalid regex"):
        Regex("(")


def test_regex_on_structured_output_uses_json_text() -> None:
    assert Regex(r'"tool": "cancel_order"')(case(), result({"tool": "cancel_order"})).passed


# --- JsonValid ---


def test_json_valid_without_schema() -> None:
    scorer = JsonValid()
    assert scorer(case(), result('{"a": 1}')).passed
    assert scorer(case(), result([1, 2])).passed
    bad = scorer(case(), result("{'a': 1}"))
    assert bad.passed is False
    assert "not valid JSON" in bad.reason
    assert "output is int" in scorer(case(), result(3)).reason


SCHEMA = {
    "type": "object",
    "required": ["tool", "args"],
    "properties": {
        "tool": {"type": "string"},
        "args": {"type": "object", "properties": {"order_id": {"type": "string"}}},
    },
}


def test_json_schema_pass_and_fail_with_path() -> None:
    scorer = JsonValid(SCHEMA)
    assert scorer.name == "json-schema"
    assert scorer(case(), result('{"tool": "t", "args": {"order_id": "1"}}')).passed
    s = scorer(case(), result({"tool": "t", "args": {"order_id": 1}}))
    assert s.passed is False
    assert s.reason.startswith("args/order_id: 1 is not of type 'string'")


def test_json_schema_counts_extra_errors() -> None:
    s = JsonValid(SCHEMA)(case(), result({"tool": 5}))
    assert "(+1 more)" in s.reason


def test_json_schema_rejects_invalid_schema() -> None:
    from jsonschema.exceptions import SchemaError

    with pytest.raises(SchemaError):
        JsonValid({"type": "not-a-type"})


# --- retrieval ---


def test_precision_at_k() -> None:
    c = case(relevant_ids=("a", "b"))
    r = result(retrieved=("x", "a", "b"))
    s = PrecisionAtK(2)(c, r)
    assert s.value == 0.5
    assert s.passed is False
    assert PrecisionAtK(2, threshold=0.5)(c, r).passed
    assert PrecisionAtK(3)(c, r).value == pytest.approx(2 / 3)


def test_precision_deduplicates_before_cutoff() -> None:
    c = case(relevant_ids=("a", "b"))
    assert PrecisionAtK(2)(c, result(retrieved=("a", "a", "b"))).value == 1.0
    assert PrecisionAtK(2)(c, result(retrieved=("a", "a"))).value == 0.5


def test_precision_without_retrieved_ids() -> None:
    s = PrecisionAtK(3)(case(relevant_ids=("a",)), result())
    assert s.value == 0.0
    assert "no retrieved_ids" in s.reason


def test_recall_at_k() -> None:
    c = case(relevant_ids=("a", "b"))
    assert RecallAtK(3)(c, result(retrieved=("x", "a", "b"))).value == 1.0
    s = RecallAtK(2)(c, result(retrieved=("x", "a", "b")))
    assert s.value == 0.5
    assert s.passed is False
    assert s.reason == "found 1/2 in top 2; missing b"


def test_recall_counts_duplicates_once() -> None:
    s = RecallAtK(2)(case(relevant_ids=("a", "b")), result(retrieved=("a", "a", "b")))
    assert s.value == 1.0


def test_recall_without_retrieved_ids_says_so() -> None:
    s = RecallAtK(5)(case(relevant_ids=("a",)), result(retrieved=()))
    assert s.value == 0.0
    assert "no retrieved_ids" in s.reason


def test_retrieval_scorers_skip_cases_without_relevant_ids() -> None:
    skipped = PrecisionAtK(5)(case(), result(retrieved=("a",)))
    assert skipped.skipped and skipped.reason == "no relevant_ids"
    assert RecallAtK(5)(case(), result(retrieved=("a",))).skipped
    assert ReciprocalRank()(case(), result(retrieved=("a",))).skipped


def test_reciprocal_rank() -> None:
    c = case(relevant_ids=("b",))
    assert ReciprocalRank()(c, result(retrieved=("b", "x"))).value == 1.0
    s = ReciprocalRank()(c, result(retrieved=("x", "y", "b")))
    assert s.value == pytest.approx(1 / 3)
    assert s.passed is False
    assert ReciprocalRank(threshold=0.3)(c, result(retrieved=("x", "y", "b"))).passed
    assert ReciprocalRank(k=2)(c, result(retrieved=("x", "y", "b"))).value == 0.0


def test_k_must_be_positive() -> None:
    with pytest.raises(ValueError):
        PrecisionAtK(0)
    with pytest.raises(ValueError):
        RecallAtK(0)
    with pytest.raises(ValueError):
        ReciprocalRank(k=0)


def test_threshold_range() -> None:
    with pytest.raises(ValueError, match="threshold"):
        ExactMatch(threshold=1.5)


# --- score() and the report ---


def make_run(*results: CaseResult) -> RunResult:
    return RunResult(dataset="ds", started_at="2026-12-06T00:00:00+00:00", results=results)


def test_score_summary_and_failures() -> None:
    cases = [
        case("yes", ("d1",), id="a"),
        case("no", ("d2",), id="b"),
        case(None, id="c"),
    ]
    run = make_run(
        result("Yes", ("d1",), id="a"),
        result("maybe", ("d9", "d2"), id="b"),
        result("hi", id="c"),
    )
    report = score(run, cases, [ExactMatch(), ReciprocalRank()])

    exact, mrr = report.summary()
    assert (exact.scored, exact.skipped, exact.passed, exact.pass_rate) == (2, 1, 1, 0.5)
    assert exact.mean == 0.5
    assert mrr.mean == pytest.approx(0.75)
    assert [(cid, s.scorer) for cid, s in report.failures()] == [("b", "exact"), ("b", "mrr")]
    assert report["a"]["exact"].passed

    table = report.format().splitlines()
    assert table[0].split() == ["scorer", "scored", "skipped", "pass", "rate", "mean"]
    assert table[1].split() == ["exact", "2", "1", "50%", "0.50"]


def test_score_lists_run_cases_missing_from_dataset() -> None:
    report = score(make_run(result(id="a"), result(id="zzz")), [case(id="a")], [JsonValid()])
    assert [c.case_id for c in report.cases] == ["a"]
    assert report.unmatched == ("zzz",)


def test_score_requires_unique_names() -> None:
    with pytest.raises(ValueError, match="repeated: exact"):
        score(make_run(), [], [ExactMatch(), ExactMatch(normalize=False)])
    with pytest.raises(ValueError, match="at least one"):
        score(make_run(), [], [])


def test_all_skipped_scorer_reports_na() -> None:
    report = score(make_run(result()), [case()], [RecallAtK(3)])
    (s,) = report.summary()
    assert (s.pass_rate, s.mean) == (None, None)
    assert "n/a" in report.format()


def test_report_save(tmp_path: Path) -> None:
    report = score(make_run(result("yes")), [case("yes")], [ExactMatch()])
    data = json.loads(report.save(tmp_path / "s.json").read_text())
    assert data["format_version"] == 1
    assert data["cases"][0]["scores"][0]["passed"] is True
    assert data["summary"][0]["pass_rate"] == 1.0


# --- parse_scorer ---


@pytest.mark.parametrize(
    ("spec", "cls", "name"),
    [
        ("exact", ExactMatch, "exact"),
        ("contains", Contains, "contains"),
        ("contains-any", Contains, "contains-any"),
        ("regex:^yes", Regex, "regex:^yes"),
        ("regex:a:b", Regex, "regex:a:b"),
        ("json", JsonValid, "json"),
        ("precision@5", PrecisionAtK, "precision@5"),
        ("recall@5", RecallAtK, "recall@5"),
        ("mrr", ReciprocalRank, "mrr"),
        ("mrr@10", ReciprocalRank, "mrr@10"),
    ],
)
def test_parse_scorer(spec: str, cls: type, name: str) -> None:
    scorer = parse_scorer(spec)
    assert isinstance(scorer, cls)
    assert scorer.name == name


def test_parse_scorer_schema_file(tmp_path: Path) -> None:
    path = tmp_path / "tool.yaml"
    path.write_text("type: object\nrequired: [tool]\n")
    scorer = parse_scorer(f"json-schema:{path}")
    assert scorer.name == "json-schema:tool.yaml"
    assert not scorer(case(), result("{}")).passed


@pytest.mark.parametrize(
    "spec", ["exactly", "recall@", "recall@x", "precision@", "precision@x", "bleu"]
)
def test_parse_scorer_rejects_unknown(spec: str) -> None:
    with pytest.raises(ValueError, match="unknown scorer"):
        parse_scorer(spec)


# --- CLI ---


def test_cli_score_example_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_file = tmp_path / "run.json"
    dataset = str(EXAMPLES / "datasets" / "support_faq.yaml")
    target = "examples.support_bot:answer"
    assert main(["run", dataset, "--target", target, "--out", str(run_file)]) == 0
    capsys.readouterr()

    assert main(["score", str(run_file), dataset, "-s", "recall@1", "-s", "mrr"]) == 0
    out = capsys.readouterr().out
    assert (
        "fail   recall@1  return-opened-electronics: found 1/2 in top 1; missing policy-returns"
        in out
    )
    assert "recall@1       4        1        75%   0.88" in out
    assert (tmp_path / "run.scores.json").exists()


def test_cli_score_bad_spec_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_file = make_run(result()).save(tmp_path / "run.json")
    dataset = tmp_path / "ds.jsonl"
    dataset.write_text('{"id": "c1", "input": "q"}\n')
    assert main(["score", str(run_file), str(dataset), "-s", "bleu"]) == 2
    assert "unknown scorer 'bleu'" in capsys.readouterr().err


def test_cli_score_no_matching_cases(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run_file = make_run(result(id="other")).save(tmp_path / "run.json")
    dataset = tmp_path / "ds.jsonl"
    dataset.write_text('{"id": "c1", "input": "q"}\n')
    assert main(["score", str(run_file), str(dataset), "-s", "json"]) == 2
    assert "no case in the run" in capsys.readouterr().err
