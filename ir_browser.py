"""Read public IR lists with bounded waits, without crossing the issuer trust boundary."""

import asyncio
import json, hashlib, gzip
from collections import Counter
from urllib.parse import urljoin, urlsplit
from ir_discovery import allowed
from ir_media import BLOCKED

READY = """() => {
 const body = document.body?.innerText || '';
 return body.length >= 150 && !/loading\\.{3}/i.test(body) &&
 (document.querySelector('.module_news-list .module_item, .module_event-list .module_item, .news-item, .wd_item') ||
 /(?:to (?:release|announce|report)|release dates?|earnings call|financial results)/i.test(body) ||
 Array.from(document.links).some(a => /news-details|release-details|\\/20\\d\\d-\\d\\d-/.test(a.href)));
}"""


async def render_all(targets, cache=None):
    from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout

    results = {}
    limit = asyncio.Semaphore(4)
    async with async_playwright() as api:
        browser = await api.chromium.launch(channel="chrome", chromium_sandbox=True)

        async def one(t, url, hosts):
            row = dict(
                url=url,
                final=url,
                kind="dynamic",
                status="render_failed",
                links=[],
                text="",
            )
            if cache:
                key = hashlib.sha256(
                    json.dumps([url, sorted(hosts)]).encode()
                ).hexdigest()
                file = cache / (key + ".gz")
                if file.exists():
                    results[t] = json.loads(gzip.decompress(file.read_bytes()))
                    return
            results[t] = row
            blocked = Counter()
            async with limit:
                ctx = await browser.new_context(
                    service_workers="block", accept_downloads=False
                )
                try:

                    async def route(req):
                        request = req.request
                        target = request.url
                        if request.method != "GET" or request.resource_type not in (
                            "document",
                            "script",
                            "xhr",
                            "fetch",
                            "stylesheet",
                        ):
                            return await req.abort()
                        for _ in range(4):
                            if not allowed(target, hosts) or row.get("limited"):
                                blocked[urlsplit(target).hostname or "unknown"] += 1
                                return await req.abort()
                            try:
                                response = await req.fetch(
                                    url=target, max_redirects=0, timeout=8000
                                )
                            except Exception:
                                blocked["network"] += 1
                                return await req.abort()
                            if response.status == 429:
                                row["limited"] = urlsplit(target).hostname
                                row["retryAfter"] = response.headers.get("retry-after")
                            if response.status in (301, 302, 303, 307, 308):
                                target = urljoin(
                                    target, response.headers.get("location", "")
                                )
                                continue
                            if (
                                request.is_navigation_request()
                                and request.resource_type == "document"
                            ):
                                row["final"] = target
                            if response.status >= 400:
                                blocked[str(response.status)] += 1
                            return await req.fulfill(response=response)
                        await req.abort()

                    await ctx.route("**/*", route)
                    await ctx.route_web_socket("**/*", lambda ws: ws.close())
                    page = await ctx.new_page()
                    response = await page.goto(
                        url, wait_until="domcontentloaded", timeout=16000
                    )
                    if not response or response.status != 200:
                        row["status"] = (
                            f"render_http_{response.status}"
                            if response
                            else "render_no_response"
                        )
                        return
                    if BLOCKED.search(await page.title()):
                        row["status"] = "render_blocked"
                        return
                    try:
                        await page.wait_for_function(READY, timeout=5500)
                        row["listReady"] = True
                    except BrowserTimeout:
                        row["listReady"] = False
                    text = " ".join(
                        (await page.locator("body").inner_text(timeout=3000)).split()
                    )
                    title = await page.title()
                    if not allowed(page.url, hosts) or not allowed(row["final"], hosts):
                        row["status"] = "render_redirect"
                        return
                    if (
                        len(text) < 150
                        or len(text) > 500000
                        or BLOCKED.search(title + " " + text[:180])
                    ):
                        row["status"] = "render_unreadable"
                        return
                    links = await page.eval_on_selector_all(
                        "a[href]",
                        """nodes => nodes.slice(0,1500).map(a =>
                        [(a.innerText || a.textContent || '').trim().slice(0,260), a.href.split('#')[0]])""",
                    )
                    row.update(status="200", text=text, title=title, links=links)
                except Exception as exc:
                    row["status"] = "render_" + type(exc).__name__
                finally:
                    row["blocked"] = dict(blocked.most_common(6))
                    if cache:
                        tmp = file.with_suffix(".tmp")
                        tmp.write_bytes(gzip.compress(json.dumps(row).encode()))
                        tmp.replace(file)
                    # Finish routed requests before disposing their API responses.
                    try:
                        for tab in ctx.pages:
                            await tab.close()
                        await ctx.unroute_all(behavior="wait")
                    finally:
                        await ctx.close()

        await asyncio.gather(*(one(t, *args) for t, args in targets.items()))
        await browser.close()
    return results


def render(targets, cache=None):
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    return asyncio.run(render_all(targets, cache)) if targets else {}
