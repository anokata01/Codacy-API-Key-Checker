# Codacy API Key Checker

A Python tool that validates Codacy API keys and discovers their privileges, scope, and accessible resources.

## What It Does

1. **Validates API keys** - Checks if each key is active and authenticates successfully.
2. **Detects token type** - Identifies whether the key is an **Account token** (full access) or a **Project token** (single-repo access).
3. **Discovers privileges** - Probes the Codacy API to determine:
   - Which git providers the key has access to (GitHub, GitLab, Bitbucket, etc.)
   - Which organizations and repositories are accessible
   - What capabilities the key has (view analysis, search issues, list people, manage tokens)

## Requirements

- Python 3.10+
- `requests` library

## Setup

```bash
# Create a virtual environment
python3 -m venv .venv

# Activate it
source .venv/bin/activate        # macOS / Linux
.venv\Scripts\activate           # Windows

# Install dependencies
pip install requests
```

## Usage

There are three ways to provide your API keys:

### Option 1: Interactive Mode (Recommended)

Run the script with no arguments and paste your keys when prompted:

```bash
python "Check Codacy API.py"
```

```
No API keys configured. Enter them below (one per line).
Press Enter on an empty line when done:

  API key: paste-your-first-key-here
  API key: paste-your-second-key-here
  API key:
```

### Option 2: Command-Line Arguments

Pass keys directly as arguments:

```bash
python "Check Codacy API.py" YOUR_API_KEY_1 YOUR_API_KEY_2
```

### Option 3: Hardcode in the Script

Edit the `API_KEYS` list at the top of `Check Codacy API.py`:

```python
API_KEYS: list[str] = [
    "your-api-key-1",
    "your-api-key-2",
]
```

> **Warning:** Do not commit real API keys to version control. Use Option 1 or 2 for security.

## Example Output

```
Checking 2 API key(s)...

[1/2] Checking abc123...wxyz ...

============================================================
  KEY #1: abc123...wxyz
============================================================
  Status     : VALID
  Token Type : ACCOUNT

  ACCOUNT TOKEN - Full account-level access.
  Providers : GitHub Cloud
  Orgs      : 1
  Repos     : 34
  Capabilities: List People, View Analysis, Search Issues

  Organization: MyOrg (GitHub Cloud)
    Role: admin
    Repositories (34):
      - repo-one
      - repo-two
      - ...
    Permissions: view_analysis, search_issues, list_people

============================================================
```

For an **invalid key**, the output looks like:

```
============================================================
  KEY #2: badkey...1234
============================================================
  Status : INVALID
  Error  : HTTP 401: {"message":"Bad credentials",...}
============================================================
```

## Token Types

| Type | Scope | Header Used |
|------|-------|-------------|
| **Account Token** | All orgs and repos the user has access to | `api-token` |
| **Project Token** | Single repository only | `project-token` |

## Capabilities Checked

| Capability | What It Means |
|------------|---------------|
| **View Analysis** | Can read code analysis results and quality metrics |
| **Search Issues** | Can query code issues (bugs, vulnerabilities, code smells) |
| **List People** | Can view organization members |
| **Manage Tokens** | Can list/create repository API tokens |

## Supported Git Providers

- GitHub Cloud (`gh`)
- GitHub Enterprise (`ghe`)
- GitLab Cloud (`gl`)
- GitLab Enterprise (`gle`)
- Bitbucket Cloud (`bb`)
- Bitbucket Enterprise (`bbe`)

## API Reference

This tool uses the [Codacy API v3](https://docs.codacy.com/codacy-api/using-the-codacy-api/). Key endpoints probed:

- `GET /user/organizations/{provider}` - List accessible organizations
- `GET /organizations/{provider}/{org}/repositories` - List repositories
- `GET /analysis/organizations/{provider}/{org}/repositories/{repo}` - View analysis
- `POST /analysis/.../issues/search` - Search issues
- `GET /organizations/.../repositories/{repo}/tokens` - List repo tokens
- `GET /organizations/{provider}/{org}/people` - List organization members

Rate limit: 2500 requests per 5 minutes per IP (Codacy Cloud).

