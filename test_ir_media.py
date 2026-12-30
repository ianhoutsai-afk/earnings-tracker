from datetime import date
from unittest import TestCase
from unittest.mock import patch

from ir_media import extra_links, feed_items, render_targets
from ir_pdf import extract_pdf_text
from ir_scan import scan_sources

DAY = date(2026, 12, 21)
URL = "https://example.org"
REG = {"ABC": dict(ir=URL, identity="mapped")}
ROOT = dict(status="200", url=URL, final=URL, links=[], text="")
TEXT = "The company will release quarterly financial results on January 26, 2027."


class Media(TestCase):
    def test_feed_dates_and_entries_separate(self):
        rss = b"""<rss><channel><item><title>Will announce earnings</title>
        <pubDate>January 26, 2027</pubDate><link>/a</link></item>
        <item><description><![CDATA[<p>January 28, 2027</p>]]></description></item></channel></rss>"""
        self.assertEqual(
            feed_items(rss, URL),
            [("Will announce earnings", URL + "/a"), ("January 28, 2027", URL)],
        )
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><link href="/a"/><title>News</title></entry></feed>'
        self.assertEqual(feed_items(atom, URL), [("News", URL + "/a")])
        self.assertFalse(
            feed_items(b"<!DOCTYPE rss><rss><item><title>a</title></item></rss>", URL)
        )

    def test_discovery(self):
        root = dict(
            ROOT,
            links=[
                ("RSS", URL + "/feed"),
                ("RSS", "https://invalid.org/rss"),
                ("To report earnings", URL + "/a.PDF?q=1"),
                ("Earnings call transcript", URL + "/b.pdf"),
            ],
        )
        self.assertEqual(
            extra_links(root, REG["ABC"], DAY), ([URL + "/feed"], [URL + "/a.PDF?q=1"])
        )
        self.assertFalse(
            list(render_targets([dict(root, dynamic=True, status="403")], REG["ABC"]))
        )

    def test_pdf_failure(self):
        self.assertEqual(extract_pdf_text(b"%PDF-1.4 broken %%EOF"), "")
        self.assertEqual(extract_pdf_text(b"%PDF-1.4 truncated"), "")

    def check(self, *pages):
        with (
            patch("ir_scan.run"),
            patch("ir_scan.crawl"),
            patch("ir_scan.pages", return_value=[ROOT]),
            patch("ir_scan.enrich", return_value={"ABC": pages}),
        ):
            return scan_sources(REG, {}, DAY)["ABC"]

    def test_media_conflict_and_scope(self):
        pdf = dict(ROOT, kind="pdf", url=URL + "/notice.pdf", text=TEXT)
        feed = dict(ROOT, kind="feed", url=URL + "/rss", links=[(TEXT, URL)])
        dynamic = dict(ROOT, kind="dynamic", text=TEXT.replace("26,", "27,"))
        self.assertEqual(self.check(pdf, feed)["status"], "confirmed")
        self.assertEqual(self.check(pdf, dynamic)["status"], "conflict")
        self.assertEqual(
            self.check(dict(pdf, final="https://invalid.org"))["status"], "no_match"
        )
        self.assertEqual(
            self.check(dict(feed, links=[(TEXT, "https://invalid.org")]))["status"],
            "no_match",
        )

    def test_pdf_text_round_trip(self):
        import io

        try:
            from pypdf import PdfWriter
            from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        except ImportError:
            self.skipTest("Requires requirements-ir.txt")

        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 10 Tf 20 720 Td ({TEXT}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
        buf = io.BytesIO()
        writer.write(buf)
        self.assertEqual(extract_pdf_text(buf.getvalue()), TEXT)
        writer.encrypt("protected")
        buf = io.BytesIO()
        writer.write(buf)
        self.assertEqual(extract_pdf_text(buf.getvalue()), "")

    def test_dynamic_links_and_rss_flow(self):
        from ir_media import enrich

        feed = dict(
            ROOT,
            kind="feed",
            url=URL + "/rss",
            links=[("Company to release earnings", URL + "/news/a")],
        )
        rendered = dict(
            ROOT, kind="dynamic", links=[("Earnings release date", URL + "/b.pdf")]
        )
        root = dict(ROOT, dynamic=True, links=[("RSS", feed["url"])])
        records = {
            feed["url"]: feed,
            URL + "/news/a": dict(ROOT, url=URL + "/news/a"),
            URL + "/b.pdf": dict(ROOT, url=URL + "/b.pdf", kind="pdf"),
        }
        called = []
        result = enrich(
            REG,
            {"ABC": [root]},
            DAY,
            called.extend,
            records.__getitem__,
            lambda targets: {"ABC": rendered},
        )
        self.assertEqual(called, list(records))
        self.assertEqual(len(result["ABC"]), 4)

    def test_rate_limit_is_scoped_to_host_and_day(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import ir_scan

        with TemporaryDirectory() as tmp, patch(
            "ir_scan.CACHE", Path(tmp) / "day"
        ), patch("ir_scan.fetch_once", return_value={"status": "429"}) as request:
            ir_scan.CACHE.mkdir()
            self.assertEqual(ir_scan.fetch(URL)["status"], "429")
            self.assertEqual(ir_scan.fetch(URL + "/news")["status"], "deferred_429")
            self.assertEqual(ir_scan.read(URL + "/news")["status"], "deferred_429")
            request.assert_called_once_with(URL)
            ir_scan.fetch("https://other.example.org/")
            self.assertEqual(request.call_count, 2)
