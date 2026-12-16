import os
import re
import subprocess
import tempfile
import requests
import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.ide_integration.services.sync_service import (
	assert_workspace_access,
	discover_and_reconcile,
)
from lms.ide_integration.services.workspace_service import log_ide_audit
from lms.lms.github_api import check_github_access

PROTECTED_BRANCHES = {"main", "master"}


def get_user_github_token(user: str) -> tuple[str, str]:
	"""Retrieve the encrypted GitHub access token and username from LMS GitHub Connection."""
	if not frappe.db.exists("LMS GitHub Connection", user):
		frappe.throw(
			_("No connected GitHub account found. Please connect GitHub first."),
			frappe.PermissionError,
		)
	conn = frappe.get_doc("LMS GitHub Connection", user)
	token = conn.get_password("access_token")
	if not token:
		frappe.throw(_("GitHub access token is missing. Please reconnect GitHub."), frappe.PermissionError)
	return token, conn.github_username or ""


def validate_repo_name(repo_full_name: str) -> str:
	if not repo_full_name or not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", repo_full_name):
		frappe.throw(_("Invalid GitHub repository name."), frappe.ValidationError)
	return repo_full_name


def validate_branch_name(branch: str) -> str:
	if not branch or not re.match(r"^[A-Za-z0-9_./-]+$", branch) or ".." in branch:
		frappe.throw(_("Invalid branch name."), frappe.ValidationError)
	return branch


def _run_git(args: list[str], cwd: str, token: str | None = None) -> subprocess.CompletedProcess:
	"""Execute a git command safely without shell=True and without leaking tokens."""
	env = os.environ.copy()
	env["GIT_TERMINAL_PROMPT"] = "0"
	askpass_path = None
	try:
		if token:
			fd, askpass_path = tempfile.mkstemp(prefix="git_askpass_", suffix=".sh")
			with os.fdopen(fd, "w") as fp:
				fp.write(f'#!/bin/sh\necho "{token}"\n')
			os.chmod(askpass_path, 0o700)
			env["GIT_ASKPASS"] = askpass_path
			env["GIT_USERNAME"] = "x-access-token"

		proc = subprocess.run(
			["git", *args],
			cwd=cwd,
			env=env,
			capture_output=True,
			text=True,
			timeout=120,
			shell=False,
		)
		return proc
	finally:
		if askpass_path and os.path.exists(askpass_path):
			os.remove(askpass_path)


def list_branches_for_repo(user: str, repo_full_name: str) -> list[str]:
	repo = validate_repo_name(repo_full_name)
	token, _username = get_user_github_token(user)
	res = requests.get(
		f"https://api.github.com/repos/{repo}/branches",
		headers={
			"Authorization": f"Bearer {token}",
			"Accept": "application/vnd.github+json",
		},
		params={"per_page": 50},
		timeout=15,
	)
	if res.status_code != 200:
		frappe.throw(_("Failed to fetch branches from GitHub (HTTP {0}).").format(res.status_code))
	return [b["name"] for b in res.json()]


def get_git_status_summary(repo_path: str) -> dict:
	"""Return current branch, commit SHA, changed files, and recent commits for a workspace."""
	git_dir = os.path.join(repo_path, ".git")
	if not os.path.isdir(git_dir):
		return {
			"initialized": False,
			"repo": "",
			"branch": "",
			"commit_sha": "",
			"changed_files": [],
			"commits": [],
			"has_conflicts": False,
		}

	branch_proc = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_path)
	sha_proc = _run_git(["rev-parse", "--short", "HEAD"], cwd=repo_path)
	remote_proc = _run_git(["remote", "get-url", "origin"], cwd=repo_path)
	status_proc = _run_git(["status", "--porcelain"], cwd=repo_path)
	log_proc = _run_git(["log", "-n", "10", "--pretty=format:%h|%s|%an|%ar"], cwd=repo_path)

	changed_files = []
	has_conflicts = False
	for line in (status_proc.stdout or "").splitlines():
		if not line.strip():
			continue
		code = line[:2]
		path = line[3:].strip()
		if "U" in code or code in ("AA", "DD"):
			has_conflicts = True
		changed_files.append({"status": code.strip() or "M", "file_path": path})

	commits = []
	for line in (log_proc.stdout or "").splitlines():
		parts = line.split("|", 3)
		if len(parts) == 4:
			commits.append({"sha": parts[0], "message": parts[1], "author": parts[2], "when": parts[3]})

	remote_url = (remote_proc.stdout or "").strip()
	repo_name = ""
	if "github.com/" in remote_url:
		repo_name = remote_url.split("github.com/", 1)[1].removesuffix(".git")

	return {
		"initialized": True,
		"repo": repo_name,
		"branch": (branch_proc.stdout or "").strip(),
		"commit_sha": (sha_proc.stdout or "").strip(),
		"changed_files": changed_files,
		"commits": commits,
		"has_conflicts": has_conflicts,
	}


