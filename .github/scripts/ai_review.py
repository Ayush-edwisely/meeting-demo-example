"""AI code review for a pull request: inline comments + a summary, posted as one PR review.

Talks to any OpenAI-compatible chat API, so the provider is a setting:
    AI_BASE_URL  default http://localhost:11434/v1 (local Ollama; the diff never leaves this machine)
                 OpenRouter https://openrouter.ai/api/v1 · Groq https://api.groq.com/openai/v1
                 Gemini https://generativelanguage.googleapis.com/v1beta/openai
    AI_MODEL     default qwen2.5-coder:7b
    AI_API_KEY   needed by hosted providers, not by Ollama
    AI_MAX_DIFF_CHARS  default 8000 (fits a 4096-token context); raise for bigger contexts
GitHub: GH_TOKEN, GITHUB_REPOSITORY, PR, SHA (set by the workflow).
The review rules live in .github/ai-review-prompt.md. Stdlib only.

    python3 ai_review.py                   # review PR $PR and post the review
    python3 ai_review.py --dry-run x.diff  # review a local diff, print instead of posting
    python3 ai_review.py --selftest
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROMPT_FILE = Path(__file__).resolve().parents[1] / "ai-review-prompt.md"
SKIP = re.compile(r"package-lock\.json$|\.lock$|\.min\.js$|\.(svg|png|jpe?g)$|(^|/)dist/|storybook-static/")
# ~8k chars fits Ollama's default 4096-token context with the prompt and reply. Raise it with a bigger
# context (Ollama app → Settings → Context length) or a hosted model.
# ponytail: one request per PR; split per file if big PRs keep getting truncated.
MAX_DIFF_CHARS = int(os.environ.get("AI_MAX_DIFF_CHARS", "8000"))

# Deterministic secret scan on added lines: a small model can miss a key, a regex will not.
# Found values are masked before the diff goes to the model, so a hosted provider never sees them.
SECRET_PATTERNS = [
    ("AWS access key", r"AKIA[0-9A-Z]{16}"),
    ("Private key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})"),
    ("Slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    ("Slack webhook URL", r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+"),
    ("API key", r"\bsk-[A-Za-z0-9_-]{20,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("Groq API key", r"\bgsk_[A-Za-z0-9]{20,}"),
    ("Hard-coded credential",
     r"""(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b["']?\s*[:=]\s*["'][^"'\s]{8,}["']"""),
]
ENV_FILE = re.compile(r"(^|/)\.env(\.local|\.prod|\.production)?$")
SECRET_WHY = ("Anyone who can read this repo, its forks or CI logs can use it, and it stays in git history. "
              "Remove it, rotate it now, and load it from an environment variable or the secret store.")
SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
ICON = {"CRITICAL": "🛑", "HIGH": "🔴", "MEDIUM": "🟠", "LOW": "🟡"}

OUTPUT_CONTRACT = """
The diff below shows each new-file line as `<line number> + code` (added) or `<line number>   code` (unchanged).
Removed lines start with `-` and have no number: that code is gone, so never report issues in it.
Only report problems that exist in the new code. Use the line numbers for "line".

Reply with JSON only, no prose and no markdown fences, exactly in this shape:
{"summary": "2-4 sentence overall review",
 "findings": [{"path": "backend/services.py", "line": 47, "severity": "HIGH",
               "title": "short title", "why": "why it matters", "suggestion": "corrected code or empty string"}]}
"""


def number_diff(diff):
    """Annotate a unified diff with new-file line numbers.

    Returns (annotated_text, {path: {new-file line: code}}) for the commentable lines. Lockfiles and build output are skipped.
    """
    out, commentable = [], {}
    path, new_line, skip = None, 0, False
    for raw in diff.splitlines():
        if raw.startswith("diff --git"):
            path, skip = None, False
            continue
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None  # None for deleted files
            skip = path is None or bool(SKIP.search(path))
            if not skip:
                out.append(f"\n### {path}")
                commentable.setdefault(path, {})
            continue
        if skip or path is None or raw.startswith(("--- ", "index ", "new file", "deleted file", "similarity", "rename")):
            continue
        if raw.startswith("@@"):
            new_line = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw).group(1))
            out.append(raw)
        elif raw.startswith("+"):
            out.append(f"{new_line:>5} + {raw[1:]}")
            commentable[path][new_line] = raw[1:]
            new_line += 1
        elif raw.startswith("-"):
            out.append(f"      - {raw[1:]}")
        elif raw.startswith(" "):
            out.append(f"{new_line:>5}   {raw[1:]}")
            commentable[path][new_line] = raw[1:]
            new_line += 1
    return "\n".join(out).strip(), commentable


