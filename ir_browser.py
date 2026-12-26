"""Render selected JavaScript shells in isolated, short-lived browser contexts."""
import asyncio
from ir_discovery import allowed
from ir_media import BLOCKED


async def render_all(targets):
    from playwright.async_api import async_playwright
    results = {}
    limit = asyncio.Semaphore(4)
    async with async_playwright() as api:
        browser = await api.chromium.launch(channel="chrome", chromium_sandbox=True)

        async def one(t, url, hosts):
            row = dict(url=url, final=url, kind="dynamic", status="render_failed", links=[], text="")
            results[t] = row
            async with limit:
                ctx = await browser.new_context(service_workers="block", accept_downloads=False)
                try:
                    async def route(req):
                        request = req.request
                        if (request.method == "GET" and allowed(request.url, hosts)
                                and request.resource_type in ("document", "script", "xhr", "fetch", "stylesheet")):
                            try:
                                response = await req.fetch(max_redirects=0, timeout=9000)
                            except Exception:
                                return await req.abort()
                            if not 300 <= response.status < 400:
                                return await req.fulfill(response=response)
                        await req.abort()

                    await ctx.route("**/*", route)
                    await ctx.route_web_socket("**/*", lambda ws: ws.close())
                    page = await ctx.new_page()
                    response = await page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    if not response or response.status != 200:
                        row["status"] = f"render_http_{response.status}" if response else "render_no_response"
                        return
                    if not allowed(page.url, hosts):
                        row["status"] = "render_redirect"
                        return
                    await page.wait_for_timeout(2500)
                    text = " ".join((await page.locator("body").inner_text(timeout=3000)).split())
                    title = await page.title()
                    if len(text) < 150 or len(text) > 500000 or BLOCKED.search(title + " " + text[:180]):
                        row["status"] = "render_unreadable"
                        return
                    links = await page.eval_on_selector_all("a[href]", """nodes => nodes.slice(0,1500).map(a =>
                        [a.innerText.trim().slice(0,260), a.href.split('#')[0]])""")
                    row.update(status="200", final=page.url, text=text, title=title, links=links)
                except Exception as exc:
                    row["status"] = "render_" + type(exc).__name__
                finally:
                    await ctx.close()

        await asyncio.gather(*(one(t, *args) for t, args in targets.items()))
        await browser.close()
    return results


def render(targets):
    return asyncio.run(render_all(targets)) if targets else {}
