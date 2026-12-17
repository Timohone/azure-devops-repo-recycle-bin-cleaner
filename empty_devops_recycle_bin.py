"""
Permanently delete repositories from the Azure DevOps Recycle Bin.

Without --delete the script only lists what it would delete.
"""
import argparse
import json
import os
import sys
import uuid
from getpass import getpass
from urllib.parse import quote, urlsplit

import requests

PAT_VARIABLE = "AZURE_DEVOPS_PAT"


class CleanerError(Exception):
    """An error that stops the script before anything is deleted."""


def parse_args():
    parser = argparse.ArgumentParser(
        description="List or permanently delete repositories in the Azure DevOps Recycle Bin.",
        epilog=f"The PAT is read from {PAT_VARIABLE} or from a hidden prompt.",
    )
    parser.add_argument("--organization", required=True, help="organization name")
    parser.add_argument("--project", required=True, help="project name")
    parser.add_argument("--only", nargs="+", default=[], metavar="NAME_OR_ID",
                        help="select only these repositories")
    parser.add_argument("--exclude", nargs="+", default=[], metavar="NAME_OR_ID",
                        help="keep these repositories")
    parser.add_argument("--from-file", metavar="PATH",
                        help="read the repositories from a JSON file instead of the API")
    parser.add_argument("--delete", action="store_true",
                        help="delete the selected repositories after a confirmation")
    parser.add_argument("--base-url", default="https://dev.azure.com")
    parser.add_argument("--api-version", default="7.1")
    parser.add_argument("--timeout", type=float, default=30, help="seconds per request")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0")
    url = urlsplit(args.base_url)
    local = url.hostname in ("localhost", "127.0.0.1")
    if not url.hostname or not (url.scheme == "https" or (url.scheme == "http" and local)):
        parser.error("--base-url must start with https://")
    return args


def recycle_bin_url(base_url, organization, project):
    return (f"{base_url.rstrip('/')}/{quote(organization, safe='')}/{quote(project, safe='')}"
            "/_apis/git/recycleBin/repositories")


def describe_error(response):
    """Return a short error message for a failed response."""
    if response.status_code in (203, 302, 401):
        return f"HTTP {response.status_code}: sign-in failed. Check that the PAT is valid."
    if response.status_code == 403:
        hint = "Access denied. Check the PAT scope and the Delete repository permission."
    elif response.status_code == 404:
        hint = "Not found. Check the organization, project and repository ID."
    else:
        hint = "Unexpected response."
    try:
        detail = response.json().get("message", "")
    except (ValueError, AttributeError):
        detail = ""
    return f"HTTP {response.status_code}: {hint} {detail}".strip()


def fetch_repositories(url, api_version, auth, timeout):
    try:
        response = requests.get(url, params={"api-version": api_version}, auth=auth,
                                timeout=timeout, allow_redirects=False)
    except requests.Timeout:
        raise CleanerError(f"Reading the Recycle Bin timed out after {timeout:g} seconds.")
    except requests.RequestException as e:
        raise CleanerError(f"Could not read the Recycle Bin: {e}")
    if response.status_code != 200:
        raise CleanerError(f"Could not read the Recycle Bin. {describe_error(response)}")
    try:
        return response.json()
    except ValueError:
        raise CleanerError("The Recycle Bin response is not valid JSON.")


def load_json(file_path):
    try:
        with open(file_path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except OSError as e:
        raise CleanerError(f"Could not read {file_path}: {e.strerror}")
    except ValueError:
        raise CleanerError(f"{file_path} is not valid JSON in UTF-8.")


def check_repositories(data):
    """Return the repository list, or stop if an entry has no valid ID."""
    repositories = data.get("value") if isinstance(data, dict) else None
    if not isinstance(repositories, list):
        raise CleanerError("Expected a JSON object with a 'value' array.")
    for repo in repositories:
        try:
            uuid.UUID(repo["id"])
        except (KeyError, TypeError, ValueError, AttributeError):
            raise CleanerError(f"Entry without a valid 'id': {repo}")
    return repositories


def select_repositories(repositories, only, exclude):
    """Apply --only and --exclude. A value that matches nothing is an error."""
    def keys(repo):
        return {repo["id"].lower(), str(repo.get("name", "")).lower()}

    known = set().union(*(keys(repo) for repo in repositories))
    unknown = [value for value in only + exclude if value.lower() not in known]
    if unknown:
        raise CleanerError(f"Not in the list: {', '.join(unknown)}. Check the spelling.")

    only = {value.lower() for value in only}
    exclude = {value.lower() for value in exclude}
    return [repo for repo in repositories
            if (not only or keys(repo) & only) and not keys(repo) & exclude]


def print_repositories(repositories):
    for repo in repositories:
        deleted_by = (repo.get("deletedBy") or {}).get("displayName", "unknown")
        print(f"- {repo.get('name', 'unknown')}")
        print(f"  ID: {repo['id']}")
        print(f"  Deleted: {repo.get('deletedDate', 'unknown')} by {deleted_by}")


def delete_repository(url, repo, api_version, auth, timeout):
    """Permanently delete one repository from the Recycle Bin."""
    label = f"{repo.get('name', 'unknown')} ({repo['id']})"
    try:
        response = requests.delete(f"{url}/{quote(repo['id'], safe='')}",
                                   params={"api-version": api_version}, auth=auth,
                                   timeout=timeout, allow_redirects=False)
    except requests.Timeout:
        print(f"FAILED  {label}: timed out. It may still be deleted. Run a dry run to check.")
        return False
    except requests.RequestException as e:
        print(f"FAILED  {label}: {e}")
        return False
    if response.status_code in (200, 204):
        print(f"DELETED {label}")
        return True
    print(f"FAILED  {label}: {describe_error(response)}")
    return False


def confirm(project, count):
    print(f"\nThis permanently deletes {count} repositories. It can't be undone.")
    try:
        answer = input(f"Type the project name ({project}) to continue: ")
    except EOFError:
        answer = ""
    return answer.strip() == project


def run(args):
    url = recycle_bin_url(args.base_url, args.organization, args.project)
    auth = None
    if args.delete or not args.from_file:
        pat = (os.environ.get(PAT_VARIABLE) or getpass("PAT (hidden): ")).strip()
        if not pat:
            raise CleanerError("No PAT given.")
        auth = ("", pat)  # Empty username, PAT as password

    if args.from_file:
        data = load_json(args.from_file)
    else:
        data = fetch_repositories(url, args.api_version, auth, args.timeout)
    repositories = check_repositories(data)
    selected = select_repositories(repositories, args.only, args.exclude)

    print(f"Project: {args.organization}/{args.project}")
    print(f"Selected: {len(selected)} of {len(repositories)} repositories\n")
    print_repositories(selected)

    if not args.delete:
        print("\nDry run. Nothing was deleted. Add --delete to delete these repositories.")
        return 0
    if not selected:
        print("Nothing to delete.")
        return 0
    if not confirm(args.project, len(selected)):
        raise CleanerError("The project name doesn't match. Nothing was deleted.")

    results = [delete_repository(url, repo, args.api_version, auth, args.timeout)
               for repo in selected]
    print(f"\nDeleted: {results.count(True)}")
    print(f"Failed: {results.count(False)}")
    return 0 if all(results) else 1


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    try:
        return run(parse_args())
    except CleanerError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
