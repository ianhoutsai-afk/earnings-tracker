"""Paired IR-only audit. Neither mode seeds known dates or writes publication data."""
from collections import Counter
import json
from pathlib import Path
from ir_scan import TODAY, scan_sources


def main():
    sources = json.loads(Path("ir_sources.json").read_text())
    out = Path(".sec_cache/audit")
    out.mkdir(parents=True, exist_ok=True)
    for name, extended in [("static", False), ("extended", True)]:
        rows = scan_sources(sources, {}, TODAY, extended=extended, browser=extended)
        assert set(rows) == set(sources)
        (out / f"{name}.json").write_text(json.dumps(rows, indent=2))
        print(name, TODAY, len(rows), Counter(r["status"] for r in rows.values()))
        print(Counter((m["kind"], m["status"]) for r in rows.values() for m in r["media"]))
        if not extended:
            before = rows
    print("Changes", Counter((before[t]["status"], r["status"]) for t, r in rows.items()
                             if r["status"] != before[t]["status"]))


if __name__ == "__main__":
    main()