def scan_secrets(text):
    """Find secrets on added lines of number_diff() output. Returns (findings, text with the values masked)."""
    findings, out, path = [], [], None
    for row in text.splitlines():
        if row.startswith("### "):
            path = row[4:]
            if ENV_FILE.search(path):
                findings.append({"path": path, "line": 1, "severity": "CRITICAL", "title": ".env file committed",
                                 "why": SECRET_WHY, "suggestion": ""})
        added = re.match(r"^\s*(\d+) \+ ", row)
        if added:
            for name, pattern in SECRET_PATTERNS:
                for value in {m.group(0) for m in re.finditer(pattern, row)}:
                    row = row.replace(value, value[:4] + "…[redacted]")
                    findings.append({"path": path, "line": int(added.group(1)), "severity": "CRITICAL",
                                     "title": f"{name} committed", "why": SECRET_WHY, "suggestion": ""})
        out.append(row)
    return findings, "\n".join(out)


def parse_reply(text):
    """Pull the JSON object out of a model reply (tolerates fences and chatter around it)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"model reply has no JSON object: {text[:200]!r}")
    data = json.loads(text[start:end + 1])
    findings = []
    for f in data.get("findings") or []:
        try:
            line = int(f.get("line"))
        except (TypeError, ValueError):
            line = 0
        sev = str(f.get("severity", "LOW")).upper()
        findings.append({
            "path": str(f.get("path", "")).removeprefix("b/").strip(),
            "line": line,
            "severity": sev if sev in SEVERITIES else "LOW",
            "title": str(f.get("title", "")).strip() or "Issue",
            "why": str(f.get("why", "")).strip(),
            "suggestion": str(f.get("suggestion", "")).strip(),
        })
    findings.sort(key=lambda f: SEVERITIES.index(f["severity"]))
    return str(data.get("summary", "")).strip(), findings


def build_review(summary, findings, commentable, model, truncated):
    """GitHub review payload: findings on diff lines go inline, the rest into the review body."""
    def comment_body(f):
        text = f"{ICON[f['severity']]} **{f['severity']}** · {f['title']}\n\n{f['why']}"
        if f["suggestion"]:
            text += f"\n\n```\n{f['suggestion']}\n```"
        return text

    # Small models sometimes "fix" a line into exactly what it already says: drop those.
    same = lambda a, b: " ".join(a.split()) == " ".join(b.split())
    findings = [f for f in findings
                if not (f["suggestion"] and same(f["suggestion"], commentable.get(f["path"], {}).get(f["line"], "")))]
    inline = [f for f in findings if f["line"] in commentable.get(f["path"], {})]
    elsewhere = [f for f in findings if f not in inline]
    counts = " · ".join(f"{ICON[s]} {sum(f['severity'] == s for f in findings)} {s.lower()}"
                        for s in SEVERITIES if any(f["severity"] == s for f in findings))
    body = [f"## 🤖 AI code review · `{model}`", "", summary or "_No summary._", ""]
    body.append(f"**Findings:** {counts}" if findings else "**No issues found.**")
    if elsewhere:
        body += ["", "**Not on a changed line:**"]
        body += [f"- `{f['path']}:{f['line']}` {comment_body(f).splitlines()[0]}: {f['why']}" for f in elsewhere]
    if truncated:
        body += ["", f"_Diff was longer than {MAX_DIFF_CHARS:,} characters; only the first part was reviewed._"]
    body += ["", "<sub>Advisory only: it does not block the merge. A human still approves.</sub>"]
    return {
        "event": "COMMENT",
        "body": "\n".join(body),
        "comments": [{"path": f["path"], "line": f["line"], "side": "RIGHT", "body": comment_body(f)} for f in inline],
    }


def http(url, payload=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read().decode()


def github(path, payload=None, accept="application/vnd.github+json"):
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    return http(f"{api}/repos/{os.environ['GITHUB_REPOSITORY']}{path}", payload,
                {"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": accept})


def ask_model(diff_text):
    base = os.environ.get("AI_BASE_URL", "http://localhost:11434/v1").rstrip("/")
    model = os.environ.get("AI_MODEL", "qwen2.5-coder:7b")
    headers = {"Authorization": f"Bearer {os.environ['AI_API_KEY']}"} if os.environ.get("AI_API_KEY") else {}
    reply = http(f"{base}/chat/completions", {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": PROMPT_FILE.read_text() + OUTPUT_CONTRACT},
            {"role": "user", "content": f"Review this pull request diff:\n\n{diff_text}"},
        ],
    }, headers, timeout=900)
    return model, json.loads(reply)["choices"][0]["message"]["content"]


def review(diff):
    """Returns (review payload, number of secrets found), or (None, 0) if nothing is reviewable."""
    text, commentable = number_diff(diff)
    if not text:
        return None, 0
    secrets, text = scan_secrets(text)
    truncated = len(text) > MAX_DIFF_CHARS
    model, reply = ask_model(text[:MAX_DIFF_CHARS])
    summary, findings = parse_reply(reply)
    flagged = {(f["path"], f["line"]) for f in secrets}
    findings = secrets + [f for f in findings if (f["path"], f["line"]) not in flagged]
    return build_review(summary, findings, commentable, model, truncated), len(secrets)


def selftest():
    diff = """diff --git a/backend/services.py b/backend/services.py
