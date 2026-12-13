"""Match reviewed disclosure limits to the exact filing and quarter."""

# A new filing, a changed set of missing fields or a missing evidence note
# requires fresh review. Never infer a disclosure limit from a ticker alone.
REVIEWS = {
    ('AES', '2025-12-31'): ('0000874761-26-000063', 'precision'),
    ('FE', '2025-12-31'): ('0001031296-26-000046', 'precision'),
    ('TRGP', '2025-12-31'): ('0001193125-26-059296', 'participating'),
    ('TXT', '2026-01-03'): ('0000217346-26-000006', 'continuing'),
    ('PSKY', '2025-09-30'): ('0002041610-25-000044', 'splitPeriod'),
    ('BRK-B', '2025-09-30'): ('0001193125-25-261548', 'basic'),
    ('BRK-B', '2025-12-31'): ('0001193125-26-083899', 'basic'),
    ('BRK-B', '2026-03-31'): ('0001193125-26-202243', 'basic'),
    ('BRK-B', '2026-06-30'): ('0001193125-26-341032', 'basic'),
    ('BRK-B', '2026-09-30'): ('0001193125-26-452412', 'basic'),
}


# Display-only USD figures, keyed to REVIEWS above. Scenarios illustrate
# rounding sensitivity in metricNote and are never reported EPS or forecasts.
REFERENCES = {
    ('BRK-B', '2025-09-30'): dict(basis='basicB', eps=14.28),
    ('BRK-B', '2025-12-31'): dict(basis='basicB', eps=8.90),
    ('BRK-B', '2026-03-31'): dict(basis='basicB', eps=4.68),
    ('BRK-B', '2026-06-30'): dict(basis='basicB', eps=11.91),
    ('BRK-B', '2026-09-30'): dict(basis='basicB', eps=10.33),
    ('TXT', '2026-01-03'): dict(basis='continuingDiluted', eps=1.33),
    ('AES', '2025-12-31'): dict(basis='scenario', outcomes=[0.45, 0.46]),
    ('FE', '2025-12-31'): dict(basis='scenario', outcomes=[-0.09, -0.08]),
    ('TRGP', '2025-12-31'): dict(basis='scenario', outcomes=[2.51, 2.52]),
    ('PSKY', '2025-09-30'): dict(
        basis='splitPeriod', proFormaRevenue=6714000000,
        predecessor=dict(eps=-0.36, revenue=2581000000),
        successor=dict(eps=-0.01, revenue=4121000000)),
}


def review_disclosures(ticker, rows, status):
    status.pop('reviewedGaps', None)
    status.pop('metricReferences', None)
    references = {}
    status['reviewStatus'] = 'no_documented_gap'
    gaps = {}
    for row in rows:
        end = row.get('periodEnd')
        review = REVIEWS.get((ticker, end))
        if not review:
            continue
        accession, reason = review
        if (row.get('accessionNumber') == accession and row.get('metricNote')
                and row.get('verificationStatus') == 'official_verified'
                and row.get('periodScope') == 'quarter' and row.get('currency') == 'USD'
                and row.get('eps_reported') == '-'
                and (row.get('revenue_reported') == '-') == (reason == 'splitPeriod')
                and row.get('revenue_reported')):
            gaps[end] = reason
            reference = REFERENCES.get((ticker, end))
            # TXT and Berkshire Q4 disclose these figures in the release.
            release = reason == 'continuing' or (reason == 'basic' and end == '2025-12-31')
            source = row.get('releaseSourceUrl' if release else 'secUrl')
            source_accession = {
                '0000217346-26-000006': '0000217346-26-000002',
                '0001193125-26-083899': '0001193125-26-085801',
            }.get(accession, accession)
            if (reference and source and source.startswith('https://www.sec.gov/Archives/edgar/data/')
                    and '/' + source_accession.replace('-', '') + '/' in source):
                references[end] = dict(reference, accessionNumber=accession, sourceUrl=source,
                                       ticker=ticker, periodEnd=end)
    if references:
        status['metricReferences'] = references
    if not gaps:
        return
    status['reviewedGaps'] = gaps
    status['reviewStatus'] = 'documented_gap'


def refresh_status(ticker, rows, status):
    """Recompute coverage and review from retained rows, never from parser counts."""
    latest = rows[0] if rows else {}
    official = [r for r in rows if r.get('verificationStatus') == 'official_verified'
                and r.get('periodScope') == 'quarter' and r.get('periodEnd')]
    complete = sum(r.get('currency') == 'USD' and r.get('epsBasis') == 'GAAP diluted'
                   and r.get('eps_reported') not in (None, '', '-')
                   and r.get('revenue_reported') not in (None, '', '-') for r in official)
    latest_official = bool(official and latest is official[0])
    status.update(recordCount=len(rows), officialQuarterCount=len(official),
                  metricsVerifiedQuarterCount=complete, latestStoredDate=latest.get('date'),
                  latestStoredOfficial=latest_official,
                  officialSourceUrl=latest.get('releaseSourceUrl') if latest_official else None,
                  coverageStatus='complete' if complete == 5 else 'incomplete')
    review_disclosures(ticker, rows, status)
    # The old combined value occurs in pre-migration snapshots.
    if status.get('status') == 'official_disclosure_limited':
        pending = bool(status.get('parsePending') or status.get('metricPending'))
        status.update(status='official_parse_pending' if pending else 'official_source_checked',
                      reason='sec_release_or_metric_check_pending' if pending else 'sec_earnings_exhibits_checked')
    state = status.get('status')
    if state in ('official_source_failed', 'official_mapping_missing', 'official_check_deferred'):
        status['parseStatus'] = 'not_completed'
    elif state in ('official_parse_pending', 'official_source_checked'):
        status['parseStatus'] = 'partial' if (state == 'official_parse_pending'
            or status.get('parsePending') or status.get('metricPending')) else 'complete'
    else:
        status.setdefault('parseStatus', 'not_scanned')


def coverage_summary(status):
    rows = list(status.values())
    full = sum(s['coverageStatus'] == 'complete' for s in rows)
    return dict(officialQuarters=sum(s['officialQuarterCount'] for s in rows),
                storedQuarters=sum(s['recordCount'] for s in rows),
                completeMetricQuarters=sum(s['metricsVerifiedQuarterCount'] for s in rows),
                fiveOfficialQuarterCompanies=sum(s['officialQuarterCount'] == 5 for s in rows),
                fiveCompleteMetricCompanies=full, pendingCompanies=len(rows) - full,
                reviewedGapCompanies=sum(s['reviewStatus'] == 'documented_gap' for s in rows),
                partialParseCompanies=sum(s['parseStatus'] == 'partial' for s in rows),
                sourceFailedCompanies=sum(s.get('status') in ('official_source_failed', 'official_mapping_missing') for s in rows))


def same_reviewed_gap(ticker, previous, current, eps_key, revenue_key, missing):
    """Keep the original evidence only while the filing and figures match."""
    review = REVIEWS.get((ticker, previous.get('periodEnd')))
    return (review and previous.get('metricNote')
            and previous.get('accessionNumber') == current.get('accessionNumber') == review[0]
            and previous.get(eps_key) == current.get(eps_key) == missing
            and previous.get(revenue_key) == current.get(revenue_key))
