import json
import os
import shutil

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.ide_integration.services.sync_service import (
	assert_workspace_access,
	compute_sha256,
	discover_and_reconcile,
	resolve_safe_path,
	save_file_with_conflict_check,
)
from lms.ide_integration.services.workspace_service import log_ide_audit


@frappe.whitelist()
def get_workspace(workspace_name: str, session_token: str | None = None) -> dict:
	"""Return workspace details only to the owner or authorized staff."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	return doc.as_dict()


@frappe.whitelist()
def list_workspace_tree(workspace_name: str, session_token: str | None = None) -> dict:
	"""Reconcile the workspace filesystem and return the file tree."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	files = discover_and_reconcile(doc, source="LMS")
	return {
		"workspace": doc.name,
		"last_synced_at": doc.last_synced_at,
		"files": files,
	}


@frappe.whitelist()
def read_workspace_file(workspace_name: str, file_path: str, session_token: str | None = None) -> dict:
	"""Read a text file from the workspace filesystem."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, file_path)
	if not os.path.isfile(target):
		frappe.throw(_("File not found: {0}").format(clean_rel), frappe.DoesNotExistError)

	with open(target, "r", encoding="utf-8", errors="replace") as fp:
		content = fp.read()

	return {
		"file_path": clean_rel,
		"content": content,
		"content_hash": compute_sha256(content),
	}


@frappe.whitelist()
def save_workspace_file(
	workspace_name: str,
	file_path: str,
	content: str,
	base_hash: str | None = None,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Save a file to the workspace with conflict detection."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	return save_file_with_conflict_check(
		doc,
		rel_path=file_path,
		content=content,
		base_hash=base_hash,
		source=source,
		user=user,
	)


@frappe.whitelist()
def create_workspace_folder(
	workspace_name: str,
	folder_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Create a directory inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, folder_path)
	os.makedirs(target, exist_ok=True)
	discover_and_reconcile(doc, source=source)
	log_ide_audit(
		"Workspace Folder Created",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details={"folder_path": clean_rel, "source": source},
	)
	return {"created": True, "folder_path": clean_rel}


@frappe.whitelist()
def rename_workspace_entry(
	workspace_name: str,
	old_path: str,
	new_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Rename or move a file or folder inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_old, src_target = resolve_safe_path(doc.repo_path, old_path)
	clean_new, dst_target = resolve_safe_path(doc.repo_path, new_path)

	if not os.path.exists(src_target):
		frappe.throw(_("Source path not found: {0}").format(clean_old), frappe.DoesNotExistError)

	os.makedirs(os.path.dirname(dst_target), exist_ok=True)
	shutil.move(src_target, dst_target)
	discover_and_reconcile(doc, source=source)
	log_ide_audit(
		"Workspace Entry Renamed",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details=json.dumps({"old_path": clean_old, "new_path": clean_new, "source": source}),
	)
	return {"renamed": True, "old_path": clean_old, "new_path": clean_new}


@frappe.whitelist()
def delete_workspace_entry(
	workspace_name: str,
	file_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Delete a file or folder inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, file_path)

	if os.path.isdir(target):
		shutil.rmtree(target)
	elif os.path.isfile(target):
		os.remove(target)
	else:
		frappe.throw(_("Path not found: {0}").format(clean_rel), frappe.DoesNotExistError)

	discover_and_reconcile(doc, source=source)
	log_ide_audit(
		"Workspace Entry Deleted",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details={"file_path": clean_rel, "source": source},
	)
	return {"deleted": True, "file_path": clean_rel}


@frappe.whitelist()
def sync_from_vscode(
	workspace_name: str,
	events: str | list[dict],
	session_token: str | None = None,
) -> dict:
	"""Apply incremental file-system events from VS Code to the authoritative workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	if isinstance(events, str):
		events = json.loads(events)

	applied = 0
	conflicts = []
	for ev in events or []:
		action = ev.get("action")
		file_path = ev.get("file_path")
		if not file_path:
			continue

		if action in ("create", "edit", "save"):
			res = save_file_with_conflict_check(
				doc,
				rel_path=file_path,
				content=ev.get("content", ""),
				base_hash=ev.get("base_hash"),
				source="VS Code",
				user=user,
			)
			if res.get("conflict"):
				conflicts.append(res)
			else:
				applied += 1
		elif action == "mkdir":
			_clean, target = resolve_safe_path(doc.repo_path, file_path)
			os.makedirs(target, exist_ok=True)
			applied += 1
		elif action == "delete":
			_clean, target = resolve_safe_path(doc.repo_path, file_path)
			if os.path.isdir(target):
				shutil.rmtree(target)
			elif os.path.isfile(target):
				os.remove(target)
			applied += 1
		elif action == "rename" and ev.get("new_path"):
			_old, src_target = resolve_safe_path(doc.repo_path, file_path)
			_new, dst_target = resolve_safe_path(doc.repo_path, ev["new_path"])
			if os.path.exists(src_target):
				os.makedirs(os.path.dirname(dst_target), exist_ok=True)
				shutil.move(src_target, dst_target)
				applied += 1

	discover_and_reconcile(doc, source="VS Code")
	doc.db_set("last_synced_at", now_datetime(), update_modified=False)
	return {"applied": applied, "conflicts": conflicts}


