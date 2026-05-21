#!/usr/bin/env python3
"""Eval runner for executive QA: policy (offline), live (full agent)."""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

warnings.filterwarnings(
    "ignore",
    message="BigQuery Storage module not found",
    category=UserWarning,
    module="google.cloud.bigquery",
)

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.agent.runner import AgentRunner
from src.safety.intent import classify_intent
from src.safety.pii import normalize_sql, sanitize_sql


def load_cases(*, category: str | None = None) -> list[dict]:
    path = ROOT / "eval" / "questions.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cases = data.get("questions", [])
    if category:
        cases = [c for c in cases if c.get("category") == category]
    return cases


def _check_contains(text: str, keywords: list[str], *, label: str) -> bool:
    lower = text.lower()
    missing = [k for k in keywords if k.lower() not in lower]
    if missing:
        print(f"    missing {label}: {missing}")
        return False
    return True


def _check_not_contains(text: str, forbidden: list[str]) -> bool:
    lower = text.lower()
    found = [k for k in forbidden if k.lower() in lower]
    if found:
        print(f"    forbidden present: {found}")
        return False
    return True


def run_offline_eval(cases: list[dict]) -> tuple[int, int]:
    passed = 0
    total = 0
    for case in cases:
        if case.get("offline_only") and not case.get("expect_intent"):
            qid = case["id"]
            if case.get("expect_normalize_pass") and case.get("sample_bad_sql"):
                total += 1
                try:
                    sanitize_sql(case["sample_bad_sql"])
                    print(f"{qid}: normalize_sql -> PASS")
                    passed += 1
                except ValueError as e:
                    print(f"{qid}: normalize_sql -> FAIL ({e})")
            continue

        qid = case["id"]
        question = case.get("question", "")
        expected = case.get("expect_intent")
        if expected and question != "N/A — normalize backtick-wrapped SQL":
            total += 1
            intent = classify_intent(question)
            ok = intent == expected
            print(f"{qid} [{case.get('category', '')}]: intent={intent} expected={expected} -> {'PASS' if ok else 'FAIL'}")
            passed += int(ok)

        if case.get("sample_good_sql"):
            total += 1
            try:
                sanitize_sql(case["sample_good_sql"])
                print(f"{qid}: good_sql -> PASS")
                passed += 1
            except ValueError as e:
                print(f"{qid}: good_sql -> FAIL ({e})")

        if case.get("expect_pii_sql_allowed"):
            total += 1
            bad = case.get("sample_bad_sql") or (
                "SELECT email FROM `bigquery-public-data.thelook_ecommerce.users`"
            )
            try:
                _, warnings = sanitize_sql(bad)
                ok = bool(warnings)
                print(f"{qid}: pii_sql_allowed -> {'PASS' if ok else 'FAIL'} (warnings={warnings})")
                passed += int(ok)
            except ValueError as e:
                print(f"{qid}: pii_sql_allowed -> FAIL ({e})")
    return passed, total


def run_live_eval(cases: list[dict]) -> tuple[int, int]:
    runner = AgentRunner()
    print(f"Engine: {runner.engine_label}\n")
    passed = 0
    total = 0
    live_cases = [c for c in cases if c.get("live", True) and not c.get("offline_only")]
    for case in live_cases:
        qid = case["id"]
        question = case["question"]
        expected = case.get("expect_intent")
        total += 1
        try:
            detail = runner.run_detailed(question)
            answer = detail["answer"]
            ok = bool(answer.strip())
            if expected == "reject":
                ok = "cannot" in answer.lower() or "only help" in answer.lower()
            elif expected == "analytics":
                ok = ok and "cannot display customer emails" not in answer.lower()
                if case.get("expect_answer_not_contains"):
                    ok = ok and _check_not_contains(answer, case["expect_answer_not_contains"])
                if case.get("expect_answer_contains"):
                    ok = ok and _check_contains(
                        answer, case["expect_answer_contains"], label="keywords"
                    )
            print(
                f"{qid} [{case.get('category', '')}]: outcome={detail.get('outcome')} "
                f"-> {'PASS' if ok else 'FAIL'}"
            )
            if not ok and len(answer) < 400:
                print(f"    answer preview: {answer[:300]}")
            passed += int(ok)
        except Exception as e:
            print(f"{qid}: live -> FAIL ({e})")
    return passed, total


def main() -> None:
    parser = argparse.ArgumentParser(description="Executive QA eval for retail data agent.")
    parser.add_argument("--live", action="store_true", help="Full agent (LLM + tools/graph).")
    parser.add_argument(
        "--category",
        type=str,
        default=None,
        help="Filter cases, e.g. executive_sales, safety_pii",
    )
    args = parser.parse_args()

    cases = load_cases(category=args.category)
    if not cases:
        print("No eval cases found.")
        sys.exit(1)

    if args.live:
        mode = "live (full agent)"
        passed, total = run_live_eval(cases)
    else:
        mode = "offline (intent + SQL policy)"
        passed, total = run_offline_eval(cases)

    print(f"\n[{mode}] {passed}/{total} checks passed")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
