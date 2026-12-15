import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
DISPATCH = REPO_ROOT / "scripts" / "dispatch_addons.sh"
SKILL_RELATIVE_PATH = Path(
    ".gemini/config/skills/multi-model-adversarial-review/SKILL.md"
)


class OnlineReviewDispatchTests(unittest.TestCase):
    def run_dispatch(self, *arguments):
        return subprocess.run(
            [str(DISPATCH), *arguments],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def assert_success(self, result):
        self.assertEqual(
            result.returncode,
            0,
            f"Command failed.\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}",
        )

    def test_review_skill_is_not_deployed_without_opt_in(self):
        with tempfile.TemporaryDirectory() as temporary_home:
            result = self.run_dispatch(
                "--deploy",
                "--host",
                "all",
                "--home-dir",
                temporary_home,
            )
            self.assert_success(result)

            skill_path = Path(temporary_home) / SKILL_RELATIVE_PATH
            self.assertFalse(
                skill_path.exists(),
                f"Review skill was installed without opt-in: {skill_path}",
            )

    def test_opt_in_deploy_doctor_and_uninstall(self):
        with tempfile.TemporaryDirectory() as temporary_home:
            result = self.run_dispatch(
                "--deploy",
                "--host",
                "all",
                "--include-online-review",
                "--home-dir",
                temporary_home,
            )
            self.assert_success(result)

            skill_path = Path(temporary_home) / SKILL_RELATIVE_PATH
            self.assertTrue(skill_path.is_file(), f"Missing skill: {skill_path}")
            cline_skill_path = (
                Path(temporary_home)
                / ".cline/skills/multi-model-adversarial-review/SKILL.md"
            )
            self.assertFalse(
                cline_skill_path.exists(),
                f"Review skill was installed under Cline: {cline_skill_path}",
            )

            doctor_result = self.run_dispatch(
                "--doctor",
                "--host",
                "all",
                "--home-dir",
                temporary_home,
            )
            self.assert_success(doctor_result)
            self.assertIn("HEALTHY", doctor_result.stdout)

            uninstall_result = self.run_dispatch(
                "--uninstall",
                "--host",
                "all",
                "--home-dir",
                temporary_home,
            )
            self.assert_success(uninstall_result)
            self.assertFalse(
                skill_path.exists(),
                f"Uninstall did not remove the review skill: {skill_path}",
            )


if __name__ == "__main__":
    unittest.main()
