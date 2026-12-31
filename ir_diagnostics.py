"""Explain scan outcomes without treating a failed fetch as an absent announcement."""

import re
from collections import Counter
from ir_discovery import STORY


def explain(row, records, documents, planned):
    steps = Counter()
    for page in documents:
        txt = page["text"]
        if STORY.search(txt):
            steps["earnings_context"] += 1
            if re.search(r"conference call|webcast|earnings call", txt, re.I):
                steps["mentions_call"] += 1
    steps["story_links"] = len(planned)
    steps["story_failures"] = sum(u in row["failures"] for u in planned)
    failures = set(row["failures"].values())
    if row["status"] != "no_match" and row["status"] != "unavailable":
        reason = {"conflict": "date_conflict"}.get(row["status"], row["status"])
    elif not documents and row.get("fallbackPages"):
        reason = "announcement_unreadable" if planned else "announcement_not_found"
    elif not documents:
        if failures & {"429", "deferred_429", "render_http_429"}:
            reason = "rate_limited"
        elif failures & {"403", "401", "render_http_403", "render_blocked"}:
            reason = "access_denied"
        elif "redirect" in failures:
            reason = "redirect"
        elif any(c.startswith("render_") for c in failures):
            reason = "render_failed"
        elif failures & {
            "unreadable",
            "truncated",
            "feed_unreadable",
            "pdf_unreadable",
        }:
            reason = "announcement_unreadable"
        elif any(c.isdigit() for c in failures):
            reason = "http_error"
        else:
            reason = "connection_failed"
    elif steps["story_failures"] and steps["story_failures"] == len(planned):
        reason = "announcement_unreadable"
    elif steps["mentions_call"] and not any(
        re.search(
            r"will (?:release|announce|report)|earnings release|results will be",
            p["text"],
            re.I,
        )
        for p in documents
    ):
        reason = "call_without_release_evidence"
    elif steps["earnings_context"]:
        reason = "date_not_explicit"
    else:
        reason = "announcement_not_found"
    row.update(
        reason=reason,
        denials={u: p["denial"] for u, p in records.items() if p.get("denial")},
        steps=dict(steps),
        pages={k: r["status"] for k, r in records.items()},
    )