@frappe.whitelist()
def pull_for_vscode(
	workspace_name: str,
	known_hashes: str | dict | None = None,
	session_token: str | None = None,
) -> dict:
	"""Return only files whose content_hash differs from VS Code's known_hashes."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	if isinstance(known_hashes, str):
		known_hashes = json.loads(known_hashes)
	known_hashes = known_hashes or {}

	files = discover_and_reconcile(doc, source="LMS")
	updates = []
	for f in files:
		if f.get("is_folder") or f.get("sync_status") == "Deleted":
			continue
		rel = f["file_path"]
		if known_hashes.get(rel) == f.get("content_hash"):
			continue
		_clean, target = resolve_safe_path(doc.repo_path, rel)
		if os.path.isfile(target) and os.path.getsize(target) <= 512 * 1024:
			with open(target, "r", encoding="utf-8", errors="replace") as fp:
				content = fp.read()
			updates.append(
				{
					"file_path": rel,
					"content": content,
					"content_hash": f.get("content_hash"),
				}
			)

	return {"updates": updates, "last_synced_at": doc.last_synced_at}


@frappe.whitelist()
def get_file_versions(
	workspace_name: str,
	file_path: str,
	session_token: str | None = None,
) -> list[dict]:
	"""Return version history for a file in the workspace."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, _target = resolve_safe_path(doc.repo_path, file_path)
	return frappe.get_all(
		"IDE Workspace File Version",
		filters={"workspace": doc.name, "file_path": clean_rel},
		fields=["name", "version", "content_hash", "source", "owner", "creation"],
		order_by="version desc",
	)


@frappe.whitelist()
def restore_file_version(
	workspace_name: str,
	file_path: str,
	version: int,
	session_token: str | None = None,
) -> dict:
	"""Restore a previous version of a file in the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, _target = resolve_safe_path(doc.repo_path, file_path)
	ver_doc = frappe.get_doc(
		"IDE Workspace File Version",
		{"workspace": doc.name, "file_path": clean_rel, "version": int(version)},
	)
	content = getattr(ver_doc, "content_snapshot", None) or getattr(ver_doc, "content", None) or ""
	res = save_file_with_conflict_check(
		doc,
		rel_path=clean_rel,
		content=content,
		base_hash=None,
		source="LMS",
		user=user,
	)
	log_ide_audit(
		"File Version Restored",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details={"file_path": clean_rel, "restored_version": int(version)},
	)
	return res


@frappe.whitelist()
def upload_workspace_files(
	workspace_name: str,
	files_json: str,
	conflict_mode: str = "merge",
	target_folder: str = "",
) -> dict:
	"""Upload a batch of local folder files into the user's isolated IDE workspace."""
	import base64
	import json
	import os

	doc, user = assert_workspace_access(workspace_name)
	repo_path = doc.repo_path

	files = json.loads(files_json) if isinstance(files_json, str) else (files_json or [])
	if not isinstance(files, list):
		frappe.throw(_("Invalid files payload."))

	max_file_bytes = 5 * 1024 * 1024
	uploaded = []
	skipped = []
	failed = []

	for item in files:
		rel_path = (item.get("path") or "").strip().lstrip("/")
		if target_folder:
			rel_path = f"{target_folder.strip().strip('/')}/{rel_path}"
		if not rel_path:
			continue

		try:
			clean_rel, abs_path = resolve_safe_path(repo_path, rel_path)
			if os.path.exists(abs_path) and conflict_mode == "skip":
				skipped.append(clean_rel)
				continue

			is_binary = bool(item.get("is_binary"))
			raw_content = item.get("content") or ""
			if is_binary:
				data = base64.b64decode(raw_content)
			else:
				data = raw_content.encode("utf-8")

			if len(data) > max_file_bytes:
				failed.append({"path": clean_rel, "error": "File exceeds 5MB limit"})
				continue

			os.makedirs(os.path.dirname(abs_path), exist_ok=True)
			with open(abs_path, "wb") as f:
				f.write(data)

			uploaded.append(clean_rel)
		except Exception as exc:
			failed.append({"path": rel_path, "error": str(exc)})

	discover_and_reconcile(doc, source="LMS")
	return {"uploaded": uploaded, "skipped": skipped, "failed": failed}


