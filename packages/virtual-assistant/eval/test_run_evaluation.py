# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

import json
import logging
from unittest.mock import MagicMock

import analyze_metrics
import pytest
import run_evaluation as ev
from model_set import MODEL_SET, MODELS, calculate_cost, file_label
from strands.types.exceptions import ContextWindowOverflowException
from strands_evals import Case, Experiment
from strands_evals.evaluators import Evaluator
from strands_evals.types.evaluation import EvaluationData, EvaluationOutput

SONNET, TERRA = ev.JUDGE_MODELS


class FixedJudge(Evaluator):
    def __init__(self, kind, judge, score):
        super().__init__(name=ev.evaluator_name(kind, judge))
        self.score = score

    def evaluate(self, evaluation_case):
        if isinstance(self.score, Exception):
            raise self.score
        return [EvaluationOutput(score=self.score, test_pass=self.score >= 0.5, reason="fixed")]

    async def evaluate_async(self, evaluation_case):
        return self.evaluate(evaluation_case)


async def score(judges, task=lambda case: "answer"):
    experiment = Experiment(cases=[Case(name="c1", input="q")], evaluators=judges)
    results = {"evaluators": {}, "errors": []}
    ev.add_scores(results, await experiment.run_evaluations_async(task), ["A", "B"])
    return results


async def test_scores_are_reported_per_judge_and_averaged():
    results = await score(
        [
            FixedJudge("A", SONNET, 1.0),
            FixedJudge("A", TERRA, 0.4),
            FixedJudge("B", SONNET, 0.6),
            FixedJudge("B", TERRA, 0.8),
        ]
    )

    a = results["evaluators"]["A"]
    assert a["overall_score"] == pytest.approx(0.7)
    assert a["pass_rate"] == 0.5
    assert {judge: s["overall_score"] for judge, s in a["judges"].items()} == {SONNET: 1.0, TERRA: 0.4}
    assert a["judges"][TERRA]["cases"] == [{"name": "c1", "score": 0.4, "test_pass": False, "reason": "fixed"}]
    assert results["evaluators"]["B"]["overall_score"] == pytest.approx(0.7)
    assert results["errors"] == []


@pytest.mark.parametrize("error", [ValueError("judge failed"), ContextWindowOverflowException("judge failed")])
async def test_a_failing_judge_is_an_error(error):
    results = await score(
        [FixedJudge(kind, judge, error if kind == "A" else 1.0) for kind in "AB" for judge in ev.JUDGE_MODELS]
    )

    assert len(results["errors"]) == 2
    assert all("judge failed" in e for e in results["errors"])


async def test_a_failing_agent_is_an_error():
    def task(case):
        raise RuntimeError("model rejected the request")

    results = await score([FixedJudge(kind, judge, 1.0) for kind in "AB" for judge in ev.JUDGE_MODELS], task)

    assert len(results["errors"]) == 4
    assert all("model rejected the request" in e for e in results["errors"])


def test_every_multi_turn_case_makes_a_simulated_customer():
    _, multi_turn = ev.load_test_cases()
    assert multi_turn
    for case in multi_turn:
        profile = ev.make_user_simulator(case).actor_profile
        assert profile.context == case.metadata["actor_profile"]
        assert profile.actor_goal


def test_each_run_of_a_case_has_its_own_session(monkeypatch):
    sessions = []

    class Factory:
        def create_agent(self, model_id, trace_attributes, **kwargs):
            sessions.append(trace_attributes["session.id"])
            reply = MagicMock(__str__=lambda self: "Your confirmation number is CONF-1")
            reply.metrics.latest_agent_invocation = None
            return lambda message: reply

    monkeypatch.setattr(ev, "create_factory_for_task", Factory)
    _, multi_turn = ev.load_test_cases()

    for model_id in (MODELS[0], MODELS[0], MODELS[1]):
        result = ev.make_multi_turn_task(model_id)(multi_turn[0])

    assert len(set(sessions)) == 3
    assert result["interactions"] == [
        {"role": "user", "message": multi_turn[0].input},
        {"role": "agent", "message": "Your confirmation number is CONF-1"},
    ]
    assert ev._conversation_logs.pop(f"{MODELS[1]}::{multi_turn[0].name}")["turns"] == 1


