from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.lms.github_api import create_github_repository


class TestGitHubCreateRepo(FrappeTestCase):
	def test_invalid_repo_name_rejected(self):
		with patch("lms.lms.github_api.check_github_access"):
			with self.assertRaises(frappe.ValidationError):
				create_github_repository(name="bad repo name!")

	def test_create_public_and_private_repo_and_assignment(self):
		mock_conn = MagicMock()
		mock_conn.get_password.return_value = "gho_test_token"

		mock_res = MagicMock()
		mock_res.status_code = 201
		mock_res.json.return_value = {
			"id": 12345,
			"name": "demo-repo",
			"full_name": "student/demo-repo",
			"html_url": "https://github.com/student/demo-repo",
			"clone_url": "https://github.com/student/demo-repo.git",
			"private": True,
			"default_branch": "main",
			"owner": {"login": "student"},
		}

		with patch("lms.lms.github_api.check_github_access"), patch(
			"lms.lms.github_api.frappe.db.get_value", return_value="CONN-001"
		), patch("lms.lms.github_api.frappe.get_doc", return_value=mock_conn), patch(
			"lms.lms.github_api.frappe.db.exists", return_value=False
		), patch("requests.post", return_value=mock_res):
			res = create_github_repository(
				name="demo-repo",
				description="Test",
				visibility="private",
				assign_to="course",
				course="COURSE-1",
			)
			self.assertEqual(res["full_name"], "student/demo-repo")
			self.assertTrue(res["private"])
			self.assertEqual(res["course"], "COURSE-1")
			self.assertIsNone(res["batch"])
