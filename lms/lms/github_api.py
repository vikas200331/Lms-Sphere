import secrets
from urllib.parse import urlencode

import frappe
import requests
from frappe import _
from frappe.utils import get_url, now_datetime

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"


def _get_github_oauth_credentials():
	"""Return (client_id, client_secret) from site_config or Social Login Key."""
	client_id = frappe.conf.get("github_client_id")
	client_secret = frappe.conf.get("github_client_secret")

	if not (client_id and client_secret) and frappe.db.exists("Social Login Key", "github"):
		social_key = frappe.get_doc("Social Login Key", "github")
		if social_key.enable_social_login:
			client_id = client_id or social_key.client_id
			client_secret = client_secret or social_key.get_password("client_secret")

	return client_id, client_secret


def _log_github_activity(
	user: str,
	subject: str,
	reference_doctype: str | None = None,
	reference_name: str | None = None,
):
	"""Record GitHub connection/repository activity in Activity Log."""
	try:
		frappe.get_doc(
			{
				"doctype": "Activity Log",
				"user": user,
				"subject": subject,
				"status": "Success",
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
			}
		).insert(ignore_permissions=True)
	except Exception:
		frappe.log_error("GitHub Activity Log Error", frappe.get_traceback())


def _has_course_access(course: str, user: str) -> bool:
	"""Check if user is System Manager, Moderator, Course Creator, Instructor, or enrolled."""
	roles = frappe.get_roles(user)
	if "System Manager" in roles or "Moderator" in roles or "Course Creator" in roles:
		return True

	if frappe.db.exists("Course Instructor", {"parent": course, "instructor": user}):
		return True

	if frappe.db.exists("LMS Enrollment", {"course": course, "member": user}):
		return True

	return False


def _has_batch_access(batch: str, user: str) -> bool:
	"""Check if user is System Manager, Moderator, Batch Evaluator/Instructor, or enrolled."""
	roles = frappe.get_roles(user)
	if "System Manager" in roles or "Moderator" in roles or "Batch Evaluator" in roles:
		return True

	if frappe.db.exists("Course Instructor", {"parent": batch, "instructor": user}):
		return True

	if frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": user}):
		return True

	return False


def check_github_access(course: str | None = None, batch: str | None = None, user: str | None = None):
	"""Enforce that GitHub is enabled on the course/batch and user is authorized."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Please log in to access GitHub integration."), frappe.PermissionError)

	if course:
		if not frappe.db.get_value("LMS Course", course, "enable_github"):
			frappe.throw(_("GitHub integration is disabled for this course."), frappe.PermissionError)
		if not _has_course_access(course, user):
			frappe.throw(_("You do not have permission to access GitHub in this course."), frappe.PermissionError)

	if batch:
		if not frappe.db.get_value("LMS Batch", batch, "enable_github"):
			frappe.throw(_("GitHub integration is disabled for this batch."), frappe.PermissionError)
		if not _has_batch_access(batch, user):
			frappe.throw(_("You do not have permission to access GitHub in this batch."), frappe.PermissionError)


@frappe.whitelist()
def get_github_status(course: str | None = None, batch: str | None = None):
	"""Return GitHub enabled status and current user's connection details."""
	user = frappe.session.user
	if not user or user == "Guest":
		return {"enabled": False, "connected": False}

	if course and not frappe.db.get_value("LMS Course", course, "enable_github"):
		return {"enabled": False, "connected": False}

	if batch and not frappe.db.get_value("LMS Batch", batch, "enable_github"):
		return {"enabled": False, "connected": False}

	check_github_access(course=course, batch=batch, user=user)

	conn = frappe.db.get_value(
		"LMS GitHub Connection",
		{"user": user},
		["github_username", "avatar_url", "profile_url", "connected_on"],
		as_dict=True,
	)

	linked_repository = None
	if course:
		linked_repository = frappe.db.get_value("LMS Course", course, "github_repository")
	elif batch:
		linked_repository = frappe.db.get_value("LMS Batch", batch, "github_repository")

	if not conn:
		return {"enabled": True, "connected": False, "linked_repository": linked_repository}

	return {
		"enabled": True,
		"connected": True,
		"username": conn.github_username,
		"avatar_url": conn.avatar_url,
		"profile_url": conn.profile_url,
		"connected_on": conn.connected_on,
		"linked_repository": linked_repository,
	}


