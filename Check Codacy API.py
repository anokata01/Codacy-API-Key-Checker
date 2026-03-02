"""
Codacy API Key Checker
======================
Validates Codacy API keys and discovers their privileges/scope.

Usage:
    1. Run interactively:  python "Check Codacy API.py"
    2. Pass keys as args:  python "Check Codacy API.py" KEY1 KEY2
    3. Or hardcode keys in the API_KEYS list below.
"""

import re
import requests
import sys
from typing import Optional

# ── Configuration ──────────────────────────────────────────────────────────
# Add your Codacy API keys here
API_KEYS: list[str] = [
    "your-api-key-1",
    "your-api-key-2",
]

BASE_URL = "https://app.codacy.com/api/v3"
GIT_PROVIDERS = {
    "gh": "GitHub Cloud",
    "ghe": "GitHub Enterprise",
    "gl": "GitLab Cloud",
    "gle": "GitLab Enterprise",
    "bb": "Bitbucket Cloud",
    "bbe": "Bitbucket Enterprise",
}


# ── Helpers ────────────────────────────────────────────────────────────────
def _get(endpoint: str, token: str, header_name: str = "api-token",
         params: Optional[dict] = None) -> requests.Response:
    """Make an authenticated GET request to the Codacy API."""
    headers = {header_name: token}
    return requests.get(
        f"{BASE_URL}{endpoint}",
        headers=headers,
        params=params or {},
        timeout=30,
    )


def _post(endpoint: str, token: str, json_body: Optional[dict] = None,
          header_name: str = "api-token") -> requests.Response:
    """Make an authenticated POST request to the Codacy API."""
    headers = {header_name: token, "Content-Type": "application/json"}
    return requests.post(
        f"{BASE_URL}{endpoint}",
        headers=headers,
        json=json_body or {},
        timeout=30,
    )


def sanitize_key(key: str) -> str:
    """Strip whitespace, quotes, and any non-printable / non-ASCII characters."""
    key = key.strip().strip("'\"")
    key = re.sub(r"[^\x20-\x7E]", "", key)  # keep only printable ASCII
    return key.strip()


def mask_key(key: str) -> str:
    """Show only the first 6 and last 4 characters of a key."""
    if len(key) <= 12:
        return key[:3] + "***" + key[-3:]
    return key[:6] + "..." + key[-4:]


# ── Step 1: Check if the key is valid ─────────────────────────────────────
def check_key_validity(token: str) -> dict:
    """
    Try using the token as an Account API token first,
    then fall back to a Repository (project) token.
    Returns a dict with validity info.
    """
    result = {
        "valid": False,
        "token_type": None,  # "account" or "project"
        "error": None,
    }

    # Try as an account token – list organizations for all providers
    for provider in GIT_PROVIDERS:
        resp = _get(f"/user/organizations/{provider}", token)
        if resp.status_code == 200:
            result["valid"] = True
            result["token_type"] = "account"
            return result

    # If all providers returned 401/403, check the exact error
    resp = _get("/user/organizations/gh", token)
    if resp.status_code in (401, 403):
        # Try as a project token on a v3 endpoint
        resp_proj = _get("/user/organizations/gh", token,
                         header_name="project-token")
        if resp_proj.status_code == 200:
            result["valid"] = True
            result["token_type"] = "project"
            return result

    # If we got a different status, report it
    if resp.status_code == 200:
        result["valid"] = True
        result["token_type"] = "account"
    else:
        result["error"] = f"HTTP {resp.status_code}: {resp.text[:200]}"

    return result


