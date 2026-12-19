"""Static checks for the pilot app autoscaling capacity."""

import re
import unittest
from pathlib import Path


APP_SCALING = Path(__file__).resolve().parents[1] / "pilot" / "app_scaling.tf"


class AppScalingTerraformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = APP_SCALING.read_text(encoding="utf-8")

    def block(self, header, source, indent=""):
        match = re.search(
            rf"(?ms)^{indent}{re.escape(header)}[ \t]*\{{[ \t]*\n(.*?)^{indent}\}}",
            source,
        )
        self.assertIsNotNone(match, f"Missing Terraform block: {header}")
        return match.group(1)

    def assert_assignment(self, block, name, value):
        self.assertRegex(block, rf"(?m)^[ \t]+{name}[ \t]*=[ \t]*{re.escape(value)}[ \t]*$")

    def test_minimum_defaults_to_one_and_requires_whole_numbers_from_one_to_six(self):
        variable = self.block('variable "app_min_capacity"', self.config)
        self.assert_assignment(variable, "type", "number")
        self.assert_assignment(variable, "default", "1")

        validation = self.block("validation", variable, indent="  ")
        self.assert_assignment(
            validation,
            "condition",
            "var.app_min_capacity >= 1 && var.app_min_capacity <= 6"
            " && floor(var.app_min_capacity) == var.app_min_capacity",
        )
        self.assert_assignment(
            validation,
            "error_message",
            '"app_min_capacity must be a whole number from 1 to the autoscaling maximum (6)."',
        )

    def test_target_uses_configured_minimum_and_maximum_of_six(self):
        target = self.block('resource "aws_appautoscaling_target" "app"', self.config)
        self.assert_assignment(target, "min_capacity", "var.app_min_capacity")
        self.assert_assignment(target, "max_capacity", "local.app_max_capacity")
        self.assert_assignment(self.block("locals", self.config), "app_max_capacity", "6")


if __name__ == "__main__":
    unittest.main()