@frappe.whitelist()
def get_github_oauth_url(course: str | None = None, batch: str | None = None, redirect_to: str | None = None):
	"""Generate GitHub OAuth authorization URL with CSRF state."""
	check_github_access(course=course, batch=batch)

	client_id, _ = _get_github_oauth_credentials()
	if not client_id:
		frappe.throw(
			_("GitHub OAuth is not configured. Please ask your System Manager to configure GitHub Client ID and Secret.")
		)

	state = secrets.token_urlsafe(32)
	frappe.cache().set_value(
		f"github_oauth_state:{state}",
		{
			"user": frappe.session.user,
			"redirect_to": redirect_to or "/lms",
			"course": course,
			"batch": batch,
		},
		expires_in_sec=600,
	)

	callback_url = get_url("/api/method/lms.lms.github_api.github_oauth_callback")
	params = {
		"client_id": client_id,
		"redirect_uri": callback_url,
		"scope": "repo read:user",
		"state": state,
	}
	return {"url": f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"}


@frappe.whitelist(allow_guest=True)
def github_oauth_callback(code: str | None = None, state: str | None = None, error: str | None = None):
	"""Handle GitHub OAuth callback, store encrypted token, and redirect back to LMS."""
	if error:
		frappe.local.response["type"] = "redirect"
		frappe.local.response["location"] = "/lms?github_error=" + error
		return

	if not code or not state:
		frappe.throw(_("Invalid GitHub OAuth callback parameters."))

	state_data = frappe.cache().get_value(f"github_oauth_state:{state}")
	if not state_data:
		frappe.throw(_("GitHub OAuth session expired. Please try connecting again."))

	frappe.cache().delete_value(f"github_oauth_state:{state}")
	user = state_data.get("user")
	redirect_to = state_data.get("redirect_to") or "/lms"

	client_id, client_secret = _get_github_oauth_credentials()
	if not client_id or not client_secret:
		frappe.throw(_("GitHub OAuth credentials are not configured."))

	callback_url = get_url("/api/method/lms.lms.github_api.github_oauth_callback")
	token_resp = requests.post(
		GITHUB_TOKEN_URL,
		headers={"Accept": "application/json"},
		data={
			"client_id": client_id,
			"client_secret": client_secret,
			"code": code,
			"redirect_uri": callback_url,
		},
		timeout=15,
	)
	token_data = token_resp.json()
	access_token = token_data.get("access_token")
	if not access_token:
		frappe.log_error("GitHub OAuth Token Error", str(token_data))
		frappe.throw(_("Failed to obtain GitHub access token."))

	user_resp = requests.get(
		f"{GITHUB_API_BASE}/user",
		headers={
			"Authorization": f"Bearer {access_token}",
			"Accept": "application/vnd.github+json",
		},
		timeout=15,
	)
	if user_resp.status_code != 200:
		frappe.throw(_("Failed to fetch GitHub user profile."))

	gh_user = user_resp.json()

	if frappe.db.exists("LMS GitHub Connection", user):
		doc = frappe.get_doc("LMS GitHub Connection", user)
	else:
		doc = frappe.new_doc("LMS GitHub Connection")
		doc.user = user

	doc.github_username = gh_user.get("login")
	doc.github_id = str(gh_user.get("id") or "")
	doc.avatar_url = gh_user.get("avatar_url")
	doc.profile_url = gh_user.get("html_url")
	doc.access_token = access_token
	doc.scope = token_data.get("scope", "")
	doc.connected_on = now_datetime()
	doc.save(ignore_permissions=True)
	_log_github_activity(
		user,
		f"Connected GitHub account ({doc.github_username})",
		"LMS GitHub Connection",
		doc.name,
	)
	frappe.db.commit()

	frappe.local.response["type"] = "redirect"
	frappe.local.response["location"] = redirect_to


@frappe.whitelist()
def get_github_repositories(course: str | None = None, batch: str | None = None):
	"""Fetch authorized public and private repositories for the current user."""
	check_github_access(course=course, batch=batch)

	user = frappe.session.user
	if not frappe.db.exists("LMS GitHub Connection", user):
		return {"connected": False, "repositories": []}

	doc = frappe.get_doc("LMS GitHub Connection", user)
	token = doc.get_password("access_token")
	if not token:
		return {"connected": False, "repositories": []}

	resp = requests.get(
		f"{GITHUB_API_BASE}/user/repos",
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
		},
		params={
			"sort": "updated",
			"direction": "desc",
			"per_page": 100,
			"affiliation": "owner,collaborator,organization_member",
		},
		timeout=15,
	)

	if resp.status_code == 401:
		return {"connected": False, "token_expired": True, "repositories": []}

	if resp.status_code != 200:
		frappe.throw(_("Failed to fetch repositories from GitHub."))

	repos = [
		{
			"id": r.get("id"),
			"name": r.get("name"),
			"full_name": r.get("full_name"),
			"private": bool(r.get("private")),
			"language": r.get("language") or "Plain Text",
			"updated_at": r.get("updated_at"),
			"html_url": r.get("html_url"),
			"description": r.get("description") or "",
		}
		for r in resp.json()
	]

	return {
		"connected": True,
		"username": doc.github_username,
		"avatar_url": doc.avatar_url,
		"profile_url": doc.profile_url,
		"repositories": repos,
	}


