"""Exercise the migration against native chezmoi/age and a disposable Bitwarden fixture."""
import base64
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


def attachment(name, content, index):
    return {"id": str(index), "fileName": name, "bytes": base64.b64encode(content).decode()}


def fake_bw(args):
    vault = Path(os.environ["TEST_VAULT"])
    items = json.loads(vault.read_text())
    if args == ["sync"]:
        return
    if args[:2] == ["list", "items"]:
        print(json.dumps([item for item in items if args[-1] in item["name"]]))
        return
    if args[:2] == ["create", "item"]:
        item = json.loads(base64.b64decode(args[2]))
        item.update(id=str(len(items)), attachments=[])
        items.append(item)
    else:
        item_id = args[2] if args[:2] == ["get", "item"] else args[args.index("--itemid") + 1]
        item = next(i for i in items if i["id"] == item_id)
        if args[:2] == ["get", "attachment"]:
            record = next(a for a in item["attachments"] if a["id"] == args[2])
            if record["fileName"] == os.environ.get("TEST_FAIL_ATTACHMENT"):
                sys.exit(12)
            Path(args[args.index("--output") + 1]).write_bytes(base64.b64decode(record["bytes"]))
            return
        if args[:2] == ["create", "attachment"]:
            src = Path(args[args.index("--file") + 1])
            item["attachments"].append(attachment(src.name, src.read_bytes(), len(item["attachments"])))
        elif args[:2] != ["get", "item"]:
            raise ValueError(f"Unknown fake vault operation {args[:2]}")
    vault.write_text(json.dumps(items))
    print(json.dumps(item))


