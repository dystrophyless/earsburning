"""Pin journald drop-in ordering, caps, and syslog disabling in bootstrap.sh (stdlib only)."""

from __future__ import annotations

import configparser
from pathlib import Path
import re
import unittest

SERVER_DIR = Path(__file__).resolve().parent


class BootstrapJournaldTest(unittest.TestCase):
    def setUp(self) -> None:
        self.script = (SERVER_DIR / "bootstrap.sh").read_text(encoding="utf-8")

    def test_journald_dropin_sorts_after_syslog_and_disables_forwarding(self) -> None:
        dir_match = re.search(r'(?m)^JOURNALD_DROPIN_DIR="([^"]+)"$', self.script)
        self.assertIsNotNone(dir_match)
        assert dir_match is not None
        self.assertEqual(dir_match.group(1), "/etc/systemd/journald.conf.d")

        dropin_match = re.search(
            r'(?m)^JOURNALD_DROPIN="\$\{JOURNALD_DROPIN_DIR\}/([^"]+\.conf)"$',
            self.script,
        )
        self.assertIsNotNone(dropin_match)
        assert dropin_match is not None
        dropin_name = dropin_match.group(1)
        self.assertGreater(
            dropin_name,
            "syslog.conf",
            "drop-in must sort after Ubuntu's /usr/lib/systemd/journald.conf.d/syslog.conf",
        )

        heredoc_match = re.search(
            r'cat >"\$\{JOURNALD_DROPIN\}" <<\'EOF\'\n(.*?)\nEOF\n',
            self.script,
            re.DOTALL,
        )
        self.assertIsNotNone(heredoc_match)
        assert heredoc_match is not None

        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str  # type: ignore[method-assign]
        parser.read_string(heredoc_match.group(1))
        self.assertIn("Journal", parser.sections())
        journal = parser["Journal"]
        self.assertEqual(journal.get("SystemMaxUse"), "500M")
        self.assertEqual(journal.get("MaxRetentionSec"), "14day")
        self.assertEqual(journal.get("ForwardToSyslog"), "no")

    def test_removes_old_dropin_before_restarting_journald(self) -> None:
        old_match = re.search(
            r'(?m)^OLD_JOURNALD_DROPIN="\$\{JOURNALD_DROPIN_DIR\}/earsburning\.conf"$',
            self.script,
        )
        self.assertIsNotNone(old_match)

        write_pos = self.script.index('cat >"${JOURNALD_DROPIN}" <<\'EOF\'')
        chmod_pos = self.script.index('chmod 0644 "${JOURNALD_DROPIN}"')
        remove_pos = self.script.index('rm -f "${OLD_JOURNALD_DROPIN}"')
        restart_pos = self.script.index("systemctl restart systemd-journald")

        self.assertLess(write_pos, chmod_pos)
        self.assertLess(chmod_pos, remove_pos)
        self.assertLess(remove_pos, restart_pos)
