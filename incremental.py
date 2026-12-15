"""Private scan checkpoints and conservative admission of SEC changes."""
import hashlib
import json
import time
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def relevant(filings):
    return {r['accessionNumber']: r for r in filings
            if r['form'] in ('10-Q', '10-K', '10-Q/A', '10-K/A')
            or (r['form'] in ('8-K', '8-K/A') and '2.02' in r['items'])}


def retry(request, sleep=time.sleep):
    for attempt in range(3):
        try:
            return request()
        except OSError as exc:
            if attempt == 2 or str(exc).endswith(('HTTP 404', 'HTTP 400')):
                raise
            sleep(2 ** (attempt + 1))


def checkpoint(root, cik):
    return Path(root) / '.sec_cache' / 'official' / 'progress' / (cik + '.json')


def read_progress(path):
    try:
        state = json.loads(path.read_text())
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_progress(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(state))
    temp.replace(path)


def admit(previous, candidate, filings):
    """Keep existing evidence on replays. Never settle a numeric dispute by scan time."""
    if not previous:
        return 'new'
    accession = candidate.get('accessionNumber')
    prior = previous.get('accessionNumber')
    changed = any(previous.get(k) is not None and candidate.get(k) is not None
                  and previous[k] != candidate[k] for k in ('epsGaapDiluted', 'revenue'))
    if prior and (not accession or candidate.get('filingDate', '') < previous.get('filingDate', '')):
        return 'conflict' if changed else 'skip'
    if changed:
        filing = filings.get(accession, {})
        if (not prior or accession == prior or filing.get('form') not in ('10-Q/A', '10-K/A')
                or filing.get('reportDate') != previous['periodEnd']
                or candidate.get('filingDate', '') <= previous.get('filingDate', '')):
            return 'conflict'
        if ('/' + accession.replace('-', '') + '/') not in candidate.get('secUrl', ''):
            return 'conflict'
        for field, source in [('epsGaapDiluted', 'epsSourceUrl'), ('revenue', 'revenueSourceUrl')]:
            if (candidate.get(field) is not None and previous.get(field) != candidate[field]
                    and candidate.get(source, candidate['metricSourceUrl']) != candidate.get('secUrl')):
                return 'conflict'
        return 'revision'
    if (accession == prior and not any(previous.get(k) is None and candidate.get(k) is not None
                                       for k in ('epsGaapDiluted', 'revenue'))):
        return 'skip'
    return 'update'
