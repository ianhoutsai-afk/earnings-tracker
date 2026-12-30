"""Compare two same-day IR artifacts without updating the publication or seeding dates."""

import csv
import json
from collections import Counter
from pathlib import Path
from ir_report import result


def load(folder, name):
    return json.loads((folder / (name + ".json")).read_text())


def compare(github, mac, dest):
    registry = load(Path("."), "ir_sources")
    reviews = load(Path("."), "ir_reviewed")
    runs = [load(p, "extended") for p in (github, mac)]
    checks = [load(p, "recheck") for p in (github, mac)]
    day = checks[0]["day"]
    if day != checks[1]["day"] or any(r.keys() != registry.keys() for r in runs):
        raise ValueError("Audit dates or ticker sets differ")
    sample = {
        t: v["date"]
        for t, v in reviews.items()
        if v["date"] >= day and registry[t]["cik"] == v["cik"]
    }
    for folder, rows in zip((github, mac), runs):
        before = load(folder, "static")
        print(folder, day)
        for group in (before, rows):
            print(
                Counter(r["status"] for r in group.values()),
                "matches",
                sum(result(group[t]).get("date") == d for t, d in sample.items()),
                "/",
                len(sample),
            )
        print(
            "loss of access",
            Counter(r["reason"] for r in rows.values() if r["status"] == "unavailable"),
        )
        print(
            "media",
            Counter(
                (m["kind"], m["status"]) for r in rows.values() for m in r["media"]
            ),
        )
        print(
            "increment", [t for t in rows if result(rows[t]) and not result(before[t])]
        )
        print(
            "sources",
            {
                kind: sum(
                    any(m["kind"] == kind and m["status"] == "200" for m in r["media"])
                    for r in rows.values()
                )
                for kind in ["feed", "pdf", "dynamic"]
            },
        )
    dest.mkdir(parents=True, exist_ok=True)
    total = Counter()
    with (dest / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["代號", "CIK", "日期比較", "歷史樣本日期"]
            + [
                name + col
                for name in ["Actions", "Mac"]
                for col in [
                    "狀態",
                    "診斷",
                    "自動日期",
                    "來源",
                    "失敗類別",
                    "自動找到已知網址",
                    "另查已知網址",
                    "另查日期",
                ]
            ]
        )
        for t in sorted(registry):
            dates = [result(r[t]).get("date") for r in runs]
            if (
                any(
                    r[t]["status"] in {"conflict", "uncertain", "review_required"}
                    for r in runs
                )
                or len(set(filter(None, dates))) > 1
            ):
                state = "review"
            elif all(dates):
                state = "agree"
            elif dates[0]:
                state = "github_only"
            elif dates[1]:
                state = "mac_only"
            else:
                state = "none"
            total[state] += 1
            if state != "review" and t in sample and sample[t] in dates:
                total["sample"] += 1
            if any(
                r[t]["readable"] and r[t]["status"] != "identity_review" for r in runs
            ):
                total["readable"] += 1
            line = [t, registry[t]["cik"], state, sample.get(t)]
            for run, check in zip(runs, checks):
                r = run[t]
                direct = check["checks"].get(t, {})
                line.extend(
                    [
                        r["status"],
                        r["reason"],
                        result(r).get("date"),
                        result(r).get("sourceUrl"),
                        " ".join(sorted(set(r["failures"].values()))),
                        direct.get("discovered"),
                        direct.get("direct"),
                        (direct.get("event") or {}).get("date"),
                    ]
                )
            writer.writerow(line)
    print(total)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    for name in ("github", "mac", "dest"):
        p.add_argument(name, type=Path)
    compare(**vars(p.parse_args()))
