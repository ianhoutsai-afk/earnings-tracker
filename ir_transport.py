"""Persist rate limits and revalidate yesterday's public pages without reusing failures."""

from datetime import date, timedelta
from email.utils import parsedate_to_datetime
import time
import gzip
import json
from threading import Lock

_gate = Lock()
_next = {}


def pace(host, group):
    with _gate:
        now = time.monotonic()
        due = max(now, _next.get(host, 0), _next.get(group, 0) if group else 0)
        _next[host] = due + 1.25
        if group:
            _next[group] = due + 0.4
    time.sleep(max(0, due - now))


def retry_at(header):
    now = time.time()
    try:
        if header and header.strip().isdigit():
            return max(now + 5, now + int(header))
        if header:
            return max(now + 5, parsedate_to_datetime(header).timestamp())
    except (TypeError, ValueError, OverflowError):
        pass
    return now + 3600


def previous(path):
    try:
        day = date.fromisoformat(path.parent.name) - timedelta(days=1)
        old = path.parent.parent / day.isoformat() / path.name
        record = json.loads(gzip.decompress(old.read_bytes()))
        if (
            record["status"] == "200"
            and record.get("url") == record.get("final")
            and record.get("version") == 2
        ):
            return record
    except (ValueError, OSError, KeyError):
        pass
    return {}


def validators(record):
    return {
        name: record[key]
        for name, key in (("If-None-Match", "etag"), ("If-Modified-Since", "modified"))
        if record.get(key)
    }
