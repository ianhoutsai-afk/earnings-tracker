"""Offline EDGAR replay. Only open cached files, never fill gaps over the network."""

from collections import Counter
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import re
from lxml import etree
from phase4d import SOURCES, inspect_sec, save
from release_dates import resolve


def archive(root, url):
    key = hashlib.sha256(url.encode()).hexdigest()
    return gzip.decompress((root / (key + ".body")).read_bytes())


def replay(root, submissions):
    reports = json.loads(Path("historical_data.json").read_text())
    metadata = {}
    records = {}
    for t, v in SOURCES.items():
        cik = v["cik"]
        if cik not in metadata:
            name = f"CIK{cik}.json"
            file = submissions / name
            if file.exists():
                data = file.read_bytes()
                day = date.fromisoformat(
                    max(json.loads(data)["filings"]["recent"]["filingDate"])
                )

                def get(url):
                    if url == f"https://data.sec.gov/submissions/{name}":
                        return data
                    return archive(root, url)

                metadata[cik] = dict(asOf=day.isoformat(), **inspect_sec(cik, get, day))
            else:
                metadata[cik] = dict(status="missing_index")
        for row in reports.get(t, []):
            url = row.get("releaseSourceUrl") or ""
            if not url.startswith("https://www.sec.gov/Archives/") or url in records:
                continue
            accession = (row.get("releaseAccession") or "").replace("-", "")
            base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/"
            if not re.fullmatch(r"\d{18}", accession) or not url.startswith(base):
                records[url] = dict(cik=cik, status="identity_review")
                continue
            when = row.get("releaseFilingDate") or row["date"]
            try:
                body = archive(root, url)
                state, event = resolve([(url, body)], date.fromisoformat(when))
            except FileNotFoundError:
                state, event = "missing_body", None
            except (OSError, ValueError, etree.LxmlError):
                state, event = "failed", None
            records[url] = dict(cik=cik, asOf=when, status=state, event=event)
    for name, rows in [("index", metadata), ("documents", records)]:
        print(name, len(rows), Counter(r["status"] for r in rows.values()))
        save("offline-" + name, rows)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("submissions", type=Path)
    args = parser.parse_args()
    replay(args.root, args.submissions)
