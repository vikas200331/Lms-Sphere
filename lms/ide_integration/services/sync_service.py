import hashlib
import os
import shutil
import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.elab.feature_access import resolve_course_batch_lab_access
from lms.ide_integration.services.workspace_service import log_ide_audit


def compute_sha256(content: str | bytes) -> str:
	if isinstance(content, str):
		content = content.encode("utf-8")
	return hashlib.sha256(content).hexdigest()


def resolve_safe_path(repo_path: str, rel_path: str) -> tuple[str, str]:
	"""Validate and resolve a relative path strictly inside repo_path."""
	if not rel_path or "\x00" in rel_path:
		frappe.throw(_("Invalid file path."), frappe.ValidationError)

	clean_rel = rel_path.replace("\\", "/").strip("/")
	if not clean_rel or clean_rel.startswith("/") or ".." in clean_rel.split("/"):
		frappe.throw(_("Unauthorized path traversal detected."), frappe.PermissionError)

	base_real = os.path.realpath(repo_path)
	target_real = os.path.realpath(os.path.join(base_real, clean_rel))
	if target_real != base_real and not target_real.startswith(base_real + os.sep):
		frappe.throw(_("Unauthorized directory access."), frappe.PermissionError)

	return clean_rel, target_real


def authenticate_ide_request(session_token: str | None = None) -> str:
	"""Authenticate either via Frappe session user or a valid IDE Launch Session token."""
	token = session_token or frappe.get_request_header("X-Izensphere-Token")
	if token:
		session_name = frappe.db.get_value(
			"IDE Launch Session",
			{"session_token": token, "status": "Active"},
			"name",
		)
		if session_name:
			session_doc = frappe.get_doc("IDE Launch Session", session_name)
			if session_doc.expires_at and session_doc.expires_at < now_datetime():
				frappe.throw(_("IDE session has expired. Please reconnect."), frappe.AuthenticationError)
			return session_doc.user
		frappe.throw(_("Invalid or expired IDE session token."), frappe.AuthenticationError)

	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)
	return user


def assert_workspace_access(
	workspace_name: str,
	session_token: str | None = None,
) -> tuple[object, str]:
	"""Verify user has permission to access the workspace and IDE is enabled."""
	user = authenticate_ide_request(session_token=session_token)
	doc = frappe.get_doc("IDE Workspace", workspace_name)

	if doc.status == "Suspended":
		frappe.throw(_("This workspace is currently suspended."), frappe.PermissionError)

	roles = set(frappe.get_roles(user))
	is_admin = bool(roles & {"System Manager", "Administrator"})
	is_instructor = "Course Creator" in roles or "Batch Evaluator" in roles

	if doc.user != user and not is_admin:
		if is_instructor:
			is_course_instructor = frappe.db.exists(
				"Course Instructor", {"parent": doc.course, "instructor": user}
			)
			if not is_course_instructor:
				frappe.throw(_("You are not authorized to access this workspace."), frappe.PermissionError)
		else:
			frappe.throw(_("You are not authorized to access another user's workspace."), frappe.PermissionError)

	access = resolve_course_batch_lab_access(course=doc.course, batch=doc.batch, user=doc.user)
	if not access.get("enable_ide"):
		frappe.throw(_("IDE Workspace is disabled for this course/batch."), frappe.PermissionError)

	if not doc.repo_path:
		frappe.throw(_("Workspace storage path is not configured."), frappe.ValidationError)

	os.makedirs(doc.repo_path, exist_ok=True)
	return doc, user


def _upsert_file_record(
	workspace: str,
	rel_path: str,
	is_folder: bool = False,
	content_hash: str = "",
	size: int = 0,
	source: str = "LMS",
	sync_status: str = "Synced",
	increment_version: bool = True,
) -> dict:
	existing = frappe.db.get_value(
		"IDE Workspace File",
		{"workspace": workspace, "file_path": rel_path},
		"name",
	)
	now = now_datetime()
	if existing:
		fdoc = frappe.get_doc("IDE Workspace File", existing)
		if increment_version and not is_folder and fdoc.content_hash != content_hash:
			fdoc.version = (fdoc.version or 1) + 1
		fdoc.is_folder = 1 if is_folder else 0
		fdoc.content_hash = content_hash
		fdoc.size = size
		fdoc.sync_status = sync_status
		fdoc.last_modified_by = source
		fdoc.last_synced_at = now
		fdoc.save(ignore_permissions=True)
		return fdoc.as_dict()

	fdoc = frappe.get_doc(
		{
			"doctype": "IDE Workspace File",
			"workspace": workspace,
			"file_path": rel_path,
			"is_folder": 1 if is_folder else 0,
			"content_hash": content_hash,
			"size": size,
			"version": 1,
			"sync_status": sync_status,
			"last_modified_by": source,
			"last_synced_at": now,
		}
	)
	fdoc.insert(ignore_permissions=True)
	return fdoc.as_dict()


