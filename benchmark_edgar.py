"""Offline comparison of two iXBRL extraction paths. Does not publish or fetch."""
import argparse
import hashlib
import json
import socket
import statistics
import time
from datetime import date
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

from lxml import html
from official_sources import _date, _unique_text, REVENUE_TAGS, _contract_revenue_total, parse_inline_quarter

FIELDS = ('epsGaapDiluted', 'revenue')


def extract(document, end, cik):
    from edgar.documents.strategies.xbrl_extraction import XBRLExtractor
    tree = html.fromstring(document)
    nodes = list(tree.iter())
    def dei(name):
        return _unique_text(n for n in nodes if n.get('name', '').lower() == 'dei:' + name.lower())
    raw = dei('DocumentPeriodEndDate')
    if raw != end and _date(raw).isoformat() != end:
        raise ValueError('Wrong document period')
    focus = dei('DocumentFiscalPeriodFocus')
    quarter = {'FY': 4, 'Q1': 1, 'Q2': 2, 'Q3': 3}[focus]
    year = int(dei('DocumentFiscalYearFocus'))
    parser = XBRLExtractor()
    candidates = {k: set() for k in FIELDS}
    noncontract = False
    contract = set()
    for node in nodes:
        concept = node.get('name', '')
        eps = concept == 'us-gaap:EarningsPerShareDiluted'
        component = concept == 'us-gaap:RevenueNotFromContractWithCustomer'
        if not (eps or component or concept in REVENUE_TAGS):
            continue
        fact = parser.extract_fact(node)
        if not fact or fact.is_nil or (fact.metadata or {}).get('format_issue'):
            continue
        c = fact.context or {}
        if (c.get('end_date') != end or not c.get('start_date') or c.get('dimensions')
                or c.get('nil_dimensions') or c.get('entity', '').lstrip('0') != cik.lstrip('0')
                or fact.unit != ('USD/shares' if eps else 'USD')):
            continue
        days = (date.fromisoformat(end) - date.fromisoformat(c['start_date'])).days + 1
        if not 70 <= days <= 110:
            continue
        if component:
            noncontract = True
        elif 'RevenueFromContract' in concept:
            if _contract_revenue_total(node):
                contract.add(float(fact.value))
        else:
            candidates[FIELDS[0 if eps else 1]].add(float(fact.value))
    if not noncontract:
        candidates['revenue'].update(contract)
    values = {k: next(iter(v)) if len(v) == 1 else None for k, v in candidates.items()}
    return dict(values, fiscalYear=year, fiscalQuarter=quarter)


def measure(record, raw, parser):
    start = time.perf_counter()
    try:
        result = parser(raw, record['periodEnd'], record['secUrl'].split('/data/')[1].split('/')[0])
        if any(result[k] != record[k] for k in ('fiscalQuarter', 'fiscalYear')):
            raise ValueError('period mismatch')
        values = {k: result[k] for k in FIELDS}
    except Exception as exc:
        values = {'error': type(exc).__name__}
    return values, time.perf_counter() - start


def run(roots, repeats):
    from edgar.documents.strategies.xbrl_extraction import XBRLExtractor  # Warm import before timing.
    records = json.loads(Path('official_history.json').read_text())
    rows = []
    for record in records:
        url = record.get('secUrl') or ''
        if not url.startswith('https://www.sec.gov/Archives/edgar/data/'):
            continue
        paths = [root / url.split('/data/')[1] for root in roots]
        path = next((p for p in paths if p.is_file()), None)
        if not path:
            continue
        raw = path.read_bytes()
        row = {k: record[k] for k in ('ticker', 'periodEnd', 'form', 'secUrl')}
        row['sha256'] = hashlib.sha256(raw).hexdigest()
        row['reference'] = {k: record.get(k) for k in FIELDS}
        timings = {'current': [], 'edgar': []}
        for i in range(repeats):
            order = [('current', parse_inline_quarter), ('edgar', extract)]
            for key, parser in order[::1 if i % 2 == 0 else -1]:
                values, duration = measure(record, raw, parser)
                if key in row and row[key] != values:
                    raise ValueError('Non-reproducible extraction')
                row[key] = values
                timings[key].append(duration)
        row['medianMs'] = {k: round(statistics.median(v) * 1000, 2) for k, v in timings.items()}
        rows.append(row)
    if not rows:
        raise ValueError('No matching SEC files')
    summary = {}
    for key in ('current', 'edgar'):
        comparable = [(r[key][f], r['reference'][f]) for r in rows for f in FIELDS
                      if r[key].get(f) is not None and r['reference'][f] is not None]
        summary[key] = dict(returned=sum(r[key].get(f) is not None for r in rows for f in FIELDS),
                            compared=len(comparable), matches=sum(a == b for a, b in comparable),
                            errors=sum('error' in r[key] for r in rows),
                            totalMedianMs=round(sum(r['medianMs'][key] for r in rows), 2))
    return dict(edgartools=version('edgartools'), repeats=repeats, documents=len(rows),
                summary=summary, rows=rows)


if __name__ == '__main__':
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument('roots', nargs='+', type=Path)
    arg.add_argument('--repeats', type=int, default=3)
    args = arg.parse_args()
    with patch.object(socket.socket, 'connect', side_effect=RuntimeError('offline')) as connections:
        report = run(args.roots, args.repeats)
        if connections.called:
            raise RuntimeError('Unexpected network access')
        report['networkConnections'] = connections.call_count
    print(json.dumps(report, indent=2, allow_nan=False))
