import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
DISPATCHER = REPO_ROOT / "scripts" / "dispatch_addons.sh"

PROTECTED_RELATIVE_PATHS = (
    ".cline/rules/bmad-v5-router.md",
    ".gemini/config/plugins/bmad-suite/marker",
    ".config/veryfd-local-subagents/config.json",
    ".cline/data/settings/cline_mcp_settings.json",
    ".local/share/bmad-solo/marker",
)


class DispatchAddonsLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.base = Path(self.temporary_directory.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.source = self.base / "source"
        self._create_source_tree()

    def _create_source_tree(self) -> None:
        files = {
            "runner.py": b"#!/usr/bin/env python3\nprint('runner fixture')\n",
            "hosts/cline/bridge.py": b"#!/usr/bin/env python3\nprint('bridge fixture')\n",
            "README.md": b"# fixture addon\n",
            "hosts/cline/SKILL.md": b"# Cline fixture skill\n",
            "hosts/gemini/SKILL.md": b"# Gemini fixture skill\n",
        }
        for relative, contents in files.items():
            target = self.source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(contents)

    def _run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        command = [
            sys.executable,
            str(DISPATCHER),
            "--home-dir",
            str(self.home),
            "--source-dir",
            str(self.source),
            *arguments,
        ]
        environment = os.environ.copy()
        environment["HOME"] = str(self.home)
        return subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            env=environment,
        )

    def _write_protected_files(self) -> dict[Path, bytes]:
        expected: dict[Path, bytes] = {}
        for index, relative in enumerate(PROTECTED_RELATIVE_PATHS):
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            contents = f"third-party sentinel {index}\n".encode("utf-8")
            path.write_bytes(contents)
            expected[path] = contents
        return expected

    def _assert_protected_files_unchanged(
        self, expected: dict[Path, bytes]
    ) -> None:
        for path, contents in expected.items():
            self.assertTrue(path.is_file(), str(path))
            self.assertEqual(path.read_bytes(), contents, str(path))

    def test_doctor_reports_uninstalled_home(self) -> None:
        result = self._run("--doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("UNINSTALLED (exit_code=0)", result.stdout)

    def test_deploy_both_hosts_and_preserve_third_party_files(self) -> None:
        protected = self._write_protected_files()

        deployed = self._run("--deploy", "--host", "cline,gemini")
        self.assertEqual(deployed.returncode, 0, deployed.stdout + deployed.stderr)

        core = self.home / ".local/share/veryfd-local-subagents"
        expected_files = (
            core / "runner.py",
            core / "hosts/cline/bridge.py",
            core / "README.md",
            self.home / ".cline/skills/veryfd-local-subagents/SKILL.md",
            self.home / ".gemini/config/skills/veryfd-local-subagents/SKILL.md",
        )
        for path in expected_files:
            self.assertTrue(path.is_file(), str(path))

        self.assertEqual(
            stat.S_IMODE((core / "runner.py").stat().st_mode),
            0o755,
        )
        self.assertEqual(
            stat.S_IMODE((core / "hosts/cline/bridge.py").stat().st_mode),
            0o755,
        )
        self.assertEqual(stat.S_IMODE((core / "README.md").stat().st_mode), 0o644)
        self.assertEqual(
            stat.S_IMODE(
                (self.home / ".cline/skills/veryfd-local-subagents/SKILL.md")
                .stat()
                .st_mode
            ),
            0o644,
        )
        self.assertEqual(
            stat.S_IMODE(
                (self.home / ".gemini/config/skills/veryfd-local-subagents/SKILL.md")
                .stat()
                .st_mode
            ),
            0o644,
        )

        manifest = json.loads((core / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["installed_hosts"], ["cline", "gemini"])
        self.assertEqual(
            set(manifest["files"]),
            {
                ".local/share/veryfd-local-subagents/runner.py",
                ".local/share/veryfd-local-subagents/hosts/cline/bridge.py",
                ".local/share/veryfd-local-subagents/README.md",
                ".cline/skills/veryfd-local-subagents/SKILL.md",
                ".gemini/config/skills/veryfd-local-subagents/SKILL.md",
            },
        )
        self.assertEqual(
            stat.S_IMODE((core / "manifest.json").stat().st_mode),
            0o600,
        )

        doctor = self._run("--doctor", "--host", "cline,gemini")
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
        self.assertIn("HEALTHY (exit_code=0)", doctor.stdout)
        self._assert_protected_files_unchanged(protected)

    def test_modified_skill_is_protected_unless_force_is_used(self) -> None:
        protected = self._write_protected_files()

        deployed = self._run("--deploy", "--host", "cline,gemini")
        self.assertEqual(deployed.returncode, 0, deployed.stdout + deployed.stderr)

        cline_skill = (
            self.home / ".cline/skills/veryfd-local-subagents/SKILL.md"
        )
        cline_skill.write_bytes(b"externally modified skill\n")

        doctor = self._run("--doctor")
        self.assertEqual(doctor.returncode, 1, doctor.stdout + doctor.stderr)
        self.assertIn("BROKEN (exit_code=1)", doctor.stdout)
        self.assertIn("MODIFIED:", doctor.stdout)

        refused = self._run("--uninstall")
        self.assertNotEqual(refused.returncode, 0)
        self.assertTrue(cline_skill.exists())

        forced = self._run("--uninstall", "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
        self.assertFalse(cline_skill.exists())
        self.assertTrue(
            (
                self.home
                / ".gemini/config/skills/veryfd-local-subagents/SKILL.md"
            ).is_file()
        )
        self._assert_protected_files_unchanged(protected)

        remaining_doctor = self._run("--doctor", "--host", "gemini")
        self.assertEqual(
            remaining_doctor.returncode,
            0,
            remaining_doctor.stdout + remaining_doctor.stderr,
        )
        self.assertIn("HEALTHY (exit_code=0)", remaining_doctor.stdout)

    def test_clean_uninstall_removes_all_managed_files_and_manifest(self) -> None:
        deployed = self._run("--deploy")
        self.assertEqual(deployed.returncode, 0, deployed.stdout + deployed.stderr)

        core = self.home / ".local/share/veryfd-local-subagents"
        managed_paths = (
            core / "runner.py",
            core / "hosts/cline/bridge.py",
            core / "README.md",
            self.home / ".cline/skills/veryfd-local-subagents/SKILL.md",
            core / "manifest.json",
        )
        for path in managed_paths:
            self.assertTrue(path.is_file(), str(path))

        removed = self._run("--uninstall")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        for path in managed_paths:
            self.assertFalse(path.exists(), str(path))

        doctor = self._run("--doctor")
        self.assertEqual(doctor.returncode, 0, doctor.stdout + doctor.stderr)
        self.assertIn("UNINSTALLED (exit_code=0)", doctor.stdout)


if __name__ == "__main__":
    unittest.main()
