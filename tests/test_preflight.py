"""Pre-flight regressions for malformed logs, failure streaks and attempt isolation."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from agent_harness.agent import EpisodeResult
from benchmarks.tau2_bench_lite import fresh_db_hash
from eval_runner import runner
from lab20 import preflight
from lab20.common import SLICES


def pilot_record():
    return {
        "task_id": "retail_001", "trial": 0, "attempt": 0, "status": "pass",
        "agent_tokens": {"input": 10, "cached_input": 0, "output": 5},
        "sim_tokens": {"input": 10, "output": 5}, "wall_clock_sec": 1.0,
        "initial_db_hash": fresh_db_hash(), "messages": [], "termination_reason": "user_stop",
    }


def write_pilot(path, records):
    (path / "results.jsonl").write_text(
        "\n".join(json.dumps(rec) for rec in records) + "\n", encoding="utf-8"
    )


def test_pilot_reports_missing_empty_and_invalid_json(tmp_path):
    assert "missing" in preflight.verify_pilot(tmp_path)[0]
    (tmp_path / "results.jsonl").write_text("", encoding="utf-8")
    assert "found 0" in preflight.verify_pilot(tmp_path)[0]
    (tmp_path / "results.jsonl").write_text("{broken", encoding="utf-8")
    assert "cannot read" in preflight.verify_pilot(tmp_path)[0]


@pytest.mark.parametrize("field,value,expected", [
    ("trial", True, "wrong type for trial"),
    ("attempt", 0.5, "wrong type for attempt"),
    ("wall_clock_sec", False, "wrong type for wall_clock_sec"),
    ("messages", {}, "wrong type for messages"),
    ("status", [], "wrong type for status"),
    ("status", "unknown", "invalid status"),
    ("status", "error", "environment problem"),
    ("termination_reason", "infra_error", "environment problem"),
    ("agent_tokens", {"input": 1, "output": 2}, "agent_tokens.cached_input"),
    ("sim_tokens", {"input": True, "output": 2}, "sim_tokens.input"),
])
def test_pilot_rejects_invalid_records(tmp_path, field, value, expected):
    rec = pilot_record()
    rec[field] = value
    write_pilot(tmp_path, [rec])
    assert any(expected in p for p in preflight.verify_pilot(tmp_path, expected_tasks=1))


def test_pilot_requires_fields_and_reports_dirty_attempt(tmp_path):
    rec = pilot_record()
    del rec["messages"]
    rec.update(trial=2, attempt=1, initial_db_hash="dirty")
    write_pilot(tmp_path, [rec])
    problems = preflight.verify_pilot(tmp_path, expected_tasks=1)
    assert any("missing messages" in p for p in problems)
    assert any("retail_001 trial=2 attempt=1" in p and "clean database" in p for p in problems)


def test_pilot_counts_tasks_rather_than_attempts_and_accepts_fail(tmp_path):
    rec = pilot_record()
    rec["status"] = "fail"
    write_pilot(tmp_path, [rec, {**rec, "trial": 1}])
    assert preflight.verify_pilot(tmp_path, expected_tasks=1) == []
    assert "found 1" in preflight.verify_pilot(tmp_path, expected_tasks=2)[0]
    write_pilot(tmp_path, [None, rec])
    assert any("expected an object" in p for p in preflight.verify_pilot(tmp_path, expected_tasks=1))


def health_events(points):
    start = datetime(2026, 12, 3, tzinfo=timezone.utc)
    return [{"ts": (start + timedelta(minutes=m)).isoformat(), "ok": ok, "error": None}
            for m, ok in points]


def test_fallback_does_not_merge_streaks_across_recovery():
    events = health_events([(0, False), (10, False), (11, True), (12, False), (22, False)])
    decision, reason = preflight.should_fallback(list(reversed(events)), 15.0, 15.0)
    assert decision is False and "10.0 min" in reason


@pytest.mark.parametrize("duration,expected", [(15, False), (15.01, True)])
def test_fallback_uses_strict_time_threshold_even_after_recovery(duration, expected):
    events = health_events([(0, False), (duration, False), (20, True)])
    assert preflight.should_fallback(events, 0.0, 15.0)[0] is expected


def test_fallback_empty_single_failure_and_budget_boundary():
    assert preflight.should_fallback([], 15.0, 15.0)[0] is False
    assert preflight.should_fallback(health_events([(0, False)]), 0.0, 15.0)[0] is False
    decision, reason = preflight.should_fallback([], 15.01, 15.0)
    assert decision is True and "$15.01" in reason and "$15.00" in reason


def test_runner_retries_get_new_database_and_clock(tmp_path, monkeypatch):
    environments = []

    def episode(task, env, *args, **kwargs):
        assert fresh_db_hash() == runner.end_state_hash(env.db)
        assert env.clock() == "2026-12-03T00:00:00Z"
        environments.append(env)
        env.db["dirty"] = True
        env.clock = lambda: "dirty clock"
        return EpisodeResult([], "rate_limited" if len(environments) == 1 else "user_stop")

    monkeypatch.setattr(runner, "run_episode", episode)
    monkeypatch.setattr(runner, "evaluate", lambda task, db: 1)
    summary = runner.run("tau2-bench-retail", SLICES / "retail_dev_task_ids.json",
                         2, 2.0, tmp_path, limit=1)
    assert summary["attempts"] == 3 and summary["completed_trials"] == 2
    assert len({id(env) for env in environments}) == 3


@pytest.mark.parametrize("cap,expected_attempts", [(0.25, 1), (0.49, 1), (0.5, 2)])
def test_runner_reserves_budget_before_next_attempt(tmp_path, monkeypatch, cap, expected_attempts):
    monkeypatch.setattr(runner, "run_episode", lambda *a, **kw: EpisodeResult([], "user_stop"))
    monkeypatch.setattr(runner, "evaluate", lambda task, db: 1)
    monkeypatch.setattr(runner.CostMeter, "attempt_total_usd", lambda self, rec: 0.25)
    summary = runner.run("tau2-bench-retail", SLICES / "retail_dev_task_ids.json",
                         3, cap, tmp_path, limit=1)
    assert summary["stopped_early"] is True and summary["attempts"] == expected_attempts
    assert summary["spent_usd"] <= cap
