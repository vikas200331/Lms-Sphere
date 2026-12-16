import os
import subprocess
import tempfile
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.ide_integration.services.github_sync_service import (
	get_git_status_summary,
	push_workspace_to_github,
	validate_branch_name,
	validate_repo_name,
)


class TestGitHubWorkspaceSync(FrappeTestCase):
	def setUp(self):
		self.temp_dir = tempfile.mkdtemp(prefix="lms_gh_test_")
		subprocess.run(["git", "init"], cwd=self.temp_dir, check=True, capture_output=True)
		subprocess.run(["git", "config", "user.name", "Test"], cwd=self.temp_dir, check=True)
		subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.temp_dir, check=True)
		with open(os.path.join(self.temp_dir, "README.md"), "w") as fp:
			fp.write("# Demo\n")
		subprocess.run(["git", "add", "-A"], cwd=self.temp_dir, check=True)
		subprocess.run(["git", "commit", "-m", "init"], cwd=self.temp_dir, check=True, capture_output=True)

	def test_repo_and_branch_validation(self):
		self.assertEqual(validate_repo_name("owner/repo-1"), "owner/repo-1")
		with self.assertRaises(frappe.ValidationError):
			validate_repo_name("invalid repo; rm -rf /")
		self.assertEqual(validate_branch_name("feature/test-1"), "feature/test-1")
		with self.assertRaises(frappe.ValidationError):
			validate_branch_name("../bad")

	def test_git_status_summary_and_protected_branch_guard(self):
		summary = get_git_status_summary(self.temp_dir)
		self.assertTrue(summary["initialized"])
		self.assertEqual(len(summary["commits"]), 1)

		ws = frappe._dict(
			{
				"name": "WS-GH-001",
				"user": "student@example.com",
				"course": "COURSE-1",
				"batch": "BATCH-1",
				"environment": "vscode",
				"repo_path": self.temp_dir,
			}
		)
		with patch(
			"lms.ide_integration.services.github_sync_service.assert_workspace_access",
			return_value=(ws, "student@example.com"),
		), patch("lms.ide_integration.services.github_sync_service.check_github_access"), patch(
			"lms.ide_integration.services.github_sync_service.get_user_github_token",
			return_value=("ghp_dummy", "student"),
		), patch(
			"lms.ide_integration.services.github_sync_service.frappe.get_roles",
			return_value=["LMS Student"],
		):
			with self.assertRaises(frappe.PermissionError):
				push_workspace_to_github("WS-GH-001", "attempt push", branch="main")
