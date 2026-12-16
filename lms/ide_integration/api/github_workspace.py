import frappe
from frappe import _
from frappe.utils import cint

from lms.ide_integration.services.github_sync_service import (
	_run_git,
	get_git_status_summary,
	get_user_github_token,
	list_branches_for_repo,
	pull_repo_into_workspace,
	push_workspace_to_github as _push_workspace,
)
from lms.ide_integration.services.sync_service import assert_workspace_access, discover_and_reconcile


@frappe.whitelist()
def get_workspace_github_status(workspace_name: str) -> dict:
	"""Return Git status, changed files, commit history, and last sync for a workspace."""
	doc, _user = assert_workspace_access(workspace_name)
	summary = get_git_status_summary(doc.repo_path)
	summary["last_synced_at"] = doc.last_synced_at
	return summary


@frappe.whitelist()
def list_github_branches(repo_full_name: str) -> list[str]:
	"""List branches for a GitHub repository using the user's connected GitHub account."""
	user = frappe.session.user
	if not user or user == "Guest":
		frappe.throw(_("Authentication required."), frappe.PermissionError)
	return list_branches_for_repo(user=user, repo_full_name=repo_full_name)


@frappe.whitelist()
def pull_github_to_workspace(
	workspace_name: str,
	repo_full_name: str,
	branch: str,
	force: int = 0,
	enqueue: int = 0,
) -> dict:
	"""Pull a GitHub repository branch into the LMS workspace (optionally in background)."""
	if cint(enqueue):
		frappe.enqueue(
			"lms.ide_integration.services.github_sync_service.pull_repo_into_workspace",
			workspace_name=workspace_name,
			repo_full_name=repo_full_name,
			branch=branch,
			force=bool(cint(force)),
			queue="short",
		)
		return {"queued": True}
	return pull_repo_into_workspace(
		workspace_name=workspace_name,
		repo_full_name=repo_full_name,
		branch=branch,
		force=bool(cint(force)),
	)


@frappe.whitelist()
def push_workspace_to_github(
	workspace_name: str,
	commit_message: str,
	branch: str | None = None,
	enqueue: int = 0,
) -> dict:
	"""Commit and push workspace changes to GitHub (optionally in background)."""
	if cint(enqueue):
		frappe.enqueue(
			"lms.ide_integration.services.github_sync_service.push_workspace_to_github",
			workspace_name=workspace_name,
			commit_message=commit_message,
			branch=branch,
			queue="short",
		)
		return {"queued": True}
	return _push_workspace(
		workspace_name=workspace_name,
		commit_message=commit_message,
		branch=branch,
	)


@frappe.whitelist()
def fetch_github_workspace(workspace_name: str) -> dict:
	"""Fetch latest remote refs without modifying working tree."""
	doc, user = assert_workspace_access(workspace_name)
	token, _username = get_user_github_token(user)
	proc = _run_git(["fetch", "--all"], cwd=doc.repo_path, token=token)
	if proc.returncode != 0:
		frappe.throw(_("Git fetch failed: {0}").format(proc.stderr))
	return get_git_status_summary(doc.repo_path)


@frappe.whitelist()
def resolve_git_conflict(workspace_name: str, strategy: str = "ours") -> dict:
	"""Resolve Git conflicts using 'ours' (keep local) or 'theirs' (keep remote)."""
	doc, _user = assert_workspace_access(workspace_name)
	if strategy not in ("ours", "theirs"):
		frappe.throw(_("Invalid conflict resolution strategy."), frappe.ValidationError)

	if strategy == "theirs":
		_run_git(["reset", "--hard", "FETCH_HEAD"], cwd=doc.repo_path)
	else:
		_run_git(["checkout", "--ours", "."], cwd=doc.repo_path)
		_run_git(["add", "-A"], cwd=doc.repo_path)

	discover_and_reconcile(doc, source="LMS")
	return get_git_status_summary(doc.repo_path)


@frappe.whitelist()
def switch_github_branch(workspace_name: str, branch: str, create_if_missing: int = 0) -> dict:
	"""Switch (or create and switch) the active Git branch, blocking if uncommitted changes exist."""
	from lms.ide_integration.services.github_sync_service import validate_branch_name

	doc, _user = assert_workspace_access(workspace_name)
	clean_branch = validate_branch_name(branch)

	status = get_git_status_summary(doc.repo_path)
	if status.get("changed_files"):
		frappe.throw(
			_("Cannot switch branches while there are uncommitted local changes. Commit or discard them first."),
			frappe.ValidationError,
		)

	if cint(create_if_missing):
		proc = _run_git(["checkout", "-b", clean_branch], cwd=doc.repo_path)
	else:
		proc = _run_git(["checkout", clean_branch], cwd=doc.repo_path)

	if proc.returncode != 0:
		frappe.throw(_("Failed to switch branch: {0}").format(proc.stderr), frappe.ValidationError)

	discover_and_reconcile(doc, source="LMS")
	return get_git_status_summary(doc.repo_path)
