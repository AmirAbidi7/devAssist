from evals.run import load_cases, percentile, score_case, summarise

CASES = [
    {
        "id": "d01",
        "message": "rotate?",
        "expect_route": "docs",
        "expect_source": "api-keys.md",
        "expect_refusal": False,
    },
    {"id": "d11", "message": "max keys?", "expect_route": "docs", "expect_refusal": True},
    {
        "id": "s01",
        "message": "webhooks broken",
        "expect_route": "support",
        "expect_duplicate_of": "seed-3",
    },
    {"id": "s07", "message": "app crashes", "expect_route": "support", "expect_draft": True},
    {"id": "c01", "message": "help", "expect_route": "clarify"},
]


def test_cases_file_has_30_in_right_mix():
    from pathlib import Path

    cases = load_cases(Path("evals/cases.jsonl"))
    assert len(cases) == 30
    assert sum(1 for c in cases if c["expect_route"] == "docs") == 12
    assert sum(1 for c in cases if c["expect_route"] == "support") == 12
    assert sum(1 for c in cases if c["expect_route"] == "clarify") == 6


def test_score_docs_with_source():
    r = score_case(
        CASES[0],
        200,
        {"route": "docs", "status": "answered", "sources": ["api-keys.md"], "refused": False},
    )
    assert r["route_ok"] and r["source_ok"] is True
    assert r["refusal_ok"] is None  # answerable cases are not refusal cases


def test_score_docs_refusal_expected_but_answered():
    r = score_case(
        CASES[1],
        200,
        {"route": "docs", "status": "answered", "sources": ["api-keys.md"], "refused": False},
    )
    assert r["refusal_ok"] is False


def test_score_duplicate_and_draft():
    dup = score_case(
        CASES[2],
        200,
        {"route": "support", "status": "duplicate", "ticket": {"thread_id": "seed-3"}},
    )
    assert dup["support_ok"] is True
    draft = score_case(
        CASES[3], 200, {"route": "support", "status": "pending_approval", "draft": {"title": "x"}}
    )
    assert draft["support_ok"] is True


def test_score_error_status():
    r = score_case(CASES[0], 503, {"detail": "model unavailable"})
    assert r["route_ok"] is False and r["actual_route"] is None


def test_summarise_and_percentile():
    results = []
    for i, case in enumerate(CASES):
        body = {
            "route": case["expect_route"],
            "status": "answered",
            "sources": ["api-keys.md"],
            "refused": False,
        }
        r = score_case(case, 200, body)
        r["latency_ms"] = float((i + 1) * 100)
        results.append(r)
    s = summarise(results)
    assert s["routing_accuracy"] == 1.0
    assert s["latency_ms_median"] == 300.0
    assert percentile([100, 200, 300, 400, 500], 95) == 500
