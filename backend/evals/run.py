"""Evaluation harness: python -m evals.run [--limit N] [--delay S]

30 deterministic cases against the real app (in-process via TestClient, so
the exact API path is exercised). The runner never approves a ticket, so
eval runs leave `tickets` untouched and the suite is repeatable; each case
uses a fresh thread_id.

Metrics are plain code checks against expected values — no LLM judge, so
results don't drift with a judge model:
- routing accuracy: correct route / cases run
- source accuracy: docs cases expecting an answer whose expected file is cited
- correct refusals: refusal-expected cases (docs refusals + clarify routes)
  that were actually refused / refusal-expected cases
- latency: median and p95 around each /chat call

Pacing: the Groq free tier here allows 8000 tokens/minute, and a 30-case run
needs roughly 35k tokens, so the default delay spaces calls out instead of
hammering into 429s and measuring rate-limit noise.
"""

import argparse
import json
import math
import statistics
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CASES = BACKEND_DIR / "evals" / "cases.jsonl"
RESULTS_DIR = BACKEND_DIR / "evals" / "results"


def load_cases(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, math.ceil(pct / 100 * len(ordered)) - 1)  # nearest-rank
    return ordered[idx]


def score_case(case: dict, status_code: int, body: dict) -> dict:
    result = {
        "id": case["id"],
        "expect_route": case["expect_route"],
        "actual_route": body.get("route") if status_code == 200 else None,
        "status": body.get("status") if status_code == 200 else None,
        "sources": body.get("sources", []),
        "refused": bool(body.get("refused", False)),
        "http_status": status_code,
        "route_ok": False,
        "source_ok": None,
        "refusal_ok": None,
        "support_ok": None,
        "detail": "",
    }
    if status_code != 200:
        result["detail"] = f"HTTP {status_code}: {body.get('detail', body)}"[:300]
        return result

    result["route_ok"] = body.get("route") == case["expect_route"]

    if case["expect_route"] == "docs":
        if case.get("expect_refusal"):
            result["refusal_ok"] = bool(body.get("refused"))
        elif case.get("expect_source"):
            result["source_ok"] = case["expect_source"] in body.get("sources", [])

    if case["expect_route"] == "support":
        if case.get("expect_duplicate_of"):
            ticket = body.get("ticket") or {}
            result["support_ok"] = ticket.get("thread_id") == case["expect_duplicate_of"]
            result["detail"] = f"ticket={ticket.get('thread_id')}"
        elif case.get("expect_draft"):
            result["support_ok"] = body.get("status") == "pending_approval" and bool(
                body.get("draft")
            )

    if case["expect_route"] == "clarify":
        result["refusal_ok"] = body.get("route") == "clarify"

    return result


def summarise(results: list[dict]) -> dict:
    def frac(items, key):
        vals = [r[key] for r in items if r.get(key) is not None]
        return (sum(1 for v in vals if v), len(vals))

    latencies = [r["latency_ms"] for r in results]
    route_hit, _ = frac(results, "route_ok")
    src_hit, src_total = frac(results, "source_ok")
    ref_hit, ref_total = frac(results, "refusal_ok")
    sup_hit, sup_total = frac(results, "support_ok")
    errors = sum(1 for r in results if r["http_status"] != 200)
    return {
        "cases_run": len(results),
        "errors": errors,
        "routing_accuracy": route_hit / len(results) if results else 0.0,
        "source_accuracy": src_hit / src_total if src_total else None,
        "source_cases": src_total,
        "correct_refusals": ref_hit / ref_total if ref_total else None,
        "refusal_cases": ref_total,
        "support_outcome_accuracy": sup_hit / sup_total if sup_total else None,
        "support_cases": sup_total,
        "latency_ms_median": round(statistics.median(latencies), 1) if latencies else None,
        "latency_ms_p95": round(percentile(latencies, 95), 1) if latencies else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the DevAssist eval suite")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--delay", type=float, default=10.0, help="seconds between cases")
    parser.add_argument("--limit", type=int, default=0, help="run only the first N cases (0 = all)")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    if args.limit:
        cases = cases[: args.limit]

    from fastapi.testclient import TestClient

    from app.main import app

    run_id = uuid.uuid4().hex[:8]
    results: list[dict] = []
    started_at = datetime.now(UTC).isoformat()

    with TestClient(app) as client:
        for i, case in enumerate(cases):
            thread_id = f"eval-{case['id']}-{run_id}"
            start = time.perf_counter()
            resp = client.post("/chat", json={"message": case["message"], "thread_id": thread_id})
            latency_ms = (time.perf_counter() - start) * 1000
            try:
                body = resp.json()
            except ValueError:
                body = {"detail": resp.text[:300]}
            scored = score_case(case, resp.status_code, body)
            scored["latency_ms"] = round(latency_ms, 1)
            results.append(scored)
            mark = "OK " if scored["route_ok"] else "BAD"
            print(
                f"[{i + 1:2}/{len(cases)}] {mark} {case['id']} "
                f"route={scored['actual_route']} status={scored['status']} "
                f"src={scored['sources']} refused={scored['refused']} "
                f"{latency_ms:7.0f}ms {scored['detail']}",
                flush=True,
            )
            if i < len(cases) - 1 and args.delay:
                time.sleep(args.delay)

    summary = summarise(results)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    out_path.write_text(
        json.dumps(
            {
                "started_at": started_at,
                "cases_path": str(args.cases),
                "summary": summary,
                "cases": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n=== summary ===")
    print(f"cases run:            {summary['cases_run']} (errors: {summary['errors']})")
    print(f"routing accuracy:     {summary['routing_accuracy']:.1%}")
    if summary["source_accuracy"] is not None:
        print(
            f"source accuracy:      {summary['source_accuracy']:.1%} "
            f"({summary['source_cases']} docs cases expecting an answer)"
        )
    if summary["correct_refusals"] is not None:
        print(
            f"correct refusals:     {summary['correct_refusals']:.1%} "
            f"({summary['refusal_cases']} refusal-expected cases)"
        )
    if summary["support_outcome_accuracy"] is not None:
        print(
            f"support outcome acc:  {summary['support_outcome_accuracy']:.1%} "
            f"({summary['support_cases']} support cases)"
        )
    print(f"latency median:       {summary['latency_ms_median']} ms")
    print(f"latency p95:          {summary['latency_ms_p95']} ms")
    print(f"results written to:   {out_path}")


if __name__ == "__main__":
    main()
