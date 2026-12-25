"""Verify the landing page records nothing and matches its CSP script hash."""

import base64
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANDING = ROOT / "pilot" / "index.html"
SITE_CONF = Path(__file__).resolve().with_name("site.conf.template")


class LandingPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = LANDING.read_text(encoding="utf-8")
        cls.raw = LANDING.read_bytes()
        cls.site_conf = SITE_CONF.read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", cls.html, re.DOTALL)
        assert len(scripts) == 1, f"Expected 1 inline script, found {len(scripts)}"
        cls.script = scripts[0]

    def test_csp_hash_matches_lf_normalised_script(self):
        normalised = self.script.replace("\r\n", "\n")
        digest = base64.b64encode(hashlib.sha256(normalised.encode("utf-8")).digest()).decode("ascii")
        expected_csp = (
            f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; "
            "connect-src 'none'; img-src 'self' data:; font-src data:; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        )
        csps = re.findall(r'add_header Content-Security-Policy "([^"]+)" always;', self.site_conf)
        self.assertEqual(csps, [expected_csp, expected_csp])
        self.assertNotIn(b"\r\n", self.raw)

    def test_no_event_sending_or_invitation_tracking(self):
        for forbidden in (
            "fetch",
            "sendBeacon",
            "XMLHttpRequest",
            "pilot-endpoint",
            "pilot-event",
            "suite-v2",
            "IntersectionObserver",
            "URLSearchParams",
            "crypto.getRandomValues",
            "visibilitychange",
            "intent_confirmed",
            "options_changed",
            "network_preferred",
            "pricing_seen",
            "pricing_click",
            "plan_chosen",
            "review_closed",
        ):
            self.assertNotIn(forbidden, self.script, f"Unexpected {forbidden!r} in landing script")
        self.assertNotIn('id="invitation"', self.html)
        self.assertNotIn("pilot-endpoint", self.html)
        self.assertNotIn("reply to your invitation", self.html)
        self.assertNotIn("To request early access", self.html)
        self.assertNotIn("confirms your interest", self.html)
        self.assertNotIn("Confirm interest", self.html)
        self.assertNotIn("Thanks for your interest", self.html)

    def test_updated_plan_summary_copy(self):
        self.assertIn(
            '<p id="disclosure">Early access hasn’t opened yet. This is a price preview: '
            'nothing is recorded and you won’t be charged.</p>',
            self.html,
        )
        self.assertIn('<h2 id="thanks-title" tabindex="-1">Your plan summary.</h2>', self.html)
        self.assertIn(
            "$id('continue-plan').textContent='See summary \\u2014 $'+total()+'/month';",
            self.script,
        )


if __name__ == "__main__":
    unittest.main()
