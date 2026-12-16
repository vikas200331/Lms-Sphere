import os
import tempfile
import unittest
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from lms.ide_integration.api.workspace import (
	create_workspace_folder,
	delete_workspace_entry,
	get_file_versions,
	list_workspace_tree,
	pull_for_vscode,
	read_workspace_file,
	rename_workspace_entry,
	restore_file_version,
	save_workspace_file,
	sync_from_vscode,
)
from lms.ide_integration.services.sync_service import resolve_safe_path


class TestTwoWayVSCodeSync(FrappeTestCase):
	def setUp(self):
		self.temp_dir = tempfile.mkdtemp(prefix="lms_ws_test_")
		ws_doc = frappe.get_doc(
			{
				"doctype": "IDE Workspace",
				"user": "Administrator",
				"course": "COURSE-PYTHON-101",
				"batch": "BATCH-001",
				"environment": "vscode",
				"status": "Active",
				"workspace_key": f"Administrator::COURSE-PYTHON-101::BATCH-001::{os.path.basename(self.temp_dir)}",
				"repo_path": self.temp_dir,
			}
		)
		ws_doc.flags.ignore_links = True
		ws_doc.insert(ignore_permissions=True)
		self.ws = ws_doc

	def tearDown(self):
		frappe.db.rollback()

	def test_path_traversal_blocked(self):
		with self.assertRaises(frappe.PermissionError):
			resolve_safe_path(self.temp_dir, "../etc/passwd")
		with self.assertRaises(frappe.PermissionError):
			resolve_safe_path(self.temp_dir, "src/../../secret.txt")

	def test_vscode_create_edit_folder_rename_delete_and_lms_sync(self):
		with patch(
			"lms.ide_integration.api.workspace.assert_workspace_access",
			return_value=(self.ws, "Administrator"),
		), patch("lms.ide_integration.services.sync_service.log_ide_audit"), patch(
			"lms.ide_integration.api.workspace.log_ide_audit"
		):
			# 1. Create file in VS Code -> appears in LMS
			res = sync_from_vscode(
				self.ws.name,
				[{"action": "create", "file_path": "main.py", "content": "print(1)"}],
			)
			self.assertEqual(res["applied"], 1)
			read_res = read_workspace_file(self.ws.name, "main.py")
			self.assertEqual(read_res["content"], "print(1)")

			# 2. Edit file in VS Code -> LMS shows updated version
			sync_from_vscode(
				self.ws.name,
				[
					{
						"action": "edit",
						"file_path": "main.py",
						"content": "print(2)",
						"base_hash": read_res["content_hash"],
					}
				],
			)
			self.assertEqual(read_workspace_file(self.ws.name, "main.py")["content"], "print(2)")

			# 3. Create folder in VS Code -> LMS displays it
			sync_from_vscode(self.ws.name, [{"action": "mkdir", "file_path": "src/utils"}])
			tree = list_workspace_tree(self.ws.name)
			paths = [f["file_path"] for f in tree["files"]]
			self.assertIn("src/utils", paths)

			# 4. Rename & Delete file
			rename_workspace_entry(self.ws.name, "main.py", "src/app.py", source="VS Code")
			self.assertTrue(os.path.isfile(os.path.join(self.temp_dir, "src/app.py")))
			delete_workspace_entry(self.ws.name, "src/app.py", source="VS Code")
			self.assertFalse(os.path.exists(os.path.join(self.temp_dir, "src/app.py")))

			# 5. Create file in LMS -> VS Code pulls it
			save_workspace_file(self.ws.name, "lms_note.md", "# Hello", source="LMS")
			pull = pull_for_vscode(self.ws.name, known_hashes={})
			pulled_paths = [u["file_path"] for u in pull["updates"]]
			self.assertIn("lms_note.md", pulled_paths)

			# 6. Conflict detection: stale base_hash does not overwrite silently
			conflict_res = save_workspace_file(
				self.ws.name,
				"lms_note.md",
				"# Conflicting edit",
				base_hash="stale_hash",
				source="LMS",
			)
			self.assertTrue(conflict_res["conflict"])
			self.assertEqual(read_workspace_file(self.ws.name, "lms_note.md")["content"], "# Hello")

			# 7. Version history & restore
			versions = get_file_versions(self.ws.name, "lms_note.md")
			self.assertGreaterEqual(len(versions), 1)
			restore_file_version(self.ws.name, "lms_note.md", versions[-1]["version"])
