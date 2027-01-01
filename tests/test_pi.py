"""Check the package sources written by the chezmoi Pi settings modifier."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


MODIFIER = Path(__file__).resolve().parents[1] / "home/dot_pi/agent/modify_settings.json"


class PiSettingsTest(unittest.TestCase):
    def test_extensions_stay_pinned_and_preserve_local_settings(self):
        rendered = subprocess.check_output(
            [sys.executable, MODIFIER], input='{"lastChangelogVersion":"local"}', text=True
        )
        settings = json.loads(rendered)
        self.assertEqual(settings["lastChangelogVersion"], "local")
        self.assertTrue(settings["packages"])
        for package in settings["packages"]:
            source = package["source"] if isinstance(package, dict) else package
            self.assertRegex(source, r"^npm:(?:@[\w.-]+/)?[\w.-]+@\d+\.\d+\.\d+$")
