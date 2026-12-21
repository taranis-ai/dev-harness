#!/usr/bin/env python3
"""Create a deterministic, self-contained demo environment for VHS recordings."""
from __future__ import annotations

import stat
import subprocess
import tempfile
from pathlib import Path

DEMO_ROOT = Path(tempfile.mkdtemp())
REMOTE_DIR = DEMO_ROOT / 'remote'
REPO_DIR = DEMO_ROOT / 'demo-app'
BIN_DIR = DEMO_ROOT / 'bin'
CONFIG_DIR = DEMO_ROOT / 'config'


def git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(['git', '-C', str(cwd), *args], text=True).strip()


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding='utf-8')
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main() -> None:
    for directory in (REMOTE_DIR, BIN_DIR, CONFIG_DIR / 'dev-harness'):
        directory.mkdir(parents=True, exist_ok=True)

    # 1. Create a realistic sample repo with a clean security/correctness bug on PR #42.
    git(DEMO_ROOT, 'init', '-b', 'main', str(REMOTE_DIR))
    git(REMOTE_DIR, 'config', 'user.name', 'Demo Dev')
    git(REMOTE_DIR, 'config', 'user.email', 'demo@example.com')
    (REMOTE_DIR / 'auth.py').write_text(
        'from datetime import datetime, timezone\n'
        '\n'
        'def is_session_valid(session: dict) -> bool:\n'
        '    return bool(session.get("user_id"))\n',
        encoding='utf-8',
    )
    git(REMOTE_DIR, 'add', 'auth.py')
    git(REMOTE_DIR, 'commit', '-m', 'Initial session helper')

    git(REMOTE_DIR, 'switch', '-c', 'feat/session-expiry')
    (REMOTE_DIR / 'auth.py').write_text(
        'from datetime import datetime, timezone\n'
        '\n'
        'def is_session_valid(session: dict) -> bool:\n'
        '    if not session.get("user_id"):\n'
        '        return False\n'
        '    expires_at = session.get("expires_at")\n'
        '    return expires_at is not None\n',
        encoding='utf-8',
    )
    git(REMOTE_DIR, 'commit', '-am', 'Check session expiration field')
    pr_head = git(REMOTE_DIR, 'rev-parse', 'HEAD')
    git(REMOTE_DIR, 'update-ref', 'refs/pull/42/head', pr_head)
    git(REMOTE_DIR, 'switch', 'main')

    git(DEMO_ROOT, 'clone', str(REMOTE_DIR), str(REPO_DIR))
    origin = 'https://github.com/example/demo-app.git'
    git(REPO_DIR, 'remote', 'set-url', 'origin', origin)
    git(REPO_DIR, 'config', f'url.{REMOTE_DIR.as_uri()}.insteadOf', origin)
    git(REPO_DIR, 'fetch', 'origin', 'main')

    (DEMO_ROOT / 'pr_head.txt').write_text(pr_head, encoding='utf-8')

    # 2. Write minimal personal config.yaml.
    (CONFIG_DIR / 'dev-harness' / 'config.yaml').write_text(
        'default_provider: agy\n'
        'default_model: gemini-4-neon-medium\n',
        encoding='utf-8',
    )

    # 3. Write stub agy provider that speaks the exact dev-harness schemas.
    agy_stub = '''#!/usr/bin/env python3
import json
import sys
import time
from pathlib import Path

time.sleep(1.6)
prompt = sys.stdin.read()

FINDING = {
    "category": "security",
    "path": "auth.py",
    "line": 7,
    "severity": "high",
    "title": "Expired sessions are still accepted",
    "evidence": "A timestamp in the past still passes `expires_at is not None`.",
    "recommendation": "Return `expires_at is not None and expires_at > datetime.now(timezone.utc)`.",
}

if "# Fix the assigned findings" in prompt:
    auth_path = Path("auth.py")
    auth_path.write_text(
        'from datetime import datetime, timezone\\n'
        '\\n'
        'def is_session_valid(session: dict) -> bool:\\n'
        '    if not session.get("user_id"):\\n'
        '        return False\\n'
        '    expires_at = session.get("expires_at")\\n'
        '    return expires_at is not None and expires_at > datetime.now(timezone.utc)\\n',
        encoding="utf-8",
    )
    print(json.dumps({
        "summary": "Enforced UTC expiration check in auth.py:is_session_valid().",
        "fixes": [{
            "finding_number": 1,
            "status": "fixed",
            "explanation": "Compared expires_at against datetime.now(timezone.utc).",
        }],
    }))
elif "# Decide what needs action" in prompt:
    if '"findings": []' in prompt or "Consolidated stage-1 findings (0)" in prompt or "Findings (0)" in prompt or "\\n{}\\n" in prompt:
        print(json.dumps({
            "scope_summary": "Change is tightly scoped and ready to ship.",
            "decisions": [],
            "out_of_scope_changes": [],
            "follow_up_issues": [],
        }))
    else:
        print(json.dumps({
            "scope_summary": "Session expiry has one blocking bug.",
            "decisions": [{
                "finding_number": 1,
                "disposition": "fix_now",
                "reason": "Reject expired sessions before granting access.",
            }],
            "out_of_scope_changes": [],
            "follow_up_issues": [],
        }))
elif "Check each numbered previous finding" in prompt:
    fixed = "datetime.now(timezone.utc)" in Path("auth.py").read_text(encoding="utf-8")
    if fixed:
        print(json.dumps({
            "summary": "Verified fix against auth.py.",
            "findings": [],
            "assessments": [{
                "number": 1,
                "status": "addressed",
                "evidence": "auth.py:7 now verifies `expires_at > datetime.now(timezone.utc)`.",
            }],
        }))
    else:
        print(json.dumps({
            "summary": "Expiration comparison is still missing.",
            "findings": [FINDING],
            "assessments": [{
                "number": 1,
                "status": "still_open",
                "evidence": "auth.py:7 still only checks `expires_at is not None`.",
                "current_finding": 1,
            }],
        }))
else:
    fixed = "datetime.now(timezone.utc)" in Path("auth.py").read_text(encoding="utf-8")
    review = {
        "summary": "Reviewed session validation diff in auth.py.",
        "findings": [] if fixed else [FINDING],
    }
    if "Unresolved root comment IDs" in prompt:
        review["thread_assessments"] = [
            {"comment_id": 101, "status": "still_open", "current_finding": 1,
             "evidence": "auth.py:7 accepts past timestamps."},
            {"comment_id": 102, "status": "addressed",
             "evidence": "auth.py:4 rejects sessions without a user ID."},
        ]
    print(json.dumps(review))
'''
    write_executable(BIN_DIR / 'agy', agy_stub)

    # 4. Write stub gh CLI for PR metadata, diff ranges, and interactive publish.
    gh_stub = f'''#!/usr/bin/env python3
import json
import sys
from pathlib import Path

args = sys.argv[1:]
pr_head = Path("{DEMO_ROOT / 'pr_head.txt'}").read_text(encoding="utf-8").strip()
comments = [
    {{"node_id": "R101", "id": 101, "path": "auth.py", "line": 7, "body": "Reject expired sessions."}},
    {{"node_id": "R102", "id": 102, "path": "auth.py", "original_line": 4, "body": "Reject missing user IDs."}},
]

if "--method" in args and "POST" in args:
    endpoint = args[args.index("POST") + 1]
    if endpoint.endswith("/reviews"):
        print(json.dumps({{"id": 9001, "html_url": "https://github.com/example/demo-app/pull/42#pullrequestreview-9001"}}))
    elif endpoint.endswith("/comments"):
        print(json.dumps({{"id": 9002, "html_url": "https://github.com/example/demo-app/pull/42#issuecomment-9002"}}))
    else:
        print(json.dumps({{"number": 43, "id": 9003, "html_url": "https://github.com/example/demo-app/issues/43"}}))
    sys.exit(0)

endpoint = args[1] if len(args) > 1 else ""
if endpoint == "graphql":
    query = " ".join(args)
    if "reviewThreads" in query:
        print(json.dumps([{{
            "data": {{
                "repository": {{
                    "pullRequest": {{
                        "title": "Enforce session expiration",
                        "body": "Ensure expired sessions are rejected.",
                        "url": "https://github.com/example/demo-app/pull/42",
                        "headRefOid": pr_head,
                        "closingIssuesReferences": {{"nodes": []}},
                        "reviewThreads": {{
                            "nodes": [
                                {{"isResolved": False, "isOutdated": "line" not in comment,
                                 "comments": {{"nodes": [{{"id": comment["node_id"], "state": "SUBMITTED"}}]}}}}
                                for comment in comments
                            ],
                            "pageInfo": {{"hasNextPage": False, "endCursor": None}},
                        }},
                    }}
                }}
            }}
        }}]))
    else:
        print(json.dumps([{{
            "data": {{
                "repository": {{
                    "open": {{"nodes": [], "pageInfo": {{"hasNextPage": False, "endCursor": None}}}},
                    "recently_closed": {{"nodes": []}},
                }}
            }}
        }}]))
elif endpoint.endswith("/pulls/42"):
    print(json.dumps([{{"head": {{"sha": pr_head}}}}]))
elif "/pulls/42/comments" in endpoint:
    print(json.dumps([comments]))
elif "/pulls/42/files" in endpoint:
    print(json.dumps([[{{
        "filename": "auth.py",
        "status": "modified",
        "blob_url": f"https://github.com/example/demo-app/blob/{{pr_head}}/auth.py",
        "patch": "@@ -3,2 +3,5 @@\\n def is_session_valid(session: dict) -> bool:\\n-    return bool(session.get(\\"user_id\\"))\\n+    if not session.get(\\"user_id\\"):\\n+        return False\\n+    expires_at = session.get(\\"expires_at\\")\\n+    return expires_at is not None",
    }}]]))
else:
    print(json.dumps([]))
'''
    write_executable(BIN_DIR / 'gh', gh_stub)
    print(DEMO_ROOT)


if __name__ == '__main__':
    main()
