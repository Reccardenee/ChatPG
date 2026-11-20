"""Tracked regression gates for offline eval reports.

Floors live in `thresholds.json` so a report can state exactly which numbers it
was checked against.  Gates are advisory by default; `python -m evals ... --check`
turns a failed gate into a non-zero exit code.  Live model/judge floors are
pinned to the recorded local baseline (Qwen 2.5 7B): re-baseline them in the same
commit as a deliberate model change instead of silently relaxing a check.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Optional

from evals.report import markdown_table

THRESHOLDS_PATH = Path(__file__).with_name("thresholds.json")
CHECKS_SCHEMA_VERSION = 1
THRESHOLD_SECTIONS = (
    "retrieval",
    "contradictions",
    "classifier",
    "roleplay",
    "judge",
    "voice",
)


def load_thresholds(path: Path = THRESHOLDS_PATH) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != CHECKS_SCHEMA_VERSION:
        raise ValueError(
            f"{path} has schema_version {data.get('schema_version')!r}; "
            f"expected {CHECKS_SCHEMA_VERSION}"
        )
    missing = [section for section in THRESHOLD_SECTIONS if section not in data]
    if missing:
        raise ValueError(f"{path} is missing sections: {', '.join(missing)}")
    return data


def _check(
    name: str,
    value: Optional[float],
    threshold: float,
    *,
    op: str = ">=",
) -> dict[str, Any]:
    if value is None:
        passed: Optional[bool] = False
    elif op == "<=":
        passed = value <= threshold
    else:
        passed = value >= threshold
    return {
        "name": name,
        "value": value,
        "op": op,
        "threshold": threshold,
        "passed": passed,
    }


def _skip(name: str, reason: str) -> dict[str, Any]:
    return {
        "name": name,
        "value": None,
        "op": "n/a",
        "threshold": None,
        "passed": None,
        "detail": reason,
    }


def _rate(rows: list[dict[str, Any]], key: str) -> Optional[float]:
    if not rows:
        return None
    return sum(1 for row in rows if row.get(key)) / len(rows)


def _retrieval(payload: dict[str, Any], spec: dict[str, Any]):
    expected = spec.get("embedding_mode", "real")
    actual = payload.get("embedding_mode")
    if actual != expected:
        return [], f"embedding mode is {actual!r}; floors apply to {expected!r}"
    metrics = payload.get("metrics") or {}
    checks = [
        _check(f"retrieval/{key}", metrics.get(key), floor)
        for key, floor in spec["floors"].items()
    ]
    return checks, ""


def _contradictions(payload: dict[str, Any], spec: dict[str, Any]):
    mode = payload.get("mode")
    floors = spec.get(mode)
    if not floors:
        return [], f"no contradiction floors for mode {mode!r}"
    cases = payload.get("cases") or []
    if not cases:
        return [], "the report has no cases"
    checks = [_check(f"{mode}/passed_rate", _rate(cases, "passed"), floors["passed_rate"])]
    if mode == "scripted":
        checks.append(
            _check("scripted/current_rate", _rate(cases, "current_ok"), floors["current_rate"])
        )
        checks.append(
            _check(
                "scripted/superseded_hidden_rate",
                _rate(cases, "superseded_hidden"),
                floors["superseded_hidden_rate"],
            )
        )
    else:
        checks.append(_check("live/state_rate", _rate(cases, "state_ok"), floors["state_rate"]))
        checks.append(_check("live/fact_rate", _rate(cases, "fact_ok"), floors["fact_rate"]))
    return checks, ""


def _classifier(payload: dict[str, Any], spec: dict[str, Any]):
    metrics = payload.get("metrics") or {}
    checks = [
        _check(
            "classifier/json_final_failures",
            metrics.get("json_final_failures"),
            spec["json_final_failures_max"],
            op="<=",
        ),
        _check("classifier/accuracy", metrics.get("accuracy"), spec["accuracy_min"]),
    ]
    return checks, ""


def _roleplay(payload: dict[str, Any], spec: dict[str, Any]):
    deterministic = payload.get("deterministic") or {}
    if not deterministic.get("total"):
        return [], "the report has no deterministic phrase checks"
    checks = [
        _check(
            "roleplay/deterministic_rate",
            deterministic.get("rate"),
            spec["deterministic_rate_min"],
        )
    ]
    return checks, ""


def _judge(payload: dict[str, Any], spec: dict[str, Any]):
    metrics = payload.get("metrics") or {}
    checks = [
        _check(
            "judge/order_consistency",
            metrics.get("order_consistency"),
            spec["order_consistency_min"],
        )
    ]
    agreement = metrics.get("agreement")
    if agreement is None:
        checks.append(_skip("judge/agreement", "pairs have no human labels"))
    else:
        checks.append(_check("judge/agreement", agreement, spec["agreement_min"]))
    return checks, ""


def _voice(payload: dict[str, Any], spec: dict[str, Any]):
    summary = payload.get("summary") or {}
    checks: list[dict[str, Any]] = []
    for model, modes in summary.items():
        for mode, stats in modes.items():
            if stats.get("wer") is None:
                checks.append(_skip(f"{model}/{mode}/wer", "no readable words"))
            else:
                checks.append(
                    _check(f"{model}/{mode}/wer", stats["wer"], spec["wer_max"], op="<=")
                )
            # The production default enables the initial prompt; name checks
            # only apply to prompt-on conditions.
            if mode != "on":
                continue
            if stats.get("name_error_rate") is None:
                checks.append(_skip(f"{model}/on/name_error_rate", "no labeled names"))
            else:
                checks.append(
                    _check(
                        f"{model}/on/name_error_rate",
                        stats["name_error_rate"],
                        spec["name_error_rate_max"],
                        op="<=",
                    )
                )
    if not checks:
        return [], "the report has no voice results"
    return checks, ""


HANDLERS: dict[str, Callable[[dict[str, Any], dict[str, Any]], tuple[list, str]]] = {
    "retrieval": _retrieval,
    "contradictions": _contradictions,
    "classifier": _classifier,
    "roleplay": _roleplay,
    "judge": _judge,
    "voice": _voice,
}


def evaluate(
    payload: dict[str, Any],
    thresholds: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Compare one report payload against the tracked floors."""
    data = thresholds or load_thresholds()
    run = payload.get("run") or {}
    suite = run.get("suite") or payload.get("suite") or payload.get("kind") or ""
    config = run.get("config") or {}
    limit = config.get("limit")
    if limit:
        return {
            "schema_version": CHECKS_SCHEMA_VERSION,
            "suite": suite,
            "status": "skipped",
            "skipped_reason": (
                f"partial run (limit={limit}); regression floors apply to the full suite"
            ),
            "thresholds": data.get(suite),
            "checks": [],
        }
    handler = HANDLERS.get(suite)
    if handler is None:
        return {
            "schema_version": CHECKS_SCHEMA_VERSION,
            "suite": suite,
            "status": "skipped",
            "skipped_reason": f"no regression gates for {suite!r}",
            "thresholds": None,
            "checks": [],
        }

    checks, reason = handler(payload, data[suite])
    if not checks:
        status = "skipped"
    elif any(check["passed"] is False for check in checks):
        status = "failed"
    elif all(check["passed"] is None for check in checks):
        status = "skipped"
    else:
        status = "passed"
    return {
        "schema_version": CHECKS_SCHEMA_VERSION,
        "suite": suite,
        "status": status,
        "skipped_reason": reason,
        "thresholds": data[suite],
        "checks": checks,
    }


def _format_value(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def checks_markdown(checks: dict[str, Any]) -> str:
    """Render a report's regression checks for the Markdown companion."""
    if checks["status"] == "skipped":
        reason = checks.get("skipped_reason") or "not applicable"
        return f"_Skipped: {reason}._"
    rows = []
    for check in checks["checks"]:
        if check["passed"] is None:
            result = f"skipped ({check.get('detail') or 'not applicable'})"
        else:
            result = "pass" if check["passed"] else "**FAIL**"
        threshold = (
            "n/a"
            if check["threshold"] is None
            else f"{check['op']} {_format_value(check['threshold'])}"
        )
        rows.append([check["name"], _format_value(check["value"]), threshold, result])
    return markdown_table(["Check", "Value", "Floor", "Result"], rows)


def failed_checks(checks: dict[str, Any]) -> list[dict[str, Any]]:
    return [check for check in checks.get("checks", []) if check.get("passed") is False]
