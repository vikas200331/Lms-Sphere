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
