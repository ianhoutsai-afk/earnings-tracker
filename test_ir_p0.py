"""Offline regression coverage for RSS evidence and cross-run state."""

from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import ir_evidence as cache
import ir_fallback
import ir_rss_audit
import ir_scan
import phase4d as phase
from ir_media import feed_entries

DAY = date(2026, 12, 31)
HOME = "https://ir.example.org"
FEED = HOME + "/rss"
ARTICLE = HOME + "/earnings"
REG = {"ABC": dict(ir=HOME, identity="mapped", cik="0001")}
TEXT = "Example will release fourth quarter earnings on January 26, 2027."
DENIED = dict(url=HOME, status="403", text="", links=[])
ENTRY = dict(cik="0001", primary=HOME, newsrooms={}, feed=FEED)


def rss(fields, link=ARTICLE):
    xml = f'<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><item><title>Company to report earnings</title><link>{link}</link>{fields}</item></channel></rss>'
    return make_feed(xml)


def make_feed(xml):
    entries = feed_entries(xml.encode(), FEED)
    return dict(
        url=FEED,
        final=FEED,
        status="200",
        kind="feed",
        text="",
        feedEntries=entries,
        links=[(e["label"], e["url"]) for e in entries],
    )


def body(text=TEXT):
    return f"<content:encoded><![CDATA[<p>{text}</p>]]></content:encoded>"


def direct(feed, *others):
    return ir_scan.evaluate(
        REG, {"ABC": [DENIED]}, {"ABC": [feed, *others]}, {}, True, DAY, {}
    )["ABC"]


def confirmed(day="2027-01-26"):
    return dict(
        status="confirmed",
        pages={ARTICLE: "200"},
        candidates=[
            dict(sourceUrl=ARTICLE, date=day, method="parsed", period="2026Q4")
        ],
    )


def reconcile(row, prior=None, today=DAY, reviewed=None):
    out, state = cache.reconcile(
        REG, {"ABC": row}, reviewed or {}, prior or {}, today, phase.combine
    )
    return out["ABC"], state


