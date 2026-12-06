import os
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / "backups/setup-kopia.sh"
OP = """#!/bin/sh
echo "$1" >> "$HOME/op-calls"
case "$1" in
    whoami)
        test "$OP_BIOMETRIC_UNLOCK_ENABLED" = false || { echo 'desktop probe' >&2; exit 1; }
        test "$OP_SESSION_demo" = fixture-token ;;
    signin)
        test "$FAIL_SIGNIN" != yes || exit 1
        test "$OP_BIOMETRIC_UNLOCK_ENABLED" != true || exit 1
        echo 'export OP_SESSION_demo="fixture-token"' ;;
    read)
        test "$OP_SESSION_demo" = fixture-token || exit 1
        printf 'fixture-value-%s\\n' "${2##*/}" ;;
    *) exit 2 ;;
esac
"""
SUDO = """#!/bin/sh
test -z "$OP_SESSION_demo" || { echo 'sudo inherited CLI session' >&2; exit 1; }
case "$1" in
    -v) exit 0 ;;
    /bin/bash) test "$3" = _enroll || exit 2
        cat > "$HOME/enrollment" ;;
    *) exit 2 ;;
esac
"""


@unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "macOS enrollment requires a non-root Documents owner")
class BackupEnrollmentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        (self.home / "Documents").mkdir()
        for name, script in (("op", OP), ("sudo", SUDO), ("kopia", "#!/bin/sh\nexit 2\n")):
            path = self.home / name
            path.write_text(script)
            path.chmod(0o755)
        self.enrollment = self.home / "enrollment"

    def install(self, **environment):
        result = subprocess.run([INSTALLER, "install"], input="", text=True, capture_output=True,
                                env={"HOME": str(self.home), "PATH": f"{self.home}:/usr/bin:/bin",
                                     **environment}, timeout=8)
        self.assertNotIn("fixture-", result.stdout + result.stderr)
        return result

    def test_signed_out_and_existing_cli_sessions(self):
        fields = ["access_key_id", "secret_access_key", "repository_password"]
        expected = b"".join(f"fixture-value-{field}\0".encode() for field in fields)
        for session in ("", "fixture-token"):
            with self.subTest(signed_in=bool(session)):
                calls = self.home / "op-calls"
                calls.write_text("")
                result = self.install(OP_SESSION_demo=session, OP_BIOMETRIC_UNLOCK_ENABLED="true")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls.read_text().splitlines().count("signin"), 0 if session else 1)
                self.assertEqual(self.enrollment.read_bytes(), expected)
                self.enrollment.unlink()

    def test_failed_signin_stops_enrollment(self):
        result = self.install(FAIL_SIGNIN="yes")
        self.assertNotEqual(result.returncode, 0)
        calls = (self.home / "op-calls").read_text().splitlines()
        self.assertIn("signin", calls)
        self.assertNotIn("read", calls)
        self.assertFalse(self.enrollment.exists())