@unittest.skipUnless(CHEZMOI and sys.platform == "darwin", "requires native chezmoi on macOS")
class ProfileVaultTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name).resolve()
        self.repo = self.temp / "repo"
        self.repo.mkdir()
        (self.repo / "tools").mkdir()
        shutil.copy(ROOT / "tools/profile-vault", self.repo / "tools/profile-vault")
        shutil.copy(ROOT / ".chezmoiroot", self.repo)
        (self.repo / "home").mkdir()
        for name in (".chezmoiignore", ".chezmoi.toml.tmpl"):
            shutil.copy(ROOT / "home" / name, self.repo / "home")
        for profile in ("home", "work"):
            rel = Path("home/dot_config/private_local/private_profiles") / f"private_{profile}"
            (self.repo / rel).mkdir(parents=True)
            shutil.copy(ROOT / rel / ".chezmoiignore", self.repo / rel)
        self.vault = self.temp / "vault.json"
        self.vault.write_text("[]")
        bindir = self.temp / "bin"
        bindir.mkdir()
        (bindir / "chezmoi").symlink_to(CHEZMOI)
        bw = bindir / "bw"
        bw.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(__file__)} --fake-bw \"$@\"\n")
        bw.chmod(0o755)
        self.env = {"PATH": f"{bindir}:/usr/bin:/bin", "BW_SESSION": "fixture",
                    "TEST_VAULT": str(self.vault), "TMPDIR": str(self.temp)}
        self.initialize("home")

    def initialize(self, profile, machine=None):
        self.home = self.temp / (machine or profile)
        self.home.mkdir()
        self.env["HOME"] = str(self.home)
        self.profile = profile
        self.local = self.home / ".config/local"
        self.target = self.local / "profiles" / profile
        self.key = self.home / ".config/chezmoi/keys" / f"{profile}.txt"
        result = self.command(["chezmoi", "--source", self.repo, "init", "--promptChoice", f"Profile={profile}"])
        self.assertEqual(result.returncode, 0, result.stderr)

    def put_note(self, name, files):
        items = json.loads(self.vault.read_text())
        items.append({"id": str(len(items)), "name": name, "attachments":
                      [attachment(name, content, idx) for idx, (name, content) in enumerate(files)]})
        self.vault.write_text(json.dumps(items))

    def command(self, args):
        return subprocess.run(args, cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=20)

    def helper(self, action):
        return self.command([self.repo / "tools/profile-vault", action])

    def encrypted(self):
        return sorted((self.repo / "home/dot_config/private_local/private_profiles").rglob("*.age"))

    def test_round_trip_retry_and_fresh_restore(self):
        files = [("one space.bin", b"fixture marker\x00\xff\n"), ("empty", b"")]
        self.put_note("_chezmoi_home", files)
        self.local.mkdir(parents=True)
        for name, data in files:
            (self.local / name).write_bytes(data)
        result = self.helper("migrate")
        self.assertEqual(result.returncode, 0, result.stderr)
        first = {p: p.read_bytes() for p in self.encrypted()}
        self.assertEqual(len(first), 2)
        for name, data in files:
            self.assertEqual((self.local / name).read_bytes(), data)
            self.assertEqual((self.target / name).read_bytes(), data)
            self.assertEqual(stat.S_IMODE((self.target / name).stat().st_mode), 0o600)
        self.assertTrue(all(b"fixture marker" not in data for data in first.values()))
        self.assertEqual(self.helper("migrate").returncode, 0)
        self.assertEqual(first, {p: p.read_bytes() for p in self.encrypted()})
        original_key = self.key.read_bytes()
        self.initialize("home", "replacement")
        restored = self.helper("restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(self.key.read_bytes(), original_key)
        self.assertEqual(stat.S_IMODE(self.key.stat().st_mode), 0o600)
        restored = self.command(["chezmoi", "--source", self.repo, "apply"])
        self.assertEqual(restored.returncode, 0, restored.stderr)
        for name, data in files:
            self.assertEqual((self.target / name).read_bytes(), data)

    def test_work_and_home_are_isolated(self):
        for profile in ("home", "work"):
            self.put_note(f"_chezmoi_{profile}", [("shared", profile.encode())])
        self.assertEqual(self.helper("migrate").returncode, 0)
        home_key = self.key.read_bytes()
        self.initialize("work")
        result = self.helper("migrate")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.key.read_bytes(), home_key)
        managed = self.command(["chezmoi", "--source", self.repo, "managed"])
        self.assertEqual(managed.returncode, 0, managed.stderr)
        self.assertIn(b"profiles/work/shared", managed.stdout)
        self.assertNotIn(b"profiles/home", managed.stdout)
        self.initialize("work", "replacement-work")
        restored = self.helper("restore")
        self.assertEqual(restored.returncode, 0, restored.stderr)
        restored = self.command(["chezmoi", "--source", self.repo, "apply"])
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual((self.target / "shared").read_bytes(), b"work")
        self.assertFalse((self.local / "profiles/home").exists())

    def test_existing_destination_or_legacy_conflict_preserves_both(self):
        self.put_note("_chezmoi_home", [("first", b"vault first"), ("last", b"vault last")])
        self.target.mkdir(parents=True)
        for conflict in (self.local / "last", self.target / "last"):
            with self.subTest(path=conflict):
                conflict.write_bytes(b"existing")
                self.assertNotEqual(self.helper("migrate").returncode, 0)
                self.assertEqual(conflict.read_bytes(), b"existing")
                self.assertFalse((self.target / "first").exists())
                self.assertEqual(self.encrypted(), [])
                conflict.unlink()

    def test_duplicate_names_and_note_are_rejected(self):
        for names in (["dupe", "DUPE"], ["../outside"], ["é", "e\u0301"]):
            with self.subTest(names=names):
                self.vault.write_text("[]")
                self.put_note("_chezmoi_home", [(name, b"content") for name in names])
                self.assertNotEqual(self.helper("migrate").returncode, 0)
                self.assertFalse((self.local / "outside").exists())
                self.assertEqual(self.encrypted(), [])
        self.vault.write_text("[]")
        self.put_note("_chezmoi_home", [])
        self.put_note("_chezmoi_home", [])
        self.assertNotEqual(self.helper("migrate").returncode, 0)

    def test_source_conflict_preserves_ciphertext(self):
        self.put_note("_chezmoi_home", [("shared", b"first")])
        self.assertEqual(self.helper("migrate").returncode, 0)
        source, = self.encrypted()
        ciphertext = source.read_bytes()
        (self.target / "shared").unlink()
        items = json.loads(self.vault.read_text())
        items[0]["attachments"][0] = attachment("shared", b"changed", 0)
        self.vault.write_text(json.dumps(items))
        self.assertNotEqual(self.helper("migrate").returncode, 0)
        self.assertEqual(source.read_bytes(), ciphertext)
        self.assertFalse((self.target / "shared").exists())

    def test_case_collision_preserves_existing_source(self):
        self.put_note("_chezmoi_home", [("Readme", b"original")])
        self.assertEqual(self.helper("migrate").returncode, 0)
        source, = self.encrypted()
        ciphertext = source.read_bytes()
        (self.target / "Readme").unlink()
        notes = json.loads(self.vault.read_text())
        notes[0]["attachments"][0] = attachment("README", b"changed", 0)
        self.vault.write_text(json.dumps(notes))
        self.assertNotEqual(self.helper("migrate").returncode, 0)
        self.assertEqual(source.read_bytes(), ciphertext)
        self.assertFalse((self.target / "README").exists())

    def test_wrong_recipient_configuration_stops_before_backup_or_add(self):
        self.put_note("_chezmoi_home", [("shared", b"fixture")])
        config = self.home / ".config/chezmoi/chezmoi.toml"
        config.write_text(config.read_text().replace("home.txt.pub", "other.txt.pub"))
        self.assertNotEqual(self.helper("migrate").returncode, 0)
        self.assertFalse(self.key.exists())
        self.assertEqual(self.encrypted(), [])
        self.assertEqual([i["name"] for i in json.loads(self.vault.read_text())], ["_chezmoi_home"])

    def test_restore_with_empty_or_duplicate_backup_rejects_before_writing(self):
        self.assertNotEqual(self.helper("restore").returncode, 0)
        self.assertEqual(json.loads(self.vault.read_text()), [])
        self.put_note("_chezmoi_age_home", [])
        self.assertNotEqual(self.helper("restore").returncode, 0)
        items = json.loads(self.vault.read_text())
        key = self.command(["chezmoi", "age-keygen"]).stdout
        items[0]["attachments"] = [attachment("home.txt", key, i) for i in range(2)]
        self.vault.write_text(json.dumps(items))
        self.assertNotEqual(self.helper("restore").returncode, 0)
        self.assertFalse(self.key.exists())

    def test_restore_preserves_conflicting_public_key(self):
        key = self.command(["chezmoi", "age-keygen"]).stdout
        self.put_note("_chezmoi_age_home", [("home.txt", key)])
        self.key.parent.mkdir()
        public = self.key.with_suffix(".txt.pub")
        public.write_text("existing recipient")
        self.assertNotEqual(self.helper("restore").returncode, 0)
        self.assertFalse(self.key.exists())
        self.assertEqual(public.read_text(), "existing recipient")

    def test_replacement_refuses_incorrect_identity_before_install_or_backup(self):
        self.put_note("_chezmoi_home", [("shared", b"original")])
        self.assertEqual(self.helper("migrate").returncode, 0)
        self.initialize("home", "replacement")
        wrong = self.command(["chezmoi", "age-keygen"])
        self.assertEqual(wrong.returncode, 0, wrong.stderr)
        notes = json.loads(self.vault.read_text())
        backup = next(i for i in notes if i["name"] == "_chezmoi_age_home")
        backup["attachments"] = [attachment("home.txt", wrong.stdout, 0)]
        self.vault.write_text(json.dumps(notes))
        self.assertNotEqual(self.helper("restore").returncode, 0)
        self.assertFalse(self.key.exists())
        self.assertFalse(self.key.with_suffix(".txt.pub").exists())

        backup["attachments"] = []
        self.vault.write_text(json.dumps(notes))
        self.key.write_bytes(wrong.stdout)
        self.assertNotEqual(self.helper("migrate").returncode, 0)
        stored = next(i for i in json.loads(self.vault.read_text()) if i["name"] == backup["name"])
        self.assertEqual(stored["attachments"], [])

    def test_failed_download_can_retry_without_rotating_key(self):
        self.put_note("_chezmoi_home", [("one", b"one"), ("two", b"two")])
        self.env["TEST_FAIL_ATTACHMENT"] = "two"
        self.assertNotEqual(self.helper("migrate").returncode, 0)
        backup = self.key.read_bytes()
        self.assertEqual(self.encrypted(), [])
        self.assertFalse((self.target / "one").exists())
        del self.env["TEST_FAIL_ATTACHMENT"]
        self.assertEqual(self.helper("migrate").returncode, 0)
        self.assertEqual(self.key.read_bytes(), backup)
        self.assertEqual(len(self.encrypted()), 2)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--fake-bw"]:
        fake_bw(sys.argv[2:])
    else:
        unittest.main()
