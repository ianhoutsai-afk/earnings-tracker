"""Read-only comparison with the published Pages data after a deployment."""
import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def check(root, url):
    def compare(name):
        expected = json.loads((root / name).read_bytes())
        with urlopen(Request(url.rstrip('/') + '/' + name,
                             headers={'Cache-Control': 'no-cache'}), timeout=15) as response:
            actual = json.load(response)
        if actual != expected:
            raise ValueError(f'Published file differs from snapshot: {name}')
        return expected

    for name in ('official_scan_state.json', 'data.json', 'historical_data.json', 'history_status.json'):
        compare(name)
    summary = compare('site-summary.json')
    sample = {'AAPL', 'NVDA', 'AES', 'FE', 'TRGP', 'PSKY', 'BRK-B', 'TXT'}
    for company in summary['companies']:
        if company['ticker'] in sample:
            compare('company-history/' + company['ticker'] + '.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--attempts', type=int, default=1)
    args = parser.parse_args()
    for attempt in range(max(args.attempts, 1)):
        try:
            check(args.root, args.url)
            print('Published data matches the snapshot and sampled company histories.')
            break
        except (OSError, ValueError) as exc:
            if attempt + 1 >= args.attempts:
                raise
            print(f'Waiting for Pages ({exc})', flush=True)
            time.sleep(30)
