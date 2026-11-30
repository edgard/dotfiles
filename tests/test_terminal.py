import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "home"


class TerminalTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.local = self.home / ".config/local"
        self.env = {
            "HOME": str(self.home),
            "PATH": "/usr/bin:/bin",
            "TERM": "xterm-256color",
            "GIT_CONFIG_NOSYSTEM": "1",
        }

    def render(self, source, destination, profile):
        config = self.home / "chezmoi.toml"
        config.write_text(f'[data]\nprofile = "{profile}"\n')
        with (self.home / destination).open("w") as output:
            subprocess.run(
                [shutil.which("chezmoi"), "--config", config, "--source", self.home,
                 "execute-template", "--file", SOURCE / source],
                env=self.env, stdout=output, check=True,
            )

    def test_zsh_layers_and_history(self):
        for directory, content in [
            ("profiles/home", {"20-last.zsh": "H2", "10-first.zsh": "H1"}),
            ("profiles/work", {"20-last.zsh": "W2", "10-first.zsh": "W1"}),
            ("", {"20-last.zsh": "L2", "10-first.zsh": "L1"}),
        ]:
            parent = self.local / directory
            parent.mkdir(parents=True, exist_ok=True)
            for name, marker in content.items():
                (parent / name).write_text(f'typeset TRACE="${{TRACE}}{marker}"\n')
        common = self.local / "00-common.zsh"
        common.write_text('TRACE+=C\n')
        (self.local / "profiles/home/00-common.zsh").write_bytes(common.read_bytes())
        (self.local / "profiles/work/00-common.zsh").symlink_to(common)
        shutil.copy(SOURCE / "dot_zshenv", self.home / ".zshenv")

        for profile, expected in [("home", "H1H2CL1L2"), ("work", "W1W2CL1L2")]:
            with self.subTest(profile=profile):
                self.render("dot_zshrc.tmpl", ".zshrc", profile)
                result = subprocess.check_output(
                    ["zsh", "-dic", 'print -r -- "$TRACE|$HISTFILE|$SAVEHIST"'],
                    env=self.env, text=True,
                )
                self.assertEqual(result.strip(), expected + "|/dev/null|0")

    def test_git_profile_then_local_include(self):
        for profile in ("home", "work"):
            folder = self.local / "profiles" / profile
            folder.mkdir(parents=True)
            (folder / "gitconfig").write_text(f"[init]\n defaultBranch = {profile}\n")

        for profile in ("home", "work"):
            with self.subTest(profile=profile):
                self.render("dot_gitconfig.tmpl", ".gitconfig", profile)
                command = ["git", "config", "--global", "--includes", "--get", "init.defaultBranch"]
                self.assertEqual(subprocess.check_output(command, env=self.env, text=True).strip(), profile)
                override = self.local / "gitconfig"
                override.write_text("[init]\n defaultBranch = custom\n")
                self.assertEqual(subprocess.check_output(command, env=self.env, text=True).strip(), "custom")
                override.unlink()

    def test_git_upgrade_deduplicates_an_existing_legacy_file(self):
        source = self.home / "source"
        profile = source / "dot_config/local/profiles/work"
        profile.mkdir(parents=True)
        self.local.mkdir(parents=True)
        legacy = self.local / "gitconfig"
        legacy.write_text("[remote \"origin\"]\n fetch = legacy\n")
        profile_file = profile / "gitconfig"
        profile_file.write_bytes(legacy.read_bytes())
        shutil.copy(SOURCE / "dot_gitconfig.tmpl", source / "dot_gitconfig.tmpl")
        config = self.home / "chezmoi.toml"
        config.write_text('[data]\nprofile = "work"\n')
        apply = [shutil.which("chezmoi"), "--source", source, "--destination", self.home,
                 "--config", config, "--persistent-state", self.home / "state", "apply"]
        read = ["git", "config", "--global", "--includes", "--get-all", "remote.origin.fetch"]

        for _ in range(2):
            subprocess.run(apply, env=self.env, check=True)
            self.assertEqual(subprocess.check_output(read, env=self.env, text=True), "legacy\n")
        profile_file.write_text("[remote \"origin\"]\n fetch = profile\n")
        subprocess.run(apply, env=self.env, check=True)
        self.assertEqual(subprocess.check_output(read, env=self.env, text=True), "profile\nlegacy\n")