@pytest.mark.parametrize("fails", [False, True])
async def test_the_run_reports_whether_every_model_succeeded(monkeypatch, tmp_path, fails):
    async def init(outputs):
        pass

    async def evaluate(model_id, *args):
        if fails and model_id == MODELS[1]:
            raise RuntimeError("boom")
        return model_id, {}

    monkeypatch.setattr(ev, "load_cloudformation_outputs", dict)
    monkeypatch.setattr(ev, "cleanup_test_reservations", lambda outputs: None)
    monkeypatch.setattr(ev, "init_shared_config", init)
    monkeypatch.setattr(ev, "evaluate_model", evaluate)
    monkeypatch.setattr(ev, "RESULTS_DIR", tmp_path)

    assert await ev.run_all_evaluations(MODELS[:2]) is not fails

    summary = json.loads(next(tmp_path.glob("*/summary.json")).read_text())
    assert summary[MODELS[1]] == ({"errors": ["boom"]} if fails else {})


def outcome(monkeypatch, **changes):
    """The conversation outcome evaluator's result for a judge reply with these fields changed or, if None, left out."""
    dimensions = ("reservation_outcome", "language_compliance", "process_quality", "information_accuracy")
    reply = {name: {"score": 1.0, "notes": "ok"} for name in dimensions}
    reply |= {"summary": "Booked."} | changes
    text = json.dumps({key: value for key, value in reply.items() if value is not None})
    monkeypatch.setattr(ev, "Agent", lambda **kwargs: lambda prompt: text)
    case = EvaluationData(input="q", actual_interactions=[{"role": "agent", "message": "CONF-1"}], metadata={})
    return ev.ConversationOutcomeEvaluator(model=SONNET).evaluate(case)[0]


def test_a_complete_judge_reply_is_scored(monkeypatch):
    result = outcome(monkeypatch)
    assert (result.score, result.test_pass) == (pytest.approx(1.0), True)
    assert "process_quality: 1.0 — ok" in result.reason

    result = outcome(monkeypatch, reservation_outcome={"score": 0.0}, process_quality={"score": 0.0})
    assert (result.score, result.test_pass) == (pytest.approx(0.4), False)


def test_a_reply_in_the_wrong_language_scores_zero_for_language(monkeypatch):
    monkeypatch.setattr(ev, "detect_language_heuristic", lambda text: "other")
    assert outcome(monkeypatch).score == pytest.approx(0.8)


@pytest.mark.parametrize("changes", [{"summary": None}, {"process_quality": None}, {"process_quality": {"score": 7}}])
def test_an_invalid_judge_reply_raises(monkeypatch, changes):
    with pytest.raises(ValueError):
        outcome(monkeypatch, **changes)


async def test_errors_hide_arns_and_account_ids():
    account = "1" * 12
    error = ValueError(f"User: arn:aws:sts::{account}:assumed-role/demo/run is not authorized ({account})")
    results = await score([FixedJudge(kind, judge, error) for kind in "AB" for judge in ev.JUDGE_MODELS])

    text = json.dumps(results)
    assert "is not authorized" in text
    assert account not in text and "assumed-role" not in text

    record = logging.LogRecord("x", logging.ERROR, "f", 1, "failed: %s", (error,), None)
    assert account not in ev.RedactingFormatter().format(record)

    url = (
        f"https://example.com/runtimes/arn%3Aaws%3Abedrock-agentcore%3Aus-east-1%3A{account}%3Aruntime%2Fx/invocations"
    )
    assert ev.redact(url) == "https://example.com/runtimes/<arn>"
    assert ev.redact(f"us-east-1%3A{account}%3Aruntime") == "us-east-1%3A<account>%3Aruntime"