class FeedTests(TestCase):
    def test_description_and_title_cannot_confirm(self):
        for fields in [
            f"<description>{TEXT}</description>",
            f"<summary>{TEXT}</summary>",
            f"<pubDate>January 26, 2027</pubDate>",
            f"<content>{TEXT}</content>",
            body(TEXT + " Read more"),
            body(TEXT + "…"),
        ]:
            feed = rss(fields)
            self.assertNotEqual(feed["feedEntries"][0]["kind"], "full")
            self.assertFalse(direct(feed)["candidates"])
        self.assertFalse(
            direct(
                make_feed(
                    f"<rss><item><title>{TEXT}</title><link>{ARTICLE}</link></item></rss>"
                )
            )["candidates"]
        )

    def test_only_body_no_published_date_or_cross_entry_join(self):
        feed = rss(
            "<description>" + TEXT + "</description>" + body("We will host a call.")
        )
        self.assertFalse(direct(feed)["candidates"])
        feed = make_feed(
            f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="/one"/><content>We will report earnings on</content></entry><entry><link href="/two"/><content>January 26, 2027.</content></entry></feed>'
        )
        self.assertFalse(direct(feed)["candidates"])

    def test_link_scope_and_external_atom_body(self):
        for u in ["", FEED, "http://ir.example.org/a", "https://foreign.example/a"]:
            self.assertFalse(direct(rss(body(), u))["candidates"])
        feed = make_feed(
            f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="/earnings"/><content src="/file">{TEXT}</content></entry></feed>'
        )
        self.assertFalse(direct(feed)["candidates"])
        self.assertFalse(
            direct(dict(rss(body()), final="https://other.example/rss"))["candidates"]
        )

    def test_atom_and_rss_provenance(self):
        atom = make_feed(
            f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="/earnings"/><content type="html">{TEXT}</content></entry></feed>'
        )
        for feed in (atom, rss(body())):
            row = direct(feed)
            self.assertEqual(row["status"], "confirmed")
            event = row["candidates"][0]
            self.assertEqual(
                (event["method"], event["sourceUrl"], event["feedUrl"]),
                ("rss_full", ARTICLE, FEED),
            )
            self.assertEqual(reconcile(row)[1]["ABC"]["via"], FEED)

    def test_fallback_and_probe_use_full_body_on_403(self):
        for fields, expected in [
            (body(), True),
            (f"<description>{TEXT}</description>", False),
        ]:
            pages = {FEED: rss(fields), ARTICLE: dict(DENIED, url=ARTICLE)}
            with patch.dict(ir_fallback.SOURCES, {"ABC": ENTRY}, clear=True), patch(
                "ir_scan.crawl"
            ), patch("ir_scan.run", list), patch(
                "ir_scan.read", pages.__getitem__
            ), patch(
                "ir_scan.pages", return_value=[DENIED]
            ):
                probe = ir_rss_audit.audit(REG, DAY, list, pages.__getitem__)["ABC"]
                scanned = ir_scan.scan_sources(REG, {}, DAY)["ABC"]
            self.assertEqual(probe["articles"][ARTICLE], "403")
            self.assertEqual(bool(probe["candidates"]), expected)
            self.assertEqual(scanned["status"] == "confirmed", expected)

    def test_legacy_links_have_no_proof(self):
        feed = rss(body())
        del feed["feedEntries"]
        self.assertFalse(direct(feed)["candidates"])

    def test_repeated_summary_and_full_body_script_are_not_proof(self):
        duplicated = rss("<description>" + TEXT + "</description>" + body())
        self.assertEqual(duplicated["feedEntries"][0]["kind"], "summary")
        self.assertFalse(direct(duplicated)["candidates"])
        self.assertFalse(
            direct(rss(body("<script>" + TEXT + "</script>Link only")))["candidates"]
        )

    def test_negative_summary_blocks_cache_and_positive_body(self):
        warning = rss("<description>Earnings release postponed.</description>" + body())
        row = direct(warning)
        self.assertEqual(row["status"], "uncertain")
        self.assertFalse(reconcile(row, reconcile(confirmed())[1])[1])

    def test_digest_is_of_body_only(self):
        import hashlib

        candidate = direct(rss(body()))["candidates"][0]
        self.assertEqual(
            candidate["evidenceHash"], hashlib.sha256(TEXT.encode()).hexdigest()
        )

    def test_conflict_and_withdrawal(self):
        article = dict(
            url=ARTICLE,
            status="200",
            final=ARTICLE,
            text=TEXT.replace("26,", "27,"),
            links=[],
        )
        self.assertEqual(direct(rss(body()), article)["status"], "conflict")
        warning = make_feed(
            f"<rss><item><title>Company postpones earnings release</title><link>{ARTICLE}</link></item></rss>"
        )
        self.assertEqual(direct(warning)["status"], "uncertain")