def pull_repo_into_workspace(
	workspace_name: str,
	repo_full_name: str,
	branch: str,
	force: bool = False,
) -> dict:
	"""Clone or fetch+pull a GitHub repository branch into the workspace."""
	doc, user = assert_workspace_access(workspace_name)
	check_github_access(course=doc.course, batch=doc.batch, user=user)
	repo = validate_repo_name(repo_full_name)
	branch_name = validate_branch_name(branch)
	token, _username = get_user_github_token(user)

	remote_url = f"https://x-access-token@github.com/{repo}.git"
	git_dir = os.path.join(doc.repo_path, ".git")

	if not os.path.isdir(git_dir):
		# Initialize git in existing workspace directory so non-conflicting files are preserved
		_run_git(["init"], cwd=doc.repo_path)
		_run_git(["remote", "add", "origin", remote_url], cwd=doc.repo_path)
		fetch_proc = _run_git(["fetch", "origin", branch_name], cwd=doc.repo_path, token=token)
		if fetch_proc.returncode != 0:
			frappe.throw(_("Git fetch failed: {0}").format(fetch_proc.stderr))
		checkout_proc = _run_git(["checkout", "-B", branch_name, f"origin/{branch_name}"], cwd=doc.repo_path)
		if checkout_proc.returncode != 0:
			frappe.throw(_("Git checkout failed: {0}").format(checkout_proc.stderr))
	else:
		status_proc = _run_git(["status", "--porcelain"], cwd=doc.repo_path)
		if (status_proc.stdout or "").strip() and not force:
			return {
				"conflict": True,
				"message": _("Workspace has local uncommitted changes. Commit/push them or resolve before pulling."),
			}
		_run_git(["remote", "set-url", "origin", remote_url], cwd=doc.repo_path)
		fetch_proc = _run_git(["fetch", "origin", branch_name], cwd=doc.repo_path, token=token)
		if fetch_proc.returncode != 0:
			frappe.throw(_("Git fetch failed: {0}").format(fetch_proc.stderr))
		checkout_proc = _run_git(["checkout", branch_name], cwd=doc.repo_path)
		if checkout_proc.returncode != 0:
			_run_git(["checkout", "-B", branch_name, f"origin/{branch_name}"], cwd=doc.repo_path)
		pull_proc = _run_git(["pull", "--no-rebase", "origin", branch_name], cwd=doc.repo_path, token=token)
		if pull_proc.returncode != 0:
			return {
				"conflict": True,
				"message": pull_proc.stderr or _("Git pull resulted in a conflict."),
			}

	discover_and_reconcile(doc, source="LMS")
	frappe.db.set_value("IDE Workspace", doc.name, "last_synced_at", now_datetime())
	summary = get_git_status_summary(doc.repo_path)
	log_ide_audit(
		operation="github_pull",
		result="Success",
		user=user,
		course=doc.course,
		batch=doc.batch,
		workspace=doc.name,
		environment=doc.environment,
		details=f"Pulled {repo}@{branch_name} ({summary.get('commit_sha')})",
	)
	return {"conflict": False, "status": summary}


def push_workspace_to_github(
	workspace_name: str,
	commit_message: str,
	branch: str | None = None,
) -> dict:
	"""Commit workspace changes and push to the selected GitHub branch."""
	doc, user = assert_workspace_access(workspace_name)
	check_github_access(course=doc.course, batch=doc.batch, user=user)
	token, username = get_user_github_token(user)

	if not commit_message or not commit_message.strip():
		frappe.throw(_("Commit message is required."), frappe.ValidationError)

	summary = get_git_status_summary(doc.repo_path)
	if not summary["initialized"]:
		frappe.throw(_("Workspace is not connected to a Git repository yet. Pull a repository first."))

	target_branch = validate_branch_name(branch or summary["branch"])
	roles = set(frappe.get_roles(user))
	is_staff = bool(roles & {"System Manager", "Administrator", "Course Creator"})
	if target_branch in PROTECTED_BRANCHES and not is_staff:
		frappe.throw(
			_("Students cannot push directly to protected branch '{0}'. Please use a feature branch.").format(target_branch),
			frappe.PermissionError,
		)

	_run_git(["config", "user.name", username or user], cwd=doc.repo_path)
	_run_git(["config", "user.email", user], cwd=doc.repo_path)
	_run_git(["add", "-A"], cwd=doc.repo_path)
	commit_proc = _run_git(["commit", "-m", commit_message.strip()], cwd=doc.repo_path)
	if commit_proc.returncode != 0 and "nothing to commit" not in (commit_proc.stdout or "").lower():
		frappe.throw(_("Git commit failed: {0}").format(commit_proc.stderr or commit_proc.stdout))

	push_proc = _run_git(["push", "origin", target_branch], cwd=doc.repo_path, token=token)
	if push_proc.returncode != 0:
		frappe.throw(_("Git push failed: {0}").format(push_proc.stderr or push_proc.stdout))

	frappe.db.set_value("IDE Workspace", doc.name, "last_synced_at", now_datetime())
	updated = get_git_status_summary(doc.repo_path)
	log_ide_audit(
		operation="github_push",
		result="Success",
		user=user,
		course=doc.course,
		batch=doc.batch,
		workspace=doc.name,
		environment=doc.environment,
		details=f"Pushed {updated.get('repo')}@{target_branch} ({updated.get('commit_sha')})",
	)
	return {"status": updated}
