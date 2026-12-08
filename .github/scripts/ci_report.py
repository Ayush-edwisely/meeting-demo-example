"""Build the CI report: report.md (PR comment + job summary) and slack.json (Slack webhook).

Usage: python3 ci_report.py <reports-dir>
Reads JUnit XML from <reports-dir>/report-<suite>/ (uploaded by each job) and the job
results from env NEEDS (toJSON(needs)). Stdlib only.
Self-check: python3 ci_report.py --selftest
"""
import json
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SUITES = [
    ("backend", "Backend · pytest (unit + API)"),
    ("frontend", "Frontend · build + Storybook"),
    ("e2e", "E2E · Playwright"),
]
ICON = {"success": "✅", "failure": "❌", "cancelled": "🚫", "skipped": "⏭️"}


def parse_junit(path):
    """Return (total, failed, skipped, seconds, [(test, message)])."""
    total = failed = skipped = 0
    seconds = 0.0
    failures = []
    for case in ET.parse(path).getroot().iter("testcase"):
        total += 1
        seconds += float(case.get("time") or 0)
        bad = case.find("failure")
        if bad is None:
            bad = case.find("error")
        if bad is not None:
            failed += 1
            message = (bad.get("message") or bad.text or "").strip().splitlines()
            failures.append((case.get("name"), message[0][:200] if message else ""))
        elif case.find("skipped") is not None:
            skipped += 1
    return total, failed, skipped, seconds, failures


def collect(reports_dir):
    """Per artifact (report-backend, report-e2e-webkit, ...): parsed JUnit totals."""
    rows = {}
    for xml in sorted(Path(reports_dir).glob("report-*/*.xml")):
        rows[xml.parent.name.removeprefix("report-")] = parse_junit(xml)
    return rows


def overall(results):
    ran = [r for r in results.values() if r != "skipped"]
    if "failure" in ran:
        return "failure"
    if "cancelled" in ran:
        return "cancelled"
    return "success"


def build(needs, junit, env, coverage_md=""):
    results = {key: needs.get(key, {}).get("result", "skipped") for key, _ in SUITES}
    status = overall(results)
    sha = env.get("SHA", "")[:7]
    pr = env.get("PR", "")
    title = env.get("PR_TITLE", "")
    run_url = env.get("RUN_URL", "")
    repo_url = env.get("REPO_URL", "")
    trigger = env.get("TRIGGER", "")
    word = {"success": "passed", "failure": "failed", "cancelled": "cancelled"}[status]

    lines = [
        f"## {ICON[status]} CI {word}",
        f"Triggered by {trigger} · commit `{sha}` · [view run]({run_url})",
        "",
        "| Suite | Result | Tests | Failed | Skipped | Time |",
        "|---|---|--:|--:|--:|--:|",
    ]
    all_failures = []
    for key, label in SUITES:
        parts = [k for k in junit if k == key or k.startswith(key + "-")]
        if not parts:
            lines.append(f"| {label} | {ICON[results[key]]} {results[key]} | | | | |")
            continue
        for part in parts:
            total, failed, skipped, seconds, failures = junit[part]
            name = label if part == key else f"{label} ({part.removeprefix(key + '-')})"
            result = "failure" if failed else results[key]
            lines.append(f"| {name} | {ICON[result]} {result} | {total} | {failed} | {skipped} | {seconds:.1f}s |")
            all_failures += [(name, test, msg) for test, msg in failures]

    if all_failures:
        lines += ["", "### Failed tests"]
        lines += [f"- **{suite}** › `{test}`: {msg}" for suite, test, msg in all_failures[:15]]
        if len(all_failures) > 15:
            lines.append(f"- … and {len(all_failures) - 15} more, see the run.")
    if coverage_md:
        lines += ["", "<details><summary>Backend coverage</summary>", "", coverage_md.strip(), "", "</details>"]
    lines += ["", "<sub>Comment `BACKEND`, `FRONTEND` or `ALL` on this PR to run the suites again.</sub>"]
    report_md = "\n".join(lines) + "\n"

    def esc(text):  # Slack mrkdwn escaping
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    pr_link = f"<{repo_url}/pull/{pr}|PR #{pr}: {esc(title)}>" if pr else f"<{repo_url}/commit/{env.get('SHA', '')}|{sha}>"
    suite_lines = "\n".join(f"{ICON[results[k]]} {label}: {results[k]}" for k, label in SUITES)
    failed_lines = "\n".join(f"• {esc(s)} › `{esc(t)}`" for s, t, _ in all_failures[:5])
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": f"{ICON[status]} CI {word}"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"{pr_link}\nTriggered by {esc(trigger.replace('`', ''))} · `{sha}`"}},
        {"type": "section", "text": {"type": "mrkdwn", "text": suite_lines}},
    ]
    if failed_lines:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"*Failed tests*\n{failed_lines}"}})
    blocks.append({"type": "actions", "elements": [
        {"type": "button", "text": {"type": "plain_text", "text": "View run"}, "url": run_url},
        *([{"type": "button", "text": {"type": "plain_text", "text": "Open PR"}, "url": f"{repo_url}/pull/{pr}"}] if pr else []),
    ]})
    slack = {"text": f"CI {word}: {title or sha}", "blocks": blocks}
    return report_md, slack


def selftest():
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        for name, body in {
            "report-backend": '<testsuites><testsuite><testcase name="a" time="1"/><testcase name="b" time="2"><failure message="boom"/></testcase></testsuite></testsuites>',
            "report-e2e-webkit": '<testsuite><testcase name="c" time="0.5"><skipped/></testcase></testsuite>',
        }.items():
            Path(d, name).mkdir()
            Path(d, name, "junit.xml").write_text(body)
        junit = collect(d)
    assert junit["backend"][:4] == (2, 1, 0, 3.0), junit
    assert junit["e2e-webkit"][:3] == (1, 0, 1), junit
    needs = {"backend": {"result": "failure"}, "frontend": {"result": "skipped"}, "e2e": {"result": "skipped"}}
    md, slack = build(needs, junit, {"PR": "7", "PR_TITLE": "a<b", "SHA": "abcdef123", "TRIGGER": "`BACKEND` comment by @me"})
    assert "❌ CI failed" in md and "`b`: boom" in md and "(webkit)" in md, md
    assert "PR #7: a&lt;b" in json.dumps(slack), slack
    assert overall({"backend": "success", "frontend": "skipped", "e2e": "skipped"}) == "success"
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit()
    reports = sys.argv[1] if len(sys.argv) > 1 else "reports"
    coverage = Path(reports, "report-backend", "coverage.md")
    md, slack = build(
        json.loads(os.environ.get("NEEDS", "{}")),
        collect(reports),
        os.environ,
        coverage.read_text() if coverage.exists() else "",
    )
    Path("report.md").write_text(md)
    Path("slack.json").write_text(json.dumps(slack, ensure_ascii=False))
    print(md)