@frappe.whitelist()
def disconnect_github(course: str | None = None, batch: str | None = None):
	"""Disconnect current user's GitHub account."""
	check_github_access(course=course, batch=batch)

	user = frappe.session.user
	if frappe.db.exists("LMS GitHub Connection", user):
		frappe.delete_doc("LMS GitHub Connection", user, ignore_permissions=True)
		_log_github_activity(user, "Disconnected GitHub account")

	return {"disconnected": True}


@frappe.whitelist()
def link_github_repository(repo_full_name: str, course: str | None = None, batch: str | None = None):
	"""Link an accessible GitHub repository to a course or batch."""
	if not course and not batch:
		frappe.throw(_("Please specify a course or batch to link the repository to."))
	if not repo_full_name or "/" not in repo_full_name:
		frappe.throw(_("Invalid repository name."))

	check_github_access(course=course, batch=batch)

	user = frappe.session.user
	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(_("Please connect your GitHub account first."), frappe.PermissionError)

	token = frappe.get_doc("LMS GitHub Connection", user).get_password("access_token")
	if not token:
		frappe.throw(_("GitHub access token is missing or expired. Please reconnect."), frappe.PermissionError)

	resp = requests.get(
		f"{GITHUB_API_BASE}/repos/{repo_full_name}",
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
		},
		timeout=15,
	)
	if resp.status_code == 401:
		frappe.throw(_("GitHub token expired. Please reconnect your GitHub account."), frappe.PermissionError)
	if resp.status_code != 200:
		frappe.throw(_("You do not have access to this GitHub repository."), frappe.PermissionError)

	if course:
		frappe.db.set_value("LMS Course", course, "github_repository", repo_full_name)
		_log_github_activity(user, f"Linked GitHub repository {repo_full_name} to course {course}", "LMS Course", course)
	if batch:
		frappe.db.set_value("LMS Batch", batch, "github_repository", repo_full_name)
		_log_github_activity(user, f"Linked GitHub repository {repo_full_name} to batch {batch}", "LMS Batch", batch)

	return {"linked_repository": repo_full_name}


