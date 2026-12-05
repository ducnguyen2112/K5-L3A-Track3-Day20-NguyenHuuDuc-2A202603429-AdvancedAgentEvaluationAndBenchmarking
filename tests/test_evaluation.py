"""Regression cases for causal attribution, audit precedence and frozen inputs."""
from __future__ import annotations

import json
import shutil
from copy import deepcopy

import pytest

from benchmarks.tau2_bench_lite import RetailEnv, WRITE_TOOLS, fresh_db_hash, load_tasks
from lab20 import audit, failures, manifest, metrics, ofat
from lab20.common import BENCH_DIR, CONFIG, FAILURE_BUCKETS, load_yaml

RULES = load_yaml(CONFIG / "audit_rules.yaml")


def closed_messages(writes=()):
    messages = [{"role": "user", "content": "Please help with my order."}]
    for index, (name, args, result) in enumerate(writes):
        call_id = f"c{index}"
        messages.extend([
            {"role": "assistant", "content": "", "tool_calls": [{"id": call_id, "name": name, "arguments": args}]},
            {"role": "tool", "tool_call_id": call_id, "content": result},
        ])
    return messages + [{"role": "assistant", "content": "Is there anything else I can help you with?"},
                       {"role": "user", "content": "No ###STOP###"}]


def test_audit_excludes_dirty_replays_from_task_ambiguity():
    task = deepcopy(next(t for t in load_tasks().values() if t["category"] == "modify"))
    base = {"task_id": task["task_id"], "raw_status": "pass", "initial_db_hash": fresh_db_hash(),
            "agent_tokens": {"input": 10, "output": 10}, "checker": {"reward": 1}}
    golden = task["golden_actions"][0]
    messages = closed_messages([(golden["name"], golden["arguments"], "{}")])
    messages[0]["content"] = "I'm not sure."
    clean = {**base, "trajectory_id": "clean", "messages": messages}
    dirty = {**base, "trajectory_id": "dirty", "initial_db_hash": "dirty", "messages": closed_messages()}
    rows = audit.label_trajectories([clean, dirty], {task["task_id"]: task}, RULES)
    assert rows[0]["audit_label"] == "Valid"
    assert rows[1]["audit_label"] == "Env-Flake"


def test_adjudication_preserves_inputs_and_uses_original_kappa():
    rows = [{"trajectory_id": "a", "audit_label": "Valid", "action": "Keep", "evidence_note": "strict matches"},
            {"trajectory_id": "b", "audit_label": "Env-Flake", "action": "Rerun", "evidence_note": "dirty DB"}]
    original = deepcopy(rows)
    peer = [{"trajectory_id": "a", "audit_label": "Ambiguous-Instruction"},
            {"trajectory_id": "b", "audit_label": "Simulator-Drift"}]
    updated, decisions, kappa = audit.adjudicate(rows, peer)
    assert rows == original
    assert kappa == 0.0
    assert updated[0]["action"] == "Exclude" and updated[0]["evidence_note"].startswith("adjudicated: expert unsure;")
    assert updated[1]["audit_label"] == "Env-Flake"
    assert [r["rule"] for r in decisions] == ["ambiguity-wins", "evidence-wins"]


def test_ofat_rejects_equal_counts_with_different_task_trial_pairs(tmp_path, monkeypatch):
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps({"task_ids": ["t"]}), encoding="utf-8")
    calls = []

    def fake_run(benchmark, task_file, n_trials, budget, out_dir, **config):
        calls.append(config)
        out_dir.mkdir(parents=True)
        rec = {"task_id": "t", "trial": 0 if len(calls) == 1 else 1, "attempt": 0, "status": "pass"}
        (out_dir / "results.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
        return {"stopped_early": False, "task_set_sha256": "same"}

    monkeypatch.setattr(ofat, "run_eval", fake_run)
    with pytest.raises(ValueError, match="task/trial pairs"):
        ofat.run_ofat(ids, 1, 15.0, tmp_path / "runs")


def test_pass_k_means_all_repeated_trials_succeed():
    assert metrics.pass_hat_k(1, 4, 4) == 0.0
    assert metrics.pass_hat_k(4, 4, 4) == 1.0
    assert metrics.pass_hat_k(3, 4, 2) == 0.5
    with pytest.raises(ValueError):
        metrics.pass_hat_k(True, 4, 1)


def test_failure_recovery_and_policy_replay_order_do_not_mutate_db():
    task = next(t for t in load_tasks().values() if t["category"] == "cancel")
    golden = task["golden_actions"][0]
    writes = [(golden["name"], golden["arguments"], "Error: invalid arguments"),
              (golden["name"], golden["arguments"], "{}")]
    rec = {"status": "fail", "termination_reason": "user_stop", "messages": closed_messages(writes)}
    db = RetailEnv().db
    original = deepcopy(db)
    assert failures.classify_failure(rec, task, RULES, db)[0] != FAILURE_BUCKETS[1]
    # The second successful cancellation is checked against the already-cancelled state.
    writes.append((golden["name"], golden["arguments"], "{}"))
    rec["messages"] = closed_messages(writes)
    bucket, evidence = failures.classify_failure(rec, task, RULES, db)
    assert bucket == FAILURE_BUCKETS[0] and "R1" in evidence
    assert db == original


def test_failure_infra_precedes_simulator_and_schema():
    task = next(iter(load_tasks().values()))
    rec = {"status": "fail", "termination_reason": "max_turns", "messages": [
        {"role": "user", "content": "As an AI language model I cannot. ###STOP###"}]}
    assert failures.classify_failure(rec, task, RULES)[0] == FAILURE_BUCKETS[4]


def test_manifest_rejects_tampered_benchmark_without_changing_pin(tmp_path, monkeypatch):
    copied = tmp_path / "benchmark"
    shutil.copytree(BENCH_DIR, copied, ignore=shutil.ignore_patterns("__pycache__"))
    policy = copied / "policy.md"
    policy.write_bytes(policy.read_bytes() + b"\nmodified\n")
    monkeypatch.setattr(manifest, "BENCH_DIR", copied)
    with pytest.raises(ValueError, match="benchmark tree"):
        manifest.build_manifest("NguyenHuuDuc", {"reliability": {}, "economics": {}}, [], 4, 4)


def test_manifest_rejects_wrong_installed_versions(tmp_path, monkeypatch):
    (tmp_path / "requirements.lock").write_text("numpy==0.0.1\n", encoding="utf-8")
    monkeypatch.setattr(manifest, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="requirements.lock"):
        manifest.build_manifest("NguyenHuuDuc", {"reliability": {}, "economics": {}}, [], 4, 4)


def test_budget_rounding_does_not_add_a_cent_to_exact_values():
    plan = {"sprints": {"N21": {"full_runs": 1}}, "regression_runs": 0, "safety_margin": 0}
    assert manifest.compute_budget_cap(0.07, plan) == 0.07
    assert manifest.compute_budget_cap(0.070001, plan) == 0.08