--- a/backend/services.py
+++ b/backend/services.py
@@ -44,4 +44,4 @@ class TodoService:
         todo = self.repository.find_by_id(todo_id)
-        todo.completed = not todo.completed
+        todo.completed = True
         updated_todo = self.repository.save(todo)
diff --git a/frontend/package-lock.json b/frontend/package-lock.json
--- a/frontend/package-lock.json
+++ b/frontend/package-lock.json
@@ -1,1 +1,1 @@
-old
+new
"""
    text, commentable = number_diff(diff)
    assert set(commentable["backend/services.py"]) == {44, 45, 46} and len(commentable) == 1, commentable
    assert "   45 +         todo.completed = True" in text and "package-lock" not in text, text

    reply = 'Sure!\n```json\n{"summary": "Toggle is broken.", "findings": [' \
            '{"path": "backend/services.py", "line": "45", "severity": "high", "title": "Toggle never un-completes", "why": "Always True.", "suggestion": "todo.completed = not todo.completed"},' \
            '{"path": "backend/main.py", "line": 3, "severity": "weird", "title": "Off-diff", "why": "x", "suggestion": ""}]}\n```'
    summary, findings = parse_reply(reply)
    assert summary == "Toggle is broken." and findings[0]["line"] == 45 and findings[0]["severity"] == "HIGH"
    assert findings[1]["severity"] == "LOW"

    payload = build_review(summary, findings, commentable, "m", truncated=False)
    assert [c["line"] for c in payload["comments"]] == [45], payload
    assert "`backend/main.py:3`" in payload["body"] and payload["event"] == "COMMENT"

    # A "fix" identical to the current line is a false positive and is dropped.
    echo = [{**findings[0], "suggestion": "  todo.completed =  True "}]
    assert build_review("", echo, commentable, "m", False)["comments"] == []

    hook = "https://hooks.slack.com/" + "services/T0000/B0000/abcdefghijklmnop"  # split so this file is not flagged
    leaky = f"""diff --git a/backend/notify.py b/backend/notify.py
--- /dev/null
+++ b/backend/notify.py
@@ -0,0 +1,3 @@
+WEBHOOK = "{hook}"
+password = os.environ["DB_PASSWORD"]
+api_key = "{"abcd1234" + "efgh5678"}"
diff --git a/backend/.env b/backend/.env
--- /dev/null
+++ b/backend/.env
@@ -0,0 +1,1 @@
+X=1
diff --git a/frontend/.env.example b/frontend/.env.example
--- a/frontend/.env.example
+++ b/frontend/.env.example
@@ -1,1 +1,1 @@
 password = "{"not-added" + "-so-ignored"}"
"""
    secrets, masked = scan_secrets(number_diff(leaky)[0])
    assert [(f["path"], f["line"], f["title"]) for f in secrets] == [
        ("backend/notify.py", 1, "Slack webhook URL committed"),
        ("backend/notify.py", 3, "Hard-coded credential committed"),
        ("backend/.env", 1, ".env file committed"),
    ], secrets
    assert hook not in masked and "abcd1234efgh5678" not in masked and "http…[redacted]" in masked, masked
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif sys.argv[1:2] == ["--dry-run"]:
        payload, secrets = review(Path(sys.argv[2]).read_text())
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        print(f"secrets found: {secrets}")
    else:
        pr, sha = os.environ["PR"], os.environ["SHA"]
        payload, secrets = review(github(f"/pulls/{pr}", accept="application/vnd.github.diff"))
        if payload is None:
            print("Nothing reviewable in this diff (only lockfiles or build output).")
            sys.exit()
        payload["commit_id"] = sha
        try:
            github(f"/pulls/{pr}/reviews", payload)
        except urllib.error.HTTPError as err:
            # GitHub rejects the whole review if any inline line is invalid: fall back to body only.
            print(f"Inline review rejected ({err.code}: {err.read().decode()[:300]}); posting summary only.")
            lines = [f"- `{c['path']}:{c['line']}` {c['body']}" for c in payload.pop("comments")]
            payload["body"] += "\n\n**Findings:**\n" + "\n".join(lines)
            github(f"/pulls/{pr}/reviews", payload)
        print(f"Posted AI review with {len(payload.get('comments', []))} inline comments.")
        if secrets:
            print(f"::error::{secrets} secret(s) found in this PR. See the review comments; rotate them.")
            sys.exit(1)