# ── Step 2: Discover privileges ───────────────────────────────────────────
def discover_privileges(token: str, token_type: str) -> dict:
    """
    Probe multiple endpoints to determine the scope & privileges of the key.
    """
    privileges = {
        "providers": [],       # Which git providers the key has access to
        "organizations": [],   # Orgs accessible
        "repositories": [],    # Sample repos accessible
        "can_list_people": False,
        "can_manage_repos": False,
        "can_manage_tokens": False,
        "can_view_analysis": False,
        "can_search_issues": False,
        "summary": "",
    }

    if token_type == "project":
        privileges["summary"] = (
            "PROJECT TOKEN – Scoped to a single repository. "
            "Cannot list organizations or other repositories. "
            "Limited to operations on the specific repo it was created for."
        )
        return privileges

    # ── Check each git provider ──
    for provider_code, provider_name in GIT_PROVIDERS.items():
        resp = _get(f"/user/organizations/{provider_code}", token)
        if resp.status_code != 200:
            continue

        data = resp.json()
        orgs = data.get("data", [])
        if not orgs:
            continue

        privileges["providers"].append(provider_name)

        for org in orgs:
            org_name = org.get("name") or org.get("identifier", "unknown")
            org_entry = {
                "name": org_name,
                "provider": provider_name,
                "role": org.get("role", "unknown"),
                "repositories": [],
                "permissions": {},
            }

            # List repositories in this org
            resp_repos = _get(
                f"/organizations/{provider_code}/{org_name}/repositories",
                token,
                params={"limit": 100},
            )
            if resp_repos.status_code == 200:
                repos_data = resp_repos.json().get("data", [])
                repo_names = [r.get("name", "?") for r in repos_data]
                org_entry["repositories"] = repo_names
                privileges["repositories"].extend(
                    f"{org_name}/{r}" for r in repo_names
                )

                # Probe deeper on the first repo
                if repo_names:
                    first_repo = repo_names[0]
                    _probe_repo_access(
                        token, provider_code, org_name,
                        first_repo, org_entry, privileges,
                    )

            # Check people management
            resp_people = _get(
                f"/organizations/{provider_code}/{org_name}/people",
                token,
                params={"limit": 1},
            )
            if resp_people.status_code == 200:
                privileges["can_list_people"] = True
                org_entry["permissions"]["list_people"] = True

            privileges["organizations"].append(org_entry)

    # ── Build summary ──
    if privileges["organizations"]:
        org_count = len(privileges["organizations"])
        repo_count = len(privileges["repositories"])
        providers_str = ", ".join(privileges["providers"])
        lines = [
            f"ACCOUNT TOKEN – Full account-level access.",
            f"  Providers : {providers_str}",
            f"  Orgs      : {org_count}",
            f"  Repos     : {repo_count}",
        ]
        caps = []
        if privileges["can_list_people"]:
            caps.append("List People")
        if privileges["can_manage_repos"]:
            caps.append("Manage Repos")
        if privileges["can_manage_tokens"]:
            caps.append("Manage Tokens")
        if privileges["can_view_analysis"]:
            caps.append("View Analysis")
        if privileges["can_search_issues"]:
            caps.append("Search Issues")
        if caps:
            lines.append(f"  Capabilities: {', '.join(caps)}")
        else:
            lines.append("  Capabilities: Read-only (or no repos to probe)")
        privileges["summary"] = "\n".join(lines)
    else:
        privileges["summary"] = (
            "ACCOUNT TOKEN – Valid but no organizations found. "
            "The user may not belong to any Codacy organization."
        )

    return privileges


def _probe_repo_access(token, provider_code, org_name, repo_name,
                       org_entry, privileges):
    """Probe a single repo to check analysis, issues, and token management."""
    # Analysis
    resp = _get(
        f"/analysis/organizations/{provider_code}/{org_name}"
        f"/repositories/{repo_name}",
        token,
    )
    if resp.status_code == 200:
        privileges["can_view_analysis"] = True
        org_entry["permissions"]["view_analysis"] = True

    # Search issues
    resp = _post(
        f"/analysis/organizations/{provider_code}/{org_name}"
        f"/repositories/{repo_name}/issues/search",
        token,
        json_body={"limit": 1},
    )
    if resp.status_code == 200:
        privileges["can_search_issues"] = True
        org_entry["permissions"]["search_issues"] = True

    # Token management (list repo tokens)
    resp = _get(
        f"/organizations/{provider_code}/{org_name}"
        f"/repositories/{repo_name}/tokens",
        token,
    )
    if resp.status_code == 200:
        privileges["can_manage_tokens"] = True
        org_entry["permissions"]["manage_tokens"] = True


# ── Pretty printer ────────────────────────────────────────────────────────
def print_report(index: int, key: str, validity: dict, privileges: dict | None):
    sep = "=" * 60
    print(f"\n{sep}")
    print(f"  KEY #{index}: {mask_key(key)}")
    print(sep)

    if not validity["valid"]:
        print(f"  Status : INVALID")
        print(f"  Error  : {validity['error']}")
        print(sep)
        return

    print(f"  Status     : VALID")
    print(f"  Token Type : {validity['token_type'].upper()}")
    print()

    if privileges:
        print(f"  {privileges['summary']}")
        print()

        # Show organizations & repos
        for org in privileges.get("organizations", []):
            print(f"  Organization: {org['name']} ({org['provider']})")
            print(f"    Role: {org['role']}")
            if org["repositories"]:
                print(f"    Repositories ({len(org['repositories'])}):")
                for repo in org["repositories"]:
                    print(f"      - {repo}")
            if org["permissions"]:
                print(f"    Permissions: {', '.join(org['permissions'].keys())}")
            print()

    print(sep)


# ── Main ──────────────────────────────────────────────────────────────────
def main():
    keys = API_KEYS

    # Allow passing keys via command-line arguments
    if len(sys.argv) > 1:
        keys = sys.argv[1:]

    # Interactive mode: prompt user to paste keys if none provided
    if not keys:
        print("No API keys configured. Enter them below (one per line).")
        print("Press Enter on an empty line when done:\n")
        while True:
            try:
                line = input("  API key: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                break
            keys.append(line)

    if not keys:
        print("No API keys provided. Exiting.")
        sys.exit(1)

    # Sanitize all keys (strip quotes, whitespace, non-ASCII chars)
    keys = [sanitize_key(k) for k in keys]
    keys = [k for k in keys if k]

    print(f"\nChecking {len(keys)} API key(s)...\n")

    for i, key in enumerate(keys, start=1):
        print(f"[{i}/{len(keys)}] Checking {mask_key(key)} ...")

        validity = check_key_validity(key)

        privileges = None
        if validity["valid"]:
            privileges = discover_privileges(key, validity["token_type"])

        print_report(i, key, validity, privileges)

    print("\nDone.")


if __name__ == "__main__":
    main()
