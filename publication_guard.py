"""Compare a candidate publication with the validated pre-scan snapshot."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.data_snapshot import restore
from verified_history import apply_official_records
from datetime import date


def read(root, name):
    return json.loads((root / name).read_text())


def public_status(value):
    if isinstance(value, dict):
        return {k: public_status(v) for k, v in value.items()
                if k not in ('checkedAt', 'officialCheckedAt', 'queuedAt')}
    if isinstance(value, list):
        return [public_status(v) for v in value]
    return value


def guard(before, root, limit=50):
    old = read(before, 'historical_data.json')
    new = read(root, 'historical_data.json')
    if old.keys() != new.keys():
        raise ValueError('Active ticker changes require a separate migration')
    changed = {t for t in old if old[t] != new[t]}
    if len(changed) > limit:
        raise ValueError(f'Large history change blocked ({len(changed)} tickers)')
    approved = {(e['ticker'], e['after']['periodEnd']): e for e in
                read(root, '.sec_cache/audit/changes.json') if e['action'] != 'conflict'}
    def records(path):
        return {(r['ticker'], r['periodEnd']): r for r in read(path, 'official_history.json')}
    prior, current = records(before), records(root)
    for key in prior.keys() | current.keys():
        if prior.get(key) == current.get(key):
            continue
        ticker, end = key
        if ticker not in changed:
            raise ValueError(f'Unexplained evidence change for {key}')
        if key not in current:
            if len(new[ticker]) < 5 or end >= min(r['periodEnd'] for r in new[ticker]):
                raise ValueError(f'Unexpected removal of {key}')
            continue
        event = approved.get(key)
        if not event or event['after'] != current[key] or event['before'] != prior.get(key, {}):
            raise ValueError(f'Missing source audit for {key}')
        if ticker != 'NVDA' and not any(current[key].get(k) for k in ('accessionNumber','releaseAccession')):
            raise ValueError(f'Missing filing identifier for {key}')
        for field in ('epsGaapDiluted', 'revenue'):
            value = prior.get(key, {}).get(field)
            if value is not None and current[key].get(field) != value:
                if current[key].get(field) is None or event['action'] != 'revision':
                    raise ValueError(f'Unapproved {field} change for {key}')
    for ticker in changed:
        incoming = [r for key, r in current.items() if key[0] == ticker and r != prior.get(key)]
        if not incoming:
            raise ValueError(f'No new evidence for {ticker}')
        expected, _ = apply_official_records([{'ticker': ticker}], {ticker: old[ticker]}, incoming, date.max)
        if expected[ticker] != new[ticker] or len(new[ticker]) < len(old[ticker]):
            raise ValueError(f'Unexplained history change for {ticker}')
    print('Changed histories:', sorted(changed))
    return bool(changed or read(before, 'data.json') != read(root, 'data.json') or
                public_status(read(before, 'history_status.json')) != public_status(read(root, 'history_status.json')))


if __name__ == '__main__':
    with TemporaryDirectory() as temp:
        restore(Path('.sec_cache/before.zip'), Path(temp))
        changed = guard(Path(temp), Path('.'))
        Path('.sec_cache/publish').write_text('yes' if changed else 'no')
