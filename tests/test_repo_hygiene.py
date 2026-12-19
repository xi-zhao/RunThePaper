from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts.check_repo_hygiene import (
    validate_codeowners,
    validate_issue_form,
    validate_json_and_docs,
)


class CodeownersValidationTests(unittest.TestCase):
    def test_valid_codeowners_passes(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / "scripts").mkdir()
            (root / "README.md").write_text("# hi\n", encoding="utf-8")
            (root / ".github" / "CODEOWNERS").write_text(
                "* @xi-zhao\n/scripts/ @xi-zhao\n/README.md @xi-zhao\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            validate_codeowners(root, errors)
            self.assertEqual([], errors)

    def test_missing_path_and_invalid_owner_are_rejected(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".github").mkdir()
            (root / ".github" / "CODEOWNERS").write_text(
                "/does-not-exist/ @xi-zhao\n* not-a-handle\n",
                encoding="utf-8",
            )
            errors: list[str] = []
            validate_codeowners(root, errors)
            self.assertEqual(2, len(errors))
            self.assertTrue(any("does not exist" in e for e in errors))
            self.assertTrue(any("invalid owner handle" in e for e in errors))


class IssueFormValidationTests(unittest.TestCase):
    def test_duplicate_field_ids_are_rejected(self) -> None:
        errors: list[str] = []
        path = Path(__file__).resolve().parents[1] / ".github/ISSUE_TEMPLATE/sample.yml"
        validate_issue_form(
            path,
            {
                "name": "Sample",
                "description": "Sample form",
                "body": [
                    {"type": "input", "id": "dup", "attributes": {"label": "First"}},
                    {"type": "textarea", "id": "dup", "attributes": {"label": "Second"}},
                ],
            },
            errors,
        )
        self.assertTrue(any("duplicate field id" in e for e in errors))

    def test_config_requires_boolean_blank_issues_enabled(self) -> None:
        errors: list[str] = []
        path = Path(__file__).resolve().parents[1] / ".github/ISSUE_TEMPLATE/config.yml"
        validate_issue_form(path, {"blank_issues_enabled": "no"}, errors)
        self.assertTrue(any("blank_issues_enabled" in e for e in errors))


class HygieneScanTests(unittest.TestCase):
    def _seed_minimal_repo(self, root: Path, *, init_git: bool) -> None:
        (root / ".github").mkdir()
        (root / ".github" / "PULL_REQUEST_TEMPLATE.md").write_text(
            "## Summary\n", encoding="utf-8"
        )
        (root / ".gitignore").write_text(".venv/\n", encoding="utf-8")
        (root / "README.md").write_text("# RunThePaper\n", encoding="utf-8")
        if init_git:
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(
                ["git", "add", ".gitignore", ".github/PULL_REQUEST_TEMPLATE.md", "README.md"],
                cwd=root,
                check=True,
            )

    def test_ignored_venv_symlinks_do_not_fail_git_repo_scan(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root, init_git=True)
            venv_bin = root / ".venv" / "bin"
            venv_bin.mkdir(parents=True)
            (venv_bin / "python").symlink_to(root / "README.md")

            errors: list[str] = []
            validate_json_and_docs(root, errors)
            self.assertEqual([], errors)

    def test_ignored_venv_symlinks_do_not_fail_non_git_fallback_scan(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root, init_git=False)
            venv_bin = root / ".venv" / "bin"
            venv_bin.mkdir(parents=True)
            (venv_bin / "python").symlink_to(root / "README.md")

            errors: list[str] = []
            validate_json_and_docs(root, errors)
            self.assertEqual([], errors)

    def test_unignored_and_force_tracked_symlinks_are_rejected(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root, init_git=True)
            (root / "bad_link").symlink_to(root / "README.md")
            venv_bin = root / ".venv" / "bin"
            venv_bin.mkdir(parents=True)
            forced_link = venv_bin / "tracked_link"
            forced_link.symlink_to(root / "README.md")
            subprocess.run(
                ["git", "add", "-f", ".venv/bin/tracked_link"], cwd=root, check=True
            )

            errors: list[str] = []
            validate_json_and_docs(root, errors)
            self.assertTrue(any("symlink is not allowed: bad_link" in e for e in errors))
            self.assertTrue(
                any("symlink is not allowed: .venv/bin/tracked_link" in e for e in errors)
            )

    def test_unignored_secret_is_rejected_while_ignored_venv_is_skipped(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_minimal_repo(root, init_git=True)
            venv_file = root / ".venv" / "ignored.txt"
            venv_file.parent.mkdir(parents=True)
            token = "ghp_" + "A" * 24
            venv_file.write_text(token + "\n", encoding="utf-8")

            errors: list[str] = []
            validate_json_and_docs(root, errors)
            self.assertEqual([], errors)

            (root / "leaked.txt").write_text(token + "\n", encoding="utf-8")
            validate_json_and_docs(root, errors)
            self.assertTrue(any("possible GitHub token in leaked.txt" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