@frappe.whitelist()
def unlink_github_repository(course: str | None = None, batch: str | None = None):
	"""Unlink the GitHub repository from a course or batch."""
	if not course and not batch:
		frappe.throw(_("Please specify a course or batch."))

	check_github_access(course=course, batch=batch)
	user = frappe.session.user

	if course:
		frappe.db.set_value("LMS Course", course, "github_repository", "")
		_log_github_activity(user, f"Unlinked GitHub repository from course {course}", "LMS Course", course)
	if batch:
		frappe.db.set_value("LMS Batch", batch, "github_repository", "")
		_log_github_activity(user, f"Unlinked GitHub repository from batch {batch}", "LMS Batch", batch)

	return {"linked_repository": None}


@frappe.whitelist()
def get_github_repo_tree(repo_full_name: str, branch: str = "main", path: str = ""):
	"""Return folders inside a GitHub repository at the given branch and path."""
	if not repo_full_name or "/" not in repo_full_name:
		frappe.throw(_("Invalid repository name."))

	user = frappe.session.user
	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(_("Please connect your GitHub account first."), frappe.PermissionError)

	token = frappe.get_doc("LMS GitHub Connection", user).get_password("access_token")
	if not token:
		frappe.throw(_("GitHub token expired. Please reconnect."), frappe.PermissionError)

	clean_path = (path or "").strip().strip("/")
	if ".." in clean_path.split("/"):
		frappe.throw(_("Invalid folder path."), frappe.PermissionError)

	url = f"{GITHUB_API_BASE}/repos/{repo_full_name}/contents/{clean_path}" if clean_path else f"{GITHUB_API_BASE}/repos/{repo_full_name}/contents"
	resp = requests.get(
		url,
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
		},
		params={"ref": branch or "main"},
		timeout=15,
	)
	if resp.status_code == 401:
		frappe.throw(_("GitHub token expired. Please reconnect."), frappe.PermissionError)
	if resp.status_code == 404:
		return {"path": clean_path, "folders": []}
	if resp.status_code != 200:
		frappe.throw(_("Failed to fetch repository folders from GitHub."))

	items = resp.json()
	if not isinstance(items, list):
		return {"path": clean_path, "folders": []}

	folders = [
		{"name": item.get("name"), "path": item.get("path")}
		for item in items
		if item.get("type") == "dir"
	]
	folders.sort(key=lambda f: f["name"].lower())
	return {"path": clean_path, "folders": folders}


@frappe.whitelist()
def create_github_branch(repo_full_name: str, branch_name: str, base_branch: str = "main"):
	"""Create a new branch in a GitHub repository from a base branch."""
	import re

	if not repo_full_name or "/" not in repo_full_name:
		frappe.throw(_("Invalid repository name."))

	branch_name = (branch_name or "").strip()
	if not branch_name or not re.match(r"^[A-Za-z0-9._/-]+$", branch_name) or ".." in branch_name:
		frappe.throw(_("Invalid branch name. Use letters, numbers, '.', '_', '-', or '/'."))

	user = frappe.session.user
	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(_("Please connect your GitHub account first."), frappe.PermissionError)

	token = frappe.get_doc("LMS GitHub Connection", user).get_password("access_token")
	headers = {
		"Authorization": f"Bearer {token}",
		"Accept": "application/vnd.github+json",
	}

	ref_resp = requests.get(
		f"{GITHUB_API_BASE}/repos/{repo_full_name}/git/ref/heads/{base_branch}",
		headers=headers,
		timeout=15,
	)
	if ref_resp.status_code != 200:
		frappe.throw(_("Base branch '{0}' was not found.").format(base_branch))

	base_sha = ref_resp.json().get("object", {}).get("sha")
	if not base_sha:
		frappe.throw(_("Could not resolve base branch SHA."))

	create_resp = requests.post(
		f"{GITHUB_API_BASE}/repos/{repo_full_name}/git/refs",
		headers=headers,
		json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
		timeout=15,
	)
	if create_resp.status_code == 422:
		frappe.throw(_("Branch '{0}' already exists.").format(branch_name))
	if create_resp.status_code not in (200, 201):
		frappe.throw(_("Failed to create branch on GitHub."))

	_log_github_activity(user, f"Created GitHub branch {branch_name} in {repo_full_name} from {base_branch}")
	return {"branch": branch_name, "base_branch": base_branch}