def _record_file_version(
	workspace: str,
	rel_path: str,
	version: int,
	content_hash: str,
	content: str,
	source: str,
	user: str,
) -> None:
	frappe.get_doc(
		{
			"doctype": "IDE Workspace File Version",
			"workspace": workspace,
			"file_path": rel_path,
			"version": version,
			"content_hash": content_hash,
			"content": content,
			"source": source,
			"created_by_user": user,
			"timestamp": now_datetime(),
		}
	).insert(ignore_permissions=True)


def discover_and_reconcile(doc, source: str = "LMS") -> list[dict]:
	"""Walk workspace directory on disk and reconcile with IDE Workspace File records."""
	base_real = os.path.realpath(doc.repo_path)
	discovered = {}

	for root, dirs, files in os.walk(base_real):
		dirs[:] = [d for d in dirs if not d.startswith(".git") and d != "node_modules" and d != "__pycache__"]
		for d in dirs:
			full_d = os.path.join(root, d)
			rel_d = os.path.relpath(full_d, base_real).replace("\\", "/")
			discovered[rel_d] = {"is_folder": True, "size": 0, "hash": ""}

		for f in files:
			full_f = os.path.join(root, f)
			rel_f = os.path.relpath(full_f, base_real).replace("\\", "/")
			try:
				with open(full_f, "rb") as fp:
					raw = fp.read()
				h = compute_sha256(raw)
				sz = len(raw)
			except OSError:
				h = ""
				sz = 0
			discovered[rel_f] = {"is_folder": False, "size": sz, "hash": h}

	existing_records = frappe.get_all(
		"IDE Workspace File",
		filters={"workspace": doc.name},
		fields=["name", "file_path", "is_folder", "content_hash", "version", "sync_status", "last_modified_by", "last_synced_at", "size"],
	)
	existing_map = {r["file_path"]: r for r in existing_records}

	# Remove records for files deleted from disk
	for path, rec in existing_map.items():
		if path not in discovered:
			frappe.delete_doc("IDE Workspace File", rec["name"], ignore_permissions=True)

	# Upsert discovered files
	result = []
	for path in sorted(discovered.keys()):
		info = discovered[path]
		rec = existing_map.get(path)
		if not rec or rec["content_hash"] != info["hash"] or bool(rec["is_folder"]) != info["is_folder"]:
			updated = _upsert_file_record(
				workspace=doc.name,
				rel_path=path,
				is_folder=info["is_folder"],
				content_hash=info["hash"],
				size=info["size"],
				source=source,
				sync_status="Synced",
				increment_version=bool(rec),
			)
			result.append(updated)
		else:
			result.append(rec)

	return result


def save_file_with_conflict_check(
	doc,
	user: str,
	rel_path: str,
	content: str,
	base_hash: str | None = None,
	source: str = "LMS",
	force: bool = False,
) -> dict:
	"""Save file content with conflict detection and version history."""
	clean_rel, target_real = resolve_safe_path(doc.repo_path, rel_path)
	os.makedirs(os.path.dirname(target_real), exist_ok=True)

	current_hash = ""
	current_content = ""
	if os.path.isfile(target_real):
		with open(target_real, "r", encoding="utf-8", errors="replace") as fp:
			current_content = fp.read()
		current_hash = compute_sha256(current_content)

	if base_hash and current_hash and base_hash != current_hash and not force:
		# Conflict detected: do not overwrite silently
		_upsert_file_record(
			workspace=doc.name,
			rel_path=clean_rel,
			is_folder=False,
			content_hash=current_hash,
			size=len(current_content.encode("utf-8")),
			source=source,
			sync_status="Conflict",
			increment_version=False,
		)
		return {
			"conflict": True,
			"file_path": clean_rel,
			"server_hash": current_hash,
			"server_content": current_content,
		}

	with open(target_real, "w", encoding="utf-8") as fp:
		fp.write(content)

	new_hash = compute_sha256(content)
	new_size = len(content.encode("utf-8"))
	fdoc = _upsert_file_record(
		workspace=doc.name,
		rel_path=clean_rel,
		is_folder=False,
		content_hash=new_hash,
		size=new_size,
		source=source,
		sync_status="Synced",
		increment_version=True,
	)
	_record_file_version(
		workspace=doc.name,
		rel_path=clean_rel,
		version=fdoc["version"],
		content_hash=new_hash,
		content=content,
		source="Conflict Resolution" if force else source,
		user=user,
	)
	frappe.db.set_value("IDE Workspace", doc.name, "last_synced_at", now_datetime())
	log_ide_audit(
		operation="save_file",
		result="Success",
		user=user,
		course=doc.course,
		batch=doc.batch,
		workspace=doc.name,
		environment=doc.environment,
		details=f"{source}: {clean_rel} (v{fdoc['version']})",
	)
	return {"conflict": False, "file": fdoc}
