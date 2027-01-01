"""Inspect persisted IR evidence before/after a scan without changing probe inputs."""

import hashlib
import json
import os
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import ir_evidence as cache
import phase4d as phase


def verify_expiry(rows, registry, day):
    """Exercise invalidation on a private copy, never on the restored file."""
    if not rows:
        return {}
    with TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy.json"

        def accepted(**changes):
            cache.store(copy, {t: dict(r, **changes) for t, r in rows.items()})
            return len(cache.restore(copy, registry, day))

        yesterday = (day - timedelta(days=1)).isoformat()
        edge = day - timedelta(days=cache.MAX_AGE_DAYS)
        results = {
            "day7": accepted(observedOn=edge.isoformat(), date=day.isoformat()),
            "day8": accepted(
                observedOn=(edge - timedelta(days=1)).isoformat(), date=day.isoformat()
            ),
            "pastRelease": accepted(observedOn=yesterday, date=yesterday),
            "changedCIK": accepted(cik="mismatch"),
            "untrustedSource": accepted(sourceUrl="https://invalid.example/notice"),
        }
        for label, status in (
            ("temporary403", "403"),
            ("deleted404", "404"),
            ("withdrawal", "uncertain"),
        ):
            subset = {t: registry[t] for t in rows}
            scans = {
                t: dict(
                    status="uncertain" if status == "uncertain" else "unavailable",
                    pages={r["sourceUrl"]: status},
                )
                for t, r in rows.items()
            }
            outcome, kept = cache.reconcile(subset, scans, {}, rows, day, phase.combine)
            results[label] = len(kept)
            if label == "temporary403" and (
                kept != rows
                or any(r["status"] != "cached" or r["date"] for r in outcome.values())
            ):
                raise ValueError("Stale data promoted or changed")
        for k, n in results.items():
            if n != (len(rows) if k in ("day7", "temporary403") else 0):
                raise ValueError(f"Unexpected retained rows for {k}: {n}")
        return results


def snapshot(path, registry, day):
    if not path.is_file():
        return dict(exists=False, accepted=0)
    data = path.read_bytes()
    valid = cache.restore(path, registry, day)
    return dict(
        exists=True,
        sha256=hashlib.sha256(data).hexdigest(),
        accepted=len(valid),
        runIds=dict(Counter(str(r.get("runId")) for r in valid.values())),
        checks=verify_expiry(valid, registry, day),
    )


def main():
    path = phase.OUT.parent / "ir-evidence" / "state.json"
    stage = sys.argv[1]
    result = snapshot(path, phase.SOURCES, phase.TODAY)
    result["matchedKey"] = os.environ.get("MATCHED_KEY", "")
    if stage == "after":
        rows = phase.load("evidence")["rows"]
        expected = {
            t: r.get("evidence") or r.get("lastKnown")
            for t, r in rows.items()
            if r.get("evidence") or r.get("lastKnown")
        }
        if (
            not expected
            or rows.keys() != phase.SOURCES.keys()
            or expected != cache.restore(path, phase.SOURCES, phase.TODAY)
        ):
            raise ValueError("Stored evidence does not match scan output")
    phase.save("cache-" + stage, result)
    print(stage, json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
