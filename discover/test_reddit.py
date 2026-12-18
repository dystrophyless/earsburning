import io
import unittest


class CliTests(unittest.TestCase):
    def test_cli_rejects_unknown_source(self):
        import sys
        from unittest.mock import patch
        from discover.__main__ import main
        with patch.object(sys, "argv", ["discover", "demo", "--sources", "hn,twitter"]), \
                patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            main()


if __name__ == "__main__":
    unittest.main()
