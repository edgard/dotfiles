"""Recover the shared key and deploy each profile in a disposable home."""
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHEZMOI = shutil.which("chezmoi")
PROFILES = ("home", "work", "laptop")


def fake_op(args):
    assert len(args) == 4 and args[:3] == ["read", "op://Private/_chezmoi_age_home/home.txt", "--out-file"]
    destination = Path(args[3])
    assert destination.name == "home.txt" and not destination.exists()
    assert destination.parent.parent == Path.home() / ".config/chezmoi/keys"
    assert stat.S_IMODE(destination.parent.stat().st_mode) == 0o700
    if "TEST_OP_ERROR" in os.environ:
        sys.exit(os.environ["TEST_OP_ERROR"])
    shutil.copyfile(os.environ["TEST_BACKUP"], destination)


@unittest.skipUnless(CHEZMOI and sys.platform == "darwin", "requires native chezmoi on macOS")
class ProfileRecoveryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name).resolve()
        self.repo = self.temp / "repo"
        self.helper = self.repo / "tools/restore-age-key"
        self.helper.parent.mkdir(parents=True)
        shutil.copy(ROOT / "tools/restore-age-key", self.helper)
        shutil.copy(ROOT / ".chezmoiroot", self.repo)
        (self.repo / "home").mkdir()
        for name in (".chezmoiignore", ".chezmoi.toml.tmpl"):
            shutil.copy(ROOT / "home" / name, self.repo / "home")
        bindir = self.temp / "bin"
        bindir.mkdir()
        (bindir / "chezmoi").symlink_to(CHEZMOI)
        (bindir / "age-keygen").symlink_to(shutil.which("age-keygen"))
        op = bindir / "op"
        op.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(__file__)} --fake-op "$@"\n')
        op.chmod(0o755)
        self.backup = self.temp / "backup"
        self.env = {"PATH": f"{bindir}:/usr/bin:/bin", "TMPDIR": str(self.temp),
                    "TEST_BACKUP": str(self.backup)}
        self.initialize("home", "--promptDefaults")
        self.backup.write_bytes(self.run_cli("chezmoi", "age-keygen").stdout)
        self.backup.chmod(0o600)
        recipient = self.run_cli("age-keygen", "-y", self.backup).stdout.decode().strip()
        config = self.temp / "encrypt.json"
        config.write_text(json.dumps({"encryption": "age", "age": {"recipient": recipient}}))
        self.profiles = self.repo / "home/dot_config/private_local/private_profiles"
        for profile in PROFILES:
            ciphertext = self.run_cli("chezmoi", "--config", config, "encrypt", data=profile.encode()).stdout
            folder = self.profiles / f"private_{profile}"
            folder.mkdir(parents=True)
            (folder / "encrypted_private_gitconfig.age").write_bytes(ciphertext)

    def initialize(self, profile, *answers):
        self.home = self.temp / profile
        self.home.mkdir()
        self.env["HOME"] = str(self.home)
        self.run_cli("chezmoi", "--source", self.repo, "init", *answers)
        self.key = self.home / ".config/chezmoi/keys/home.txt"
        self.public = self.key.with_suffix(".txt.pub")

    def run_cli(self, *args, data=b"", success=True):
        result = subprocess.run(args, cwd=self.repo, env=self.env, input=data, capture_output=True, timeout=20)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def test_restore_and_apply_only_selected_profile(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                if profile != "home":
                    self.initialize(profile, "--promptString", f"Profile={profile}")
                self.run_cli("chezmoi", "--no-tty", "--source", self.repo, "init")
                for _ in range(2):
                    self.run_cli(self.helper)
                self.assertEqual(self.key.read_bytes(), self.backup.read_bytes())
                self.assertEqual(self.public.read_bytes(), self.run_cli("age-keygen", "-y", self.key).stdout)
                self.assertEqual(stat.S_IMODE(self.key.parent.stat().st_mode), 0o700)
                for f in (self.key, self.public):
                    self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
                self.run_cli("chezmoi", "--source", self.repo, "apply")
                profiles = self.home / ".config/local/profiles"
                self.assertEqual(list(profiles.iterdir()), [profiles / profile])
                file = profiles / profile / "gitconfig"
                self.assertEqual(file.read_bytes(), profile.encode())
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)

    def test_new_profile_without_private_files(self):
        self.initialize("studio", "--promptString", "Profile=studio")
        self.run_cli("chezmoi", "--source", self.repo, "apply")
        self.assertEqual(list((self.home / ".config/local/profiles").iterdir()), [])

    def test_failed_attachment_read_preserves_op_error_and_installs_nothing(self):
        for error in ("not signed in", "attachment not found"):
            with self.subTest(error=error):
                self.env["TEST_OP_ERROR"] = error
                result = self.run_cli(self.helper, success=False)
                self.assertIn(error.encode(), result.stderr)
                self.assertEqual(list(self.key.parent.iterdir()), [])

    def test_wrong_age_key_is_rejected(self):
        self.backup.write_bytes(self.run_cli("chezmoi", "age-keygen").stdout)
        self.run_cli(self.helper, success=False)
        self.assertEqual(list(self.key.parent.iterdir()), [])

    def test_checks_inactive_ciphertext_before_install(self):
        (self.profiles / "private_work/encrypted_private_gitconfig.age").write_bytes(b"corrupt")
        self.run_cli(self.helper, success=False)
        self.assertFalse(self.key.exists())
        self.assertFalse(self.public.exists())

    def test_conflicting_recipient_config_stops_before_restore(self):
        config = self.home / ".config/chezmoi/chezmoi.toml"
        config.write_text(config.read_text().replace("[age]", '[age]\nrecipient = "another-recipient"'))
        self.run_cli(self.helper, success=False)
        self.assertFalse(self.key.parent.exists())

    def test_preserves_conflicting_or_symlinked_destination(self):
        self.key.parent.mkdir()
        self.public.write_text("existing recipient")
        self.run_cli(self.helper, success=False)
        self.assertEqual(self.public.read_text(), "existing recipient")
        self.assertFalse(self.key.exists())
        self.public.unlink()
        self.key.symlink_to(self.backup)
        self.run_cli(self.helper, success=False)
        self.assertTrue(self.key.is_symlink())
        self.assertFalse(self.public.exists())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake-op"]:
        fake_op(sys.argv[2:])
    else:
        unittest.main()
