import os
from pathlib import Path
import pty
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
UPDATE = ROOT / "home/dot_local/bin/executable_update"
FAKE = """#!/bin/sh
tool=${0##*/}
printf '%s %s\\n' "$tool" "$*" >> "$HOME/calls"
case "$tool $*" in
  *"$FAIL"*) exit 19 ;;
  "brew bundle list "*"--file=-"*)
    read -r first
    case "$first" in 'npm "example"') echo example ;; *) exit 1 ;; esac ;;
  "brew bundle list "*"--formula"*) printf '%s\\n' "$FORMULAE" ;;
  "brew bundle list "*"--krew"*) echo neat ;;
  "brew bundle dump "*) printf '%s\\n' "$DUMP" ;;
  "brew bundle install "*|"brew bundle upgrade "*)
    test -z "$HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP$HOMEBREW_BUNDLE_INSTALL_CLEANUP" ;;
  "brew bundle cleanup "*)
    case " $* " in *' --force '*) exit 0 ;; esac
    [ -t 0 ] && [ -t 1 ] || exit 1
    read -r reply && [ "$reply" = y ] ;;
esac
"""


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.brewfile = self.home / ".Brewfile"
        self.brewfile.write_text('brew "chezmoi"\n')
        self.calls = self.home / "calls"
        self.calls.touch()
        self.env = dict(os.environ, HOME=temp.name, PATH=f"{temp.name}:/usr/bin:/bin",
                        FORMULAE="chezmoi", DUMP='npm "example"', FAIL="never-match",
                        HOMEBREW_BUNDLE_FORCE_INSTALL_CLEANUP="1", HOMEBREW_BUNDLE_INSTALL_CLEANUP="1")
        for tool in ("brew", "chezmoi"):
            path = self.home / tool
            path.write_text(FAKE)
            path.chmod(0o755)

    def update(self, *args, reply=None):
        self.calls.write_text("")
        if reply is None:
            return subprocess.run([UPDATE, *args], env=self.env, text=True,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=8)
        master, slave = pty.openpty()
        try:
            os.write(master, (reply + "\n").encode())
            result = subprocess.run([UPDATE, *args], env=self.env, text=True, stdin=slave,
                                    stdout=slave, stderr=subprocess.PIPE, timeout=8)
            # The pseudo-terminal echoes the reply and captures Homebrew's output.
            result.stdout = os.read(master, 65536).decode()
            return result
        finally:
            os.close(master)
            os.close(slave)

    def test_update_and_interactive_confirmation(self):
        result = self.update(reply="y")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.calls.read_text().splitlines()
        package_steps = [c for c in commands if c.startswith(("chezmoi update", "brew update", "brew bundle upgrade", "brew bundle cleanup"))]
        self.assertEqual(package_steps[:2], ["chezmoi update", "brew update"])
        self.assertEqual(package_steps[2], f"brew bundle upgrade --file={self.brewfile}")
        self.assertEqual(len(package_steps), 4)
        self.assertIn("--all", package_steps[-1])
        self.assertIn(f"--file={self.brewfile}", package_steps[-1])
        self.assertNotIn("--force", package_steps[-1])
        self.assertNotIn("--zap", package_steps[-1])
        dump = next(c for c in commands if c.startswith("brew bundle dump "))
        for kind in ("mas", "vscode", "go", "cargo", "uv", "npm"):
            self.assertIn("--" + kind, dump.split())
        self.assertNotIn("--krew", dump.split())
        self.assertIn('npm "example"', result.stdout)

    def test_no_tty_and_declined_cleanup_propagate(self):
        for reply in (None, "n"):
            with self.subTest(reply=reply):
                self.assertNotEqual(self.update("cleanup", reply=reply).returncode, 0)
                self.assertIn("brew bundle cleanup", self.calls.read_text())
                self.assertNotIn("--force", self.calls.read_text())

    def test_force_requires_explicit_option(self):
        for args in (("-y", "cleanup"), ("cleanup", "--yes")):
            with self.subTest(args=args):
                self.assertEqual(self.update(*args).returncode, 0)
                cleanup = self.calls.read_text().splitlines()[-1]
                self.assertIn("--force", cleanup.split())
                self.assertNotIn("--zap", cleanup.split())

    def test_install_has_no_cleanup(self):
        result = self.update("install")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"brew bundle install --file={self.brewfile}", self.calls.read_text())
        self.assertNotIn("cleanup", self.calls.read_text())

    def test_failures_stop_before_cleanup(self):
        for failure in ("chezmoi update", "brew update", "brew bundle upgrade", "chezmoi verify",
                        "brew bundle list", "--vscode", "brew bundle dump"):
            with self.subTest(failure=failure):
                self.env["FAIL"] = failure
                self.assertNotEqual(self.update("--yes").returncode, 0)
                self.assertIn(failure, self.calls.read_text())
                self.assertNotIn("brew bundle cleanup", self.calls.read_text())

    def test_corrupt_inventory_stops_cleanup(self):
        self.env["DUMP"] = "corrupt inventory"
        self.assertNotEqual(self.update("cleanup", "-y").returncode, 0)
        self.assertNotIn("brew bundle cleanup", self.calls.read_text())

    def test_missing_or_empty_manifest_and_missing_baseline(self):
        self.brewfile.unlink()
        for manifest in (None, "", "# only a comment\n", 'brew "jq"\n'):
            with self.subTest(manifest=manifest):
                if manifest is not None:
                    self.brewfile.write_text(manifest)
                self.env["FORMULAE"] = "jq" if manifest == 'brew "jq"\n' else ""
                self.assertNotEqual(self.update("--yes", "cleanup").returncode, 0)
                self.assertNotIn("brew bundle cleanup", self.calls.read_text())

    def test_profile_and_legacy_secrets(self):
        result = self.update("--profile", "work", "cleanup", "-y")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("chezmoi", result.stderr)
        result = self.update("secrets")
        self.assertIn("chezmoi add --encrypt", result.stdout + result.stderr)
        self.assertIn("chezmoi apply", result.stdout + result.stderr)
        self.assertEqual(self.calls.read_text(), "")


if __name__ == "__main__":
    unittest.main()
