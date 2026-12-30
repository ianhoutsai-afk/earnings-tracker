"""Check both SEC transports independently. Never log headers, addresses or bodies."""

import json
import os
import time
from urllib.parse import urlsplit

import requests
from official_sources import normalize_proxy_base, parse_inline_quarter
from official_sync import decode_sec_body

ENDPOINTS = {
    "submissions": "https://data.sec.gov/submissions/CIK0000320193.json",
    "filing": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000013/aapl-20260328.htm",
}


def check(kind, proxy):
    email = os.getenv("SEC_CONTACT_EMAIL", "").strip()
    if "@" not in email or email.lower().endswith("@example.com"):
        return "missing_contact"
    url = ENDPOINTS[kind]
    headers = {"User-Agent": f"EarningsTracker audit {email}"}
    try:
        if proxy:
            base = normalize_proxy_base(os.getenv("SEC_PROXY_URL"))
            token = os.getenv("PROXY_TOKEN")
            if not base or not token:
                return "missing_proxy_config"
            headers["X-Proxy-Token"] = token
            url = base + urlsplit(url).path.replace("/Archives/", "/archives/")
        response = requests.get(url, headers=headers, timeout=20, allow_redirects=False)
        if response.status_code != 200:
            return f"http_{response.status_code}"
        body = decode_sec_body(response.content)
        if kind == "submissions":
            if int(json.loads(body)["cik"]) != 320193:
                return "issuer_mismatch"
        else:
            parse_inline_quarter(body, "2026-03-28", cik="0000320193")
        return "validated"
    except Exception as exc:
        return type(exc).__name__


if __name__ == "__main__":
    from phase4d import save

    results = {}
    for route in ("direct", "proxy"):
        results[route] = {}
        for kind in ENDPOINTS:
            time.sleep(0.5)
            results[route][kind] = check(kind, route == "proxy")
    print(json.dumps(results))
    save("probe", results)
    if not all(v == "validated" for v in results["proxy"].values()):
        # Keep the full scan independent of a failed proxy.
        with open(os.environ["GITHUB_ENV"], "a") as env:
            env.write("SEC_USE_DIRECT=1\n")
        if not all(v == "validated" for v in results["direct"].values()):
            raise SystemExit("Neither transport validated both endpoints")
