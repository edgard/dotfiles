import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "home/.chezmoiscripts"
PREFERENCES = SCRIPTS / "run_onchange_after_40-macos-preferences.sh.tmpl"
REX = SCRIPTS / "run_onchange_after_50-rex-preferences.sh.tmpl"
STUB = """#!/bin/sh
printf '%s %s\\n' "${0##*/}" "$*" >> "$HOME/calls"
case "${0##*/} $1" in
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
        self.preferences = self.source / PREFERENCES.name
        shutil.copy(PREFERENCES, self.preferences)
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

    def test_preferences_run_only_when_changed(self):
        first = self.apply()
        self.assertEqual(first.returncode, 0, first.stderr)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(sum(" write " in call for call in calls), 58)
        self.assertIn("defaults -currentHost write NSGlobalDomain com.apple.mouse.tapBehavior -int 1", calls)
        self.assertIn("killall Finder", calls)

        again = self.apply()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(self.calls.read_text().splitlines(), calls)

        self.preferences.write_text(self.preferences.read_text().replace("# Keyboard", "# Revised keyboard settings"))
        self.calls.write_text("")
        changed = self.apply()
        self.assertEqual(changed.returncode, 0, changed.stderr)
        new_calls = self.calls.read_text().splitlines()
        self.assertEqual(new_calls, calls)

    def test_required_write_failure_is_retried(self):
        self.env["FAIL_WRITE"] = "AppleLocale"
        self.assertNotEqual(self.apply().returncode, 0)
        self.assertNotIn("killall", self.calls.read_text())
        self.env.pop("FAIL_WRITE")
        self.calls.write_text("")
        retry = self.apply()
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertEqual(sum(" write " in c for c in self.calls.read_text().splitlines()), 58)

    def test_rex_preferences_apply_without_restarting_the_desktop(self):
        self.apply().check_returncode()
        self.calls.write_text("")
        shutil.copy(REX, self.source)
        self.apply().check_returncode()
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 9)
        self.assertIn("defaults write com.superlogical.rex Workspace.appIcon -string shell", calls)
        self.assertIn("defaults write com.superlogical.rex Workspace.appIconVisibility -string dockOnly", calls)
        self.assertIn("defaults write com.superlogical.rex Workspace.terminalFontName -string Iosevka Custom", calls)
        self.assertIn("defaults write com.superlogical.rex Workspace.terminalFontPointSize -float 16", calls)
        self.assertTrue(all(call.startswith("defaults write com.superlogical.rex ") for call in calls))

        self.apply().check_returncode()
        self.assertEqual(self.calls.read_text().splitlines(), calls)

    def test_non_macos_skips_preferences(self):
        shutil.copy(REX, self.source)
        result = self.apply("linux")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.read_text(), "")
