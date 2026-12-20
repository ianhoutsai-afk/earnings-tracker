"""Compare published release dates once per scan, after all source updates."""
import json
from datetime import date, datetime
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo


def track(previous, current, today):
    prior = {row['ticker']: row for row in previous}
    for row in current:
        old = prior.get(row['ticker'], {})
        row.pop('dateChange', None)
        if (not old or old.get('tickerIdentityStatus') or row.get('tickerIdentityStatus')
                or old.get('latestPublishedQuarter') != row.get('latestPublishedQuarter')):
            continue
        try:
            start = date.fromisoformat(old.get('reportDate') or '')
            end = date.fromisoformat(row.get('reportDate') or '')
            published = date.fromisoformat(row.get('latestPublishedDate') or '0001-01-01')
        except ValueError:
            continue
        # No target quarter ID is available. Exclude expired dates and large
        # jumps that could be the next reporting cycle.
        if min(start, end) <= published:
            continue
        if end < today:
            continue
        if start == end:
            last = old.get('dateChange')
            if last and last['to'] == end.isoformat() and 0 <= (today - date.fromisoformat(last['seen'])).days < 14:
                row['dateChange'] = last
        elif start >= today and abs((end - start).days) <= 45:
            row['dateChange'] = {
                'from': start.isoformat(), 'to': end.isoformat(), 'seen': today.isoformat(),
                'wasOfficial': bool(old.get('reportDateSource') == 'official' and old.get('reportDateSourceUrl')),
            }
    return current


if __name__ == '__main__':
    with ZipFile('.sec_cache/before.zip') as archive:
        previous = json.loads(archive.read('data.json'))
    path = Path('data.json')
    checked = json.loads(Path('official_scan_state.json').read_text())['checkedAt']
    today = datetime.fromisoformat(checked.replace('Z', '+00:00')).astimezone(ZoneInfo('America/New_York')).date()
    rows = track(previous, json.loads(path.read_text()), today)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
