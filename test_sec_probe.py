import os
from unittest import TestCase
from unittest.mock import Mock, patch

from sec_probe import check


class ProbeTest(TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch("sec_probe.requests.get")
    def test_absent_contact(self, get):
        self.assertEqual(check("filing", True), "missing_contact")
        get.assert_not_called()

    @patch.dict(
        os.environ,
        {
            "SEC_CONTACT_EMAIL": "test@invalid.test",
            "SEC_PROXY_URL": "https://proxy.invalid",
            "PROXY_TOKEN": "fixture",
        },
        clear=True,
    )
    @patch("sec_probe.requests.get")
    def test_no_redirect_or_fallback(self, get):
        get.return_value = Mock(status_code=302)
        self.assertEqual(check("filing", True), "http_302")
        self.assertEqual(get.call_count, 1)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertIn("X-Proxy-Token", get.call_args.kwargs["headers"])
        get.return_value = Mock(status_code=200, content=b'{"cik":320193}')
        self.assertEqual(check("submissions", False), "validated")
        self.assertNotIn("X-Proxy-Token", get.call_args.kwargs["headers"])
        get.return_value.content = b'{"cik":1}'
        self.assertEqual(check("submissions", True), "issuer_mismatch")
