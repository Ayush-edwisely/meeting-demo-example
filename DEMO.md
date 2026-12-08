# Live demo runbook: Test Automation & CI/CD KT

Demo app: React 18 + Vite frontend, FastAPI + Peewee + SQLite backend.
CI: `.github/workflows/ci.yml` on the self-hosted runner (`runs-on: self-hosted`).

## Before the session (10 min)

```bash
# 1. Start the runner (separate terminal, leave it open)
cd ~/Desktop/Work/actions-runner && ./run.sh

# 2. Install everything once
cd ~/Desktop/Work/meeting-demo-example
(cd backend && uv venv && uv pip install -r requirements.txt)
(cd frontend && npm ci)
(cd e2e && uv run --with-requirements requirements.txt python -m playwright install chromium firefox webkit)

# 3. Load demo content (8 realistic todos)
(cd backend && uv run python seed.py)
```

Close anything on ports 8000, 5173, 6006, 8001 and 5175.

### One-time GitHub setup

1. **Merge the workflow to `main` first.** GitHub only runs comment-triggered (`issue_comment`) workflows from the
   default branch, so commenting `ALL` does nothing until `.github/workflows/ci.yml` is on `main`.
2. **Slack:** in Slack, create an app, turn on *Incoming Webhooks*, and add a webhook for your channel (e.g. `#ci-alerts`).
   Then in GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**,
   name it `SLACK_WEBHOOK_URL`, and paste the webhook URL. Or put `SLACK_WEBHOOK_URL=...` in `actions-runner/.env` and restart the runner. Without either, the Slack step is skipped with a notice.
3. **Fork PRs (public repo):** in **Settings → Actions → General**, set *Fork pull request workflows* to
   "Require approval for all external contributors", so no one else's code runs on your laptop.
4. **One required check:** in **Settings → Rules → Rulesets → New ruleset → New branch ruleset**, set
   *Enforcement status* to Active and *Target branches* to the default branch. Tick *Require a pull request before merging*
   and *Require status checks to pass*, then **Add checks** and type `ci/all-passed`. That status is pending while `ALL`
   runs, and turns green only if backend, frontend and every E2E browser passed. A new push leaves the new commit without
   the status, so the PR is blocked again until someone comments `ALL`.

## Demo flow

| Slide | Show | Command |
|---|---|---|
| 1–6 | The app with real content | `cd backend && uv run uvicorn main:app --port 8000` and `cd frontend && npm run dev`, then open http://localhost:5173 |
| 9–10 | pytest: API tests against a throwaway DB, plus a coverage gate | `cd backend && uv run pytest --cov=. --cov-fail-under=90` |
| 11 | Storybook: stories, interaction tests, a11y, 4 viewports | `cd frontend && npm run storybook` (open http://localhost:6006, then the **App/Todo List** stories, the Interactions and Accessibility tabs, and the viewport toolbar) |
| 11 | The same stories as tests | `cd frontend && npm run test:storybook` |
| 12–13 | Playwright on 3 engines | `cd e2e && uv run --with-requirements requirements.txt python -m pytest --browser chromium --browser firefox --browser webkit` (add `--headed --slowmo 300` so people can watch) |
| 17–18 | The pipeline as code | Open `.github/workflows/ci.yml` |
| 17, 25 | A pull request going red, then green | Follow "Break it live" below |
| 25 | Run CI on demand | Comment `ALL` on the PR. The bot reacts with 🚀 and the run starts |
| 25–26 | Report on the PR and in Slack | The bot's PR comment (results table, failed tests, coverage) and the Slack message with *View run* / *Open PR* buttons |

Running pytest does **not** wipe the seeded data: `backend/conftest.py` points tests at the test DB.
Re-run `uv run python seed.py` at any time to reset the demo content.

## Break it live (slide 14: "when a bug slips through")

Make a branch, introduce one of these bugs, push, open a PR, then comment `ALL` (CI only runs on comments):

1. **Backend logic bug** (caught by pytest and by E2E). In `backend/services.py`, `toggle_todo_completion`:
   `todo.completed = not todo.completed` becomes `todo.completed = True`.
   Result: `test_toggle_todo_completion` fails in "Backend · pytest". E2E is skipped because it `needs` the backend job.
2. **Accessibility regression** (caught by Storybook). In `frontend/src/App.jsx`, delete the line
   `aria-label={todo.title}` on the checkbox. Result: "Frontend · build + Storybook" fails on the axe `label` rule.
3. **Contrast regression** (caught by Storybook). On the "Add your first task above" line, change the colour `#64748b` back to `#cbd5e1`.

Show the red check on the PR, the failing test in the "Backend tests" or "Storybook tests" report, and the job summary.
Revert the change, push again, and comment `ALL`. The PR turns green.

## What the pipeline runs

```
plan      (starts on an `ALL` PR comment; nothing runs on push or merge)
backend   (pytest unit + API, 90% coverage gate, coverage table in job summary)
frontend  (vite build, Storybook tests: interactions + axe a11y + 360/768/1280/1920 viewports, Storybook preview artifact)
   └─> e2e matrix: chromium | firefox | webkit   (retry once; trace, screenshot and video uploaded on failure)
report    (PR comment + job summary + Slack message, even when a suite fails)
```

Not in this demo: AWS CodeBuild, Secrets Manager, AI review, and branch deploys (slides 19–23, 28). Those slides stay talk-only.