@frappe.whitelist()
def connect_repo_to_ide_workspace(
	repo_full_name: str,
	branch: str = "main",
	folder: str = "",
	course: str | None = None,
	batch: str | None = None,
):
	"""Link repository, branch, and folder, and sync into the course/batch IDE workspace."""
	link_github_repository(repo_full_name=repo_full_name, course=course, batch=batch)
	workspace_name = course or batch
	if workspace_name:
		from lms.ide_integration.api.github_workspace import pull_github_to_workspace

		try:
			pull_github_to_workspace(
				workspace_name=workspace_name,
				repo_full_name=repo_full_name,
				branch=branch or "main",
			)
		except Exception:
			frappe.log_error("IDE Workspace GitHub Pull Error", frappe.get_traceback())

	return {
		"repository": repo_full_name,
		"branch": branch or "main",
		"folder": (folder or "").strip().strip("/"),
		"workspace": workspace_name,
	}


@frappe.whitelist()
def create_github_repository(
	name: str,
	description: str = "",
	visibility: str = "private",
	auto_init: int = 1,
	gitignore_template: str = "",
	license_template: str = "",
	default_branch: str = "main",
	org: str | None = None,
	assign_to: str = "personal",
	course=None,
	batch=None,
):
	"""Create a new GitHub repository via GitHub REST API and optionally assign it."""
	import re
	import requests
	from frappe.utils import cint

	if isinstance(course, dict):
		course = course.get("name")
	if isinstance(batch, dict):
		batch = batch.get("name")

	if course or batch:
		check_github_access(course=course, batch=batch)
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)

	repo_name = (name or "").strip()
	if not repo_name or not re.match(r"^[A-Za-z0-9_.-]+$", repo_name):
		frappe.throw(
			_("Repository name may only contain letters, numbers, '.', '_', and '-'."),
			frappe.ValidationError,
		)

	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(_("Please connect your GitHub account first."), frappe.PermissionError)

	conn = frappe.get_doc("LMS GitHub Connection", user)
	token = conn.get_password("access_token")
	if not token:
		frappe.throw(_("GitHub access token is missing. Please reconnect GitHub."), frappe.PermissionError)

	payload = {
		"name": repo_name,
		"description": (description or "").strip(),
		"private": (visibility or "private").lower() == "private",
		"auto_init": bool(cint(auto_init)),
	}
	if gitignore_template:
		payload["gitignore_template"] = gitignore_template.strip()
	if license_template:
		payload["license_template"] = license_template.strip()

	url = f"https://api.github.com/orgs/{org.strip()}/repos" if org and org.strip() else "https://api.github.com/user/repos"
	res = requests.post(
		url,
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
		},
		json=payload,
		timeout=20,
	)

	if res.status_code == 422:
		frappe.throw(_("A repository named '{0}' already exists or parameters are invalid.").format(repo_name))
	if res.status_code in (401, 403):
		frappe.throw(_("GitHub permission denied. Ensure your OAuth app has 'repo' scope."), frappe.PermissionError)
	if res.status_code not in (200, 201):
		frappe.throw(_("GitHub API error (HTTP {0}): {1}").format(res.status_code, res.text[:200]))

	repo_data = res.json()
	result = {
		"id": repo_data.get("id"),
		"name": repo_data.get("name"),
		"full_name": repo_data.get("full_name"),
		"html_url": repo_data.get("html_url"),
		"clone_url": repo_data.get("clone_url"),
		"private": repo_data.get("private"),
		"default_branch": repo_data.get("default_branch") or default_branch or "main",
		"owner": (repo_data.get("owner") or {}).get("login"),
		"assigned_to": assign_to,
		"course": course if assign_to in ("course", "both") else None,
		"batch": batch if assign_to in ("batch", "both") else None,
	}

	if frappe.db.exists("DocType", "IDE Audit Log"):
		frappe.get_doc(
			{
				"doctype": "IDE Audit Log",
				"user": user,
				"course": result["course"],
				"batch": result["batch"],
				"operation": "github_create_repo",
				"result": "Success",
				"details": f"Created {result['full_name']} ({'private' if result['private'] else 'public'})",
			}
		).insert(ignore_permissions=True)

	return result


