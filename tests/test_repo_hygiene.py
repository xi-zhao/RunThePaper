from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.check_repo_hygiene import (
    validate_codeowners,
    validate_issue_form,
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


if __name__ == "__main__":
    unittest.main()
