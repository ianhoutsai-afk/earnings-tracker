"""Reject an inconsistent publication bundle before publishing it to Pages."""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from disclosure_review import refresh_status, coverage_summary
from quarterly_policy import retain_history, retain_manifest
from verified_history import _validate_record


def validate(root='.', today=None):
    root=Path(root)
    today=today or datetime.now(ZoneInfo('America/New_York')).date()
    companies=json.loads((root/'data.json').read_text())
    history=json.loads((root/'historical_data.json').read_text())
    status=json.loads((root/'history_status.json').read_text())
    records=json.loads((root/'official_history.json').read_text())
    tickers={c['ticker'] for c in companies}
    if len(tickers)!=len(companies) or set(history)!=tickers or set(status)!=tickers:
        raise ValueError('Active company/history/status sets differ')
    if history!=retain_history(history,today):
        raise ValueError('History must contain at most five distinct quarters, newest first')
    if records!=retain_manifest(records):
        raise ValueError('Official input must contain at most five distinct periods per company')
    for record in records:
        _validate_record(record,tickers,today)
    for company in companies:
        ticker=company['ticker']
        if company.get('eps')!='-' or company.get('revenue')!='-':
            raise ValueError('Unscoped next-quarter estimate found')
        raw=company.get('reportDate')
        if raw and raw<today.isoformat():
            raise ValueError('Expired next-event date')
        for row in history[ticker]:
            if row.get('verificationStatus')=='official_verified':
                if (not row.get('releaseSourceUrl') or row.get('periodScope')!='quarter'
                        or not row.get('periodEnd') or not row.get('fiscalYear') or row.get('fiscalQuarter') not in (1,2,3,4)):
                    raise ValueError('Verified release lacks period or source')
        if 'coverageStatus' in status[ticker]:
            expected = dict(status[ticker])
            refresh_status(ticker, history[ticker], expected)
            for key in ('coverageStatus', 'reviewStatus', 'parseStatus', 'officialQuarterCount',
                        'metricsVerifiedQuarterCount', 'reviewedGaps', 'metricReferences'):
                if expected.get(key) != status[ticker].get(key):
                    raise ValueError(f'{ticker} inconsistent {key}')
            labels = [(row.get('fiscalYear'), row.get('fiscalQuarter')) for row in history[ticker]
                      if row.get('verificationStatus') == 'official_verified']
            if len(set(labels)) != len(labels):
                raise ValueError(f'{ticker} has duplicate fiscal quarters')
        if status[ticker].get('recordCount')!=len(history[ticker]):
            raise ValueError('Per-company record count differs from active history')
    state_path = root / 'official_scan_state.json'
    if state_path.exists():
        summary = json.loads(state_path.read_text())
        if 'reviewedGapCompanies' in summary:
            for key, value in coverage_summary(status).items():
                if summary.get(key) != value:
                    raise ValueError(f'Publication summary mismatch for {key}')
    return {'companies':len(companies),'records':sum(map(len,history.values())),
            'officialQuarters':sum(r.get('verificationStatus')=='official_verified' for rows in history.values() for r in rows),
            'shortHistoryCompanies':sum(len(rows)<5 for rows in history.values())}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',default='.')
    parser.add_argument('--snapshot-date', action='store_true',
                        help='Validate stored dates as of the snapshot scan')
    args=parser.parse_args()
    snapshot_date = None
    if args.snapshot_date:
        state = json.loads((Path(args.root) / 'official_scan_state.json').read_text())
        snapshot_date = datetime.fromisoformat(state['checkedAt'].replace('Z', '+00:00')).astimezone(
            ZoneInfo('America/New_York')).date()
    print(json.dumps(validate(args.root, today=snapshot_date)))