@frappe.whitelist()
def push_selected_to_github(
	workspace_name: str,
	repo_full_name: str,
	branch: str = "main",
	selected_paths: str | list = "[]",
	dest_dir: str = "",
	commit_message: str = "Update workspace files",
	conflict_mode: str = "overwrite",
):
	"""Push selected workspace files/folders to a GitHub repository and destination directory."""
	import base64
	import json
	import os
	import requests
	from lms.ide_integration.services.sync_service import assert_workspace_access, resolve_safe_path

	doc, user = assert_workspace_access(workspace_name)
	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(_("Please connect your GitHub account first."), frappe.PermissionError)

	conn = frappe.get_doc("LMS GitHub Connection", user)
	token = conn.get_password("access_token")
	if not token:
		frappe.throw(_("GitHub access token is missing. Please reconnect GitHub."), frappe.PermissionError)

	paths = json.loads(selected_paths) if isinstance(selected_paths, str) else (selected_paths or [])
	if not paths:
		frappe.throw(_("No files or folders selected to push."))

	repo_root = os.path.abspath(doc.repo_path)
	files_to_push = {}
	for p in paths:
		clean_rel, abs_path = resolve_safe_path(repo_root, p)
		if os.path.isfile(abs_path):
			files_to_push[clean_rel] = abs_path
		elif os.path.isdir(abs_path):
			for root, dirs, fnames in os.walk(abs_path):
				dirs[:] = [d for d in dirs if d != ".git"]
				for fn in fnames:
					full = os.path.join(root, fn)
					rel = os.path.relpath(full, repo_root).replace(os.sep, "/")
					files_to_push[rel] = full

	headers = {
		"Authorization": f"Bearer {token}",
		"Accept": "application/vnd.github+json",
	}
	clean_dest = (dest_dir or "").strip().strip("/")
	pushed, skipped, failed = [], [], []

	for rel_path, abs_path in files_to_push.items():
		target_path = f"{clean_dest}/{rel_path}" if clean_dest else rel_path
		url = f"https://api.github.com/repos/{repo_full_name}/contents/{target_path}"
		try:
			get_res = requests.get(url, headers=headers, params={"ref": branch}, timeout=15)
			existing_sha = get_res.json().get("sha") if get_res.status_code == 200 else None
			if existing_sha and conflict_mode == "skip":
				skipped.append(target_path)
				continue

			with open(abs_path, "rb") as fp:
				b64_content = base64.b64encode(fp.read()).decode("ascii")

			payload = {
				"message": commit_message or f"Update {target_path}",
				"content": b64_content,
				"branch": branch,
			}
			if existing_sha:
				payload["sha"] = existing_sha

			put_res = requests.put(url, headers=headers, json=payload, timeout=20)
			if put_res.status_code in (200, 201):
				pushed.append(target_path)
			else:
				failed.append({"path": target_path, "error": put_res.text[:150]})
		except Exception as exc:
			failed.append({"path": target_path, "error": str(exc)})

	return {"pushed": pushed, "skipped": skipped, "failed": failed}
