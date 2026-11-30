import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "home/.chezmoiscripts"
STUB = """#!/bin/sh
printf '%s %s\\n' "${0##*/}" "$*" >> "$HOME/calls"
case "${0##*/} $1" in
    "defaults read") test -f "$HOME/$3" ;;
    "defaults delete") rm "$HOME/$3" ;;
    "defaults write") test "$3" != "${FAIL_WRITE:-}" ;;
    "killall "*|"osascript "*) exit 1 ;;
esac
"""


class MacPreferencesTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.calls = self.home / "calls"
        self.calls.touch()
        stubs = self.home / "bin"
        stubs.mkdir()
        for name in ("defaults", "osascript", "killall"):
            executable = stubs / name
            executable.write_text(STUB)
            executable.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": f"{stubs}:/usr/bin:/bin"}
        self.source = self.home / "source/.chezmoiscripts"
        self.source.mkdir(parents=True)
        for file in SCRIPTS.glob("*-macos-*.sh.tmpl"):
            shutil.copy(file, self.source)
        self.config = self.home / "config.toml"
        self.config.write_text("")
        (self.home / "destination").mkdir()

    def apply(self, os_name="darwin"):
        return subprocess.run(
            [shutil.which("chezmoi"), "--source", self.source.parent,
             "--destination", self.home / "destination", "--config", self.config,
             "--persistent-state", self.home / "state", "--cache", self.home / "cache",
             "--override-data", json.dumps({"chezmoi": {"os": os_name}}), "apply"],
            env=self.env, capture_output=True, text=True, timeout=15,
        )

    def test_only_legacy_keys_are_removed_and_second_apply_is_quiet(self):
        existing = ["skip-verify", "skip-verify-remote"]
        for key in existing + ["unrelated"]:
            (self.home / key).touch()
        first = self.apply()
        self.assertEqual(first.returncode, 0, first.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(" write " in call for call in calls), 58)
        self.assertEqual(
            [c for c in calls if c.startswith("defaults delete ")],
            [f"defaults delete com.apple.frameworks.diskimages {key}" for key in existing],
        )
        self.assertTrue((self.home / "unrelated").exists())
        self.assertIn("defaults -currentHost write NSGlobalDomain com.apple.mouse.tapBehavior -int 1", calls)
        self.assertIn("killall Finder", calls)

        again = self.apply()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.calls.read_text().splitlines(), calls)

        # A new preference revision reruns writes without rerunning the migration.
        preferences = next(self.source.glob("run_onchange*"))
        preferences.write_text(preferences.read_text().replace("set -euo", "# Revision\nset -euo"))
        self.calls.write_text("")
        changed = self.apply()
        self.assertEqual(changed.returncode, 0, changed.stderr)
        new_calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(" write " in call for call in new_calls), 58)
        self.assertFalse(any(c.startswith("defaults read") for c in new_calls))

    def test_required_write_failure_is_retried(self):
        self.env["FAIL_WRITE"] = "AppleLocale"
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertNotIn("killall", self.calls.read_text())
        self.env.pop("FAIL_WRITE")
        self.calls.write_text("")
        retry = self.apply()
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertEqual(sum(" write " in c for c in self.calls.read_text().splitlines()), 58)

    def test_non_macos_skips_preferences_and_migration(self):
        result = self.apply("linux")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.read_text(), "")
