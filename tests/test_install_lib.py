"""scripts/install-lib.sh, offline: writes MCP user units with @REPO@ filled."""
import pathlib
import re
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
LIB = REPO / "scripts/install-lib.sh"

UNITS = [("systemd/ft-aicursor.service", "frametop-aicursor.service"),
         ("systemd/ft-space3d.service", "frametop-space3d.service"),
         ("systemd/ft-mcp.service", "frametop-mcp.service")]
USERS = ["install.sh"]

STUB = '#!/bin/sh\nprintf "%s %s\\n" "$(basename "$0")" "$*" >>"$STUB_LOG"\n'
REFUSE = '#!/bin/sh\necho "$(basename "$0") is not for tests" >&2\nexit 99\n'


class InstallLib(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        self.home, self.bin, self.log = root / "home", root / "bin", root / "stub.log"
        self.home.mkdir()
        self.bin.mkdir()
        for name, text in (("systemctl", STUB), ("ssh", REFUSE), ("sudo", REFUSE)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def bash(self, script, **env):
        full = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin",
                "REPO_ROOT": str(REPO), "STUB_LOG": str(self.log), **env}
        return subprocess.run(
            ["bash", "-c", f'set -euo pipefail; . "$1/scripts/install-lib.sh"; {script}',
             "bash", str(REPO)],
            env=full, capture_output=True, text=True, timeout=60,
            stdin=subprocess.DEVNULL)

    def expected(self, template):
        return (REPO / template).read_text().replace("@REPO@", str(REPO))

    def install_all(self, **env):
        calls = [f'install_unit "$1/{t}"' + (f" {n}" if n else "") for t, n in UNITS]
        r = self.bash("; ".join(calls), **env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def check(self, units):
        for template, name in UNITS:
            with self.subTest(template=template):
                got = (units / (name or pathlib.Path(template).name)).read_text()
                self.assertEqual(got, self.expected(template))
                self.assertNotIn("@REPO@", got)
                self.assertNotIn("scripts/in-box", got)
                self.assertNotIn("/mcp/", got)
        self.assertEqual(sorted(p.name for p in units.iterdir()),
                         sorted(n or pathlib.Path(t).name for t, n in UNITS))

    def test_into_the_home(self):
        self.install_all()
        self.check(self.home / ".config/systemd/user")
        self.assertFalse(self.log.exists(), "writing a unit runs nothing else")

    def test_into_a_prefix(self):
        units = self.root / "prefix/units"
        self.install_all(FT_TEST_UNIT_DIR=str(units))
        self.check(units)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_enable_units(self):
        r = self.bash("enable_units frametop-mcp.service; echo; enable_units --quiet a.service")
        self.assertEqual(r.stdout.splitlines(), [
            "systemctl --user daemon-reload; systemctl --user enable frametop-mcp.service",
            "systemctl --user daemon-reload; systemctl --user enable --quiet a.service"])
        r = self.bash('bash -c "$(enable_units frametop-mcp.service)"')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log.read_text().splitlines(),
                         ["systemctl --user daemon-reload", "systemctl --user enable frametop-mcp.service"])

    def test_run_instead_of_sourced(self):
        r = subprocess.run(["bash", str(LIB)], capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2)
        self.assertIn("sourced", r.stderr)

    def test_no_copies_left(self):
        copy = re.compile(r"cat > [^\n\"]*(systemd/user|share/applications|\$apps|\$entry)")
        for rel in USERS:
            with self.subTest(rel):
                text = (REPO / rel).read_text()
                self.assertIn('. "$root/scripts/install-lib.sh"', text)
                self.assertIsNone(copy.search(text))
                self.assertNotIn("systemctl --user daemon-reload; systemctl --user enable", text)


if __name__ == "__main__":
    unittest.main()