class EvidenceTests(TestCase):
    def setUp(self):
        self.old = reconcile(confirmed())[1]
        self.unavailable = dict(status="unavailable", pages={ARTICLE: "403"})

    def test_cache_is_not_fresh_and_age_does_not_reset(self):
        row, state = reconcile(self.unavailable, self.old, DAY + timedelta(days=7))
        self.assertEqual(row["status"], "cached")
        self.assertIsNone(row["date"])
        self.assertEqual(row["lastKnown"]["date"], "2027-01-26")
        self.assertEqual(self.old, state)
        self.assertFalse(reconcile(self.unavailable, state, DAY + timedelta(days=8))[1])

    def test_timeouts_and_blocked_index(self):
        for pages in [
            {HOME: "403"},
            {ARTICLE: "429"},
            {ARTICLE: "ReadTimeout"},
            {ARTICLE: "503"},
        ]:
            self.assertEqual(
                reconcile(dict(self.unavailable, pages=pages), self.old)[0]["status"],
                "cached",
            )

    def test_fail_closed(self):
        for code in ["404", "410", "200", "redirect", "unreadable"]:
            self.assertFalse(
                reconcile(
                    dict(self.unavailable, pages={HOME: "403", ARTICLE: code}), self.old
                )[1]
            )
        for status in ["conflict", "uncertain", "review_required"]:
            self.assertFalse(
                reconcile(dict(self.unavailable, status=status), self.old)[1]
            )
        self.assertFalse(
            reconcile(
                self.unavailable,
                self.old,
                reviewed={"ABC": dict(status="no_match", pages={ARTICLE: "200"})},
            )[1]
        )

    def test_changed_or_conflicting_notice(self):
        row, state = reconcile(confirmed("2027-01-27"), self.old)
        self.assertEqual(row["change"], "same_period_date_changed")
        self.assertEqual(state["ABC"]["date"], "2027-01-27")
        self.assertFalse(
            reconcile(confirmed(), self.old, reviewed={"ABC": confirmed("2027-01-27")})[
                1
            ]
        )

    def test_corrupt_or_ineligible_cache(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            for text in ["not JSON", "[]", '{"version": 2,"rows": {}}']:
                path.write_text(text)
                self.assertFalse(cache.restore(path, REG, DAY))
            for bad in [
                dict(cik="2"),
                dict(primary="https://other.example"),
                dict(sourceUrl="https://bad.example/path"),
                dict(observedOn="2027-01-01"),
                dict(date="2026-12-30"),
                dict(date="bad"),
            ]:
                cache.store(path, {"ABC": dict(self.old["ABC"], **bad)})
                self.assertFalse(cache.restore(path, REG, DAY))

    def test_newsroom_requires_continued_approval(self):
        origin = "https://news.example.org/"
        url = origin + "article"
        entry = dict(ENTRY, newsrooms={origin: HOME})
        row = confirmed()
        row.update(pages={url: "200"}, fallbackOrigins={url: origin})
        row["candidates"][0].update(sourceUrl=url, method="newsroom")
        with patch.dict(ir_fallback.SOURCES, {"ABC": entry}):
            prior = reconcile(row)[1]
            self.assertEqual(
                reconcile(dict(self.unavailable, pages={origin: "403"}), prior)[1],
                prior,
            )
        self.assertFalse(reconcile(self.unavailable, prior)[1])

    def test_partial_run_cannot_overwrite_state(self):
        with self.assertRaises(ValueError):
            cache.reconcile(REG, {}, {}, self.old, DAY, phase.combine)

    def test_release_day_boundary_and_recovery(self):
        row, state = reconcile(confirmed("2026-12-31"))
        self.assertIn("ABC", state)
        self.assertFalse(reconcile(self.unavailable, state, DAY + timedelta(days=1))[1])
        stale = reconcile(self.unavailable, self.old)[1]
        fresh, state = reconcile(confirmed(), stale, DAY + timedelta(days=1))
        self.assertEqual(fresh["status"], "confirmed")
        self.assertEqual(state["ABC"]["observedOn"], "2027-01-01")

    def test_two_clean_jobs_same_day(self):
        with TemporaryDirectory() as tmp, patch.object(
            phase, "SOURCES", REG
        ), patch.object(phase, "REVIEWS", {}), patch.object(phase, "TODAY", DAY):
            first = Path(tmp) / "a" / "phase4d"
            second = Path(tmp) / "b" / "phase4d"
            with patch.object(phase, "OUT", first), patch.object(
                phase, "scan_sources", side_effect=[{"ABC": confirmed()}, {}]
            ):
                phase.ir()
            restored = second.parent / "ir-evidence" / "state.json"
            restored.parent.mkdir(parents=True)
            restored.write_bytes(
                (first.parent / "ir-evidence" / "state.json").read_bytes()
            )
            with patch.object(phase, "OUT", second), patch.object(
                phase,
                "scan_sources",
                side_effect=[{"ABC": self.unavailable}, {"ABC": self.unavailable}],
            ) as scan:
                phase.ir()
                self.assertEqual(
                    scan.call_args.args[0]["ABC"]["entrypoints"]["tracked"], ARTICLE
                )
                self.assertEqual(
                    phase.load("evidence")["rows"]["ABC"]["status"], "cached"
                )
                self.assertEqual(
                    phase.load("automatic")["rows"]["ABC"]["status"], "unavailable"
                )