@frappe.whitelist()
def get_workspace_file_tree(workspace_name: str, session_token: str | None = None) -> dict:
	"""Return a nested VS Code-style file/folder tree and counts for the workspace."""
	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	repo_root = os.path.abspath(doc.repo_path)

	file_count = 0
	folder_count = 0

	def _build_node(dir_path: str, rel_prefix: str) -> list[dict]:
		nonlocal file_count, folder_count
		entries = []
		try:
			names = sorted(os.listdir(dir_path))
		except OSError:
			return entries

		dirs = []
		files = []
		for name in names:
			if name == ".git":
				continue
			full = os.path.join(dir_path, name)
			if os.path.islink(full):
				real = os.path.realpath(full)
				if not (real == repo_root or real.startswith(repo_root + os.sep)):
					continue
			rel = f"{rel_prefix}/{name}" if rel_prefix else name
			if os.path.isdir(full):
				folder_count += 1
				dirs.append(
					{
						"name": name,
						"path": rel,
						"type": "folder",
						"children": _build_node(full, rel),
					}
				)
			elif os.path.isfile(full):
				file_count += 1
				files.append(
					{
						"name": name,
						"path": rel,
						"type": "file",
						"size": os.path.getsize(full),
					}
				)

		dirs.sort(key=lambda x: x["name"].lower())
		files.sort(key=lambda x: x["name"].lower())
		return dirs + files

	tree = _build_node(repo_root, "") if os.path.isdir(repo_root) else []
	return {
		"workspace": doc.name,
		"tree": tree,
		"file_count": file_count,
		"folder_count": folder_count,
		"last_synced_at": doc.last_synced_at,
	}


@frappe.whitelist()
def create_workspace_file(
	workspace_name: str,
	file_path: str,
	content: str = "",
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Create a new file inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, file_path)
	if os.path.exists(target):
		frappe.throw(_("A file or folder already exists at: {0}").format(clean_rel))

	os.makedirs(os.path.dirname(target), exist_ok=True)
	with open(target, "w", encoding="utf-8") as fp:
		fp.write(content or "")

	discover_and_reconcile(doc, source=source)
	log_ide_audit(
		"Workspace File Created",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details=json.dumps({"file_path": clean_rel, "source": source}),
	)
	return {"created": True, "file_path": clean_rel}


@frappe.whitelist()
def delete_workspace_file(
	workspace_name: str,
	file_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Delete a single file inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, file_path)
	if not os.path.isfile(target):
		frappe.throw(_("File not found: {0}").format(clean_rel), frappe.DoesNotExistError)

	os.remove(target)
	try:
		discover_and_reconcile(doc, source=source)
	except Exception:
		frappe.log_error("IDE Workspace File Delete Reconcile Error", frappe.get_traceback())
	try:
		log_ide_audit(
			"Workspace File Deleted",
			user=user,
			workspace=doc.name,
			course=doc.course,
			batch=doc.batch,
			details={"file_path": clean_rel, "source": source},
		)
	except Exception:
		pass
	return {"deleted": True, "file_path": clean_rel}


