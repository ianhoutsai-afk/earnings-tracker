"""Summarise the two IR audit artifacts. Apply the historical sample only after scanning."""
import csv
import json
from collections import Counter
from datetime import date
from pathlib import Path


def result(record):
    if record["status"] == "confirmed":
        return record["candidates"][0]
    return {}


def classify(record):
    if record["status"] != "unavailable":
        return record["status"]
    codes = set(record["failures"].values())
    if codes & {"unreadable", "pdf_unreadable", "feed_unreadable", "truncated", "ParserError"}:
        return "unreadable"
    if codes & {"403", "401", "429", "451", "deferred_429"}:
        return "access_denied"
    if "redirect" in codes:
        return "redirect"
    if any(code.isdecimal() for code in codes):
        return "http_error"
    return "connection_error"


def report(folder, day, destination):
    registry = json.loads(Path("ir_sources.json").read_text())
    sample = {t: r["date"] for t, r in json.loads(Path("ir_reviewed.json").read_text()).items()
              if date.fromisoformat(r["date"]) >= day and r["cik"] == registry[t]["cik"]}
    before, after = [json.loads((folder / f"{name}.json").read_text()) for name in ("static", "extended")]
    assert set(before) == set(after) == set(registry)
    destination.mkdir(parents=True, exist_ok=True)
    for rows in [before, after]:
        print(Counter(map(classify, rows.values())))
        print("Sample matches", sum(result(rows[t]).get("date") == d for t, d in sample.items()), "/", len(sample))
    print("Sample misses", [t for t, d in sample.items() if result(after[t]).get("date") != d])
    print("Changes", [(t, before[t]["status"], r["status"]) for t, r in after.items()
                      if before[t]["status"] != r["status"]])
    print("Media", Counter((m["kind"], m["status"]) for r in after.values() for m in r["media"]))
    with (destination / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["代號", "CIK", "靜態狀態", "靜態日期", "4C 狀態", "4C 日期", "4C 來源",
                         "4C 可讀紀錄", "RSS/Atom 可讀", "PDF 可讀", "動態可讀", "失敗類別", "覆核樣本日期"])
        for t in sorted(after):
            row = after[t]
            media = Counter(m["kind"] for m in row["media"] if m["status"] == "200")
            event = result(row)
            writer.writerow([t, registry[t]["cik"], classify(before[t]), result(before[t]).get("date"),
                             classify(row), event.get("date"), event.get("sourceUrl"), row["readable"],
                             media["feed"], media["pdf"], media["dynamic"],
                             " ".join(sorted(set(row["failures"].values()))), sample.get(t)])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("day", type=date.fromisoformat)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    report(args.folder, args.day, args.destination)