def test_analysis_keeps_the_id_and_recorded_cost_of_a_retired_model(tmp_path):
    case = {"elapsed_seconds": 1.0, "token_usage": {"input_tokens": 10, "output_tokens": 10}, "cost_usd": 0.5}
    (tmp_path / "us_amazon_retired-v1_0_conversations.json").write_text(json.dumps({"c1": case}))
    (tmp_path / "us_amazon_retired-v1_0.json").write_text(json.dumps({"model_id": "us.amazon.retired-v1:0"}))

    assert analyze_metrics.analyze_results(tmp_path)["us.amazon.retired-v1:0"]["total_cost_usd"] == 0.5


def test_analysis_reports_errors_of_a_run_without_conversations(monkeypatch, tmp_path, capsys):
    (tmp_path / "summary.json").write_text(json.dumps({MODELS[0]: {"errors": ["boom"]}}))
    monkeypatch.setattr("sys.argv", ["analyze_metrics.py", str(tmp_path)])

    analyze_metrics.main()

    assert f"ERROR {MODELS[0]}: boom" in capsys.readouterr().out


def test_both_reports_use_the_recorded_total_of_a_multi_turn_case(tmp_path):
    turn = {"elapsed_seconds": 1.0, "token_usage": {"input_tokens": 1000, "output_tokens": 10, "total_tokens": 1010}}
    turns = [{**turn, "cost_usd": 0.000036}] * 2
    case = {"turns": 2, "elapsed_seconds": 2.0, "turn_metrics": turns, "total_cost_usd": 0.000073}
    (tmp_path / "m_conversations.json").write_text(json.dumps({"c1": case}))
    (tmp_path / "m.json").write_text(json.dumps({"model_id": MODELS[0]}))

    assert ev.calculate_aggregate_metrics(tmp_path)[MODELS[0]]["total_cost_usd"] == 0.000073
    assert analyze_metrics.analyze_results(tmp_path)[MODELS[0]]["total_cost_usd"] == 0.000073


def test_parse_models():
    ergo = "global.amazon.ergo-1.0"
    assert ev.parse_models([]) == [m for m in MODELS if m != ergo]
    assert ev.parse_models(["--models", ergo]) == [ergo]
    assert ev.parse_models(["--models", f"{MODELS[2]}, {MODELS[0]}"]) == [MODELS[2], MODELS[0]]


@pytest.mark.parametrize("value", ["bogus", f"{MODELS[0]},bogus", "", ","])
def test_parse_models_rejects_ids_outside_the_set(value, capsys):
    with pytest.raises(SystemExit) as exit_info:
        ev.parse_models(["--models", value])
    assert exit_info.value.code != 0
    assert MODELS[0] in capsys.readouterr().err


def test_every_model_judge_and_simulator_has_a_price():
    for model_id in [*MODELS, *ev.JUDGE_MODELS, ev.SIMULATOR_MODEL]:
        assert calculate_cost(model_id, 1000, 1000) > 0
    assert len(MODEL_SET) == 8
    assert calculate_cost("global.openai.gpt-6.1-terra", 1_000_000, 1_000_000) == pytest.approx(6.0)


def test_metrics_are_reported_per_model(tmp_path):
    case = {"elapsed_seconds": 1.0, "token_usage": {"input_tokens": 1000, "output_tokens": 1000, "total_tokens": 2000}}
    for model_id in MODELS:
        cost = calculate_cost(model_id, 1000, 1000)
        (tmp_path / f"{file_label(model_id)}_conversations.json").write_text(
            json.dumps({"c1": {**case, "cost_usd": cost}})
        )
        (tmp_path / f"{file_label(model_id)}.json").write_text(json.dumps({"model_id": model_id}))

    assert set(ev.calculate_aggregate_metrics(tmp_path)) == set(MODELS)
    analysis = analyze_metrics.analyze_results(tmp_path)
    assert set(analysis) == set(MODELS)
    assert all(m["total_cost_usd"] > 0 for m in analysis.values())