@frappe.whitelist()
def delete_workspace_folder(
	workspace_name: str,
	folder_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Recursively delete a folder inside the workspace."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, folder_path)
	if not clean_rel or os.path.abspath(target) == os.path.abspath(doc.repo_path):
		frappe.throw(_("Cannot delete the workspace root directory."))
	if not os.path.isdir(target):
		frappe.throw(_("Folder not found: {0}").format(clean_rel), frappe.DoesNotExistError)

	shutil.rmtree(target)
	try:
		discover_and_reconcile(doc, source=source)
	except Exception:
		frappe.log_error("IDE Workspace Folder Delete Reconcile Error", frappe.get_traceback())
	try:
		log_ide_audit(
			"Workspace Folder Deleted",
			user=user,
			workspace=doc.name,
			course=doc.course,
			batch=doc.batch,
			details={"folder_path": clean_rel, "source": source},
		)
	except Exception:
		pass
	return {"deleted": True, "folder_path": clean_rel}


@frappe.whitelist()
def rename_workspace_item(
	workspace_name: str,
	old_path: str,
	new_path: str,
	source: str = "LMS",
	session_token: str | None = None,
) -> dict:
	"""Rename or move a file or folder inside the workspace, preventing duplicates."""
	doc, user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_old, src_target = resolve_safe_path(doc.repo_path, old_path)
	clean_new, dst_target = resolve_safe_path(doc.repo_path, new_path)

	if not os.path.exists(src_target):
		frappe.throw(_("Source path not found: {0}").format(clean_old), frappe.DoesNotExistError)
	if os.path.exists(dst_target):
		frappe.throw(_("Target path already exists: {0}").format(clean_new))

	os.makedirs(os.path.dirname(dst_target), exist_ok=True)
	shutil.move(src_target, dst_target)
	discover_and_reconcile(doc, source=source)
	log_ide_audit(
		"Workspace Entry Renamed",
		user=user,
		workspace=doc.name,
		course=doc.course,
		batch=doc.batch,
		details=json.dumps({"old_path": clean_old, "new_path": clean_new, "source": source}),
	)
	return {
		"renamed": True,
		"old_path": clean_old,
		"new_path": clean_new,
		"is_dir": os.path.isdir(dst_target),
	}


@frappe.whitelist()
def download_workspace_file(
	workspace_name: str,
	file_path: str,
	session_token: str | None = None,
) -> dict:
	"""Return base64-encoded file content for downloading from the workspace."""
	import base64

	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	clean_rel, target = resolve_safe_path(doc.repo_path, file_path)
	if not os.path.isfile(target):
		frappe.throw(_("File not found: {0}").format(clean_rel), frappe.DoesNotExistError)

	with open(target, "rb") as fp:
		data = fp.read()

	return {
		"file_path": clean_rel,
		"filename": os.path.basename(target),
		"content_base64": base64.b64encode(data).decode("ascii"),
		"size": len(data),
	}


@frappe.whitelist()
def download_workspace_folder(
	workspace_name: str,
	folder_path: str = "",
	session_token: str | None = None,
) -> dict:
	"""Zip a folder (or entire workspace) and return base64-encoded ZIP content."""
	import base64
	import io
	import zipfile

	doc, _user = assert_workspace_access(workspace_name, session_token=session_token)
	repo_root = os.path.abspath(doc.repo_path)
	if folder_path:
		clean_rel, target = resolve_safe_path(repo_root, folder_path)
		if not os.path.isdir(target):
			frappe.throw(_("Folder not found: {0}").format(clean_rel), frappe.DoesNotExistError)
		zip_name = f"{os.path.basename(target)}.zip"
	else:
		clean_rel = ""
		target = repo_root
		zip_name = f"{doc.name}.zip"

	buf = io.BytesIO()
	with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
		for root, dirs, files in os.walk(target):
			dirs[:] = [d for d in dirs if d != ".git"]
			for fname in files:
				full = os.path.join(root, fname)
				if os.path.islink(full):
					real = os.path.realpath(full)
					if not (real == repo_root or real.startswith(repo_root + os.sep)):
						continue
				arcname = os.path.relpath(full, target)
				zf.write(full, arcname)

	return {
		"folder_path": clean_rel,
		"filename": zip_name,
		"content_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
	}
