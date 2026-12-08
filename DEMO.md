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

# 3. AI review: keep Ollama running (Ollama app, or `ollama serve`) with the model pulled
ollama pull qwen2.5-coder:7b
brew install trivy   # security scan used by CI

# 4. Load demo content (8 realistic todos)
(cd backend && uv run python seed.py)
```

Close anything on ports 8000, 5173, 6006, 8001 and 5175.

### One-time GitHub setup

1. **Merge the workflow to `main` first.** GitHub only runs comment-triggered (`issue_comment`) workflows from the
   default branch, so commenting `ALL` does nothing until `.github/workflows/ci.yml` is on `main`.
   Pushes to a PR run CI with the workflow from the PR branch, so branch off the latest `main`.
2. **Slack:** in Slack, create an app, turn on *Incoming Webhooks*, and add a webhook for your channel (e.g. `#ci-alerts`).
   Then in GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**,
   name it `SLACK_WEBHOOK_URL`, and paste the webhook URL. Or put `SLACK_WEBHOOK_URL=...` in `actions-runner/.env` and restart the runner. Without either, the Slack step is skipped with a notice.
3. **Fork PRs (public repo):** in **Settings → Actions → General**, set *Fork pull request workflows* to
   "Require approval for all external contributors", so no one else's code runs on your laptop.
4. **One required check:** in **Settings → Rules → Rulesets → New ruleset → New branch ruleset**, set
   *Enforcement status* to Active and *Target branches* to the default branch. Tick *Require a pull request before merging*
   and *Require status checks to pass*, then **Add checks** and type `ci/all-passed`. That status is pending while `ALL`
   runs, and turns green only if backend, frontend, security and every E2E browser passed. Each push to the PR runs CI
   again for the new commit (and cancels the run for the old one). Each suite also sets its own status
   (`ci/backend`, `ci/frontend`, `ci/security`, `ci/e2e-<browser>`) with its test counts, so the PR shows what failed.

## Demo flow

| Slide | Show | Command |
|---|---|---|
| 1–6 | The app with real content | `cd backend && uv run uvicorn main:app --port 8000` and `cd frontend && npm run dev`, then open http://localhost:5173 |
| 9–10 | pytest: API tests against a throwaway DB, plus a coverage gate | `cd backend && uv run pytest --cov=. --cov-fail-under=90` |
| 10 | API contract: `POST /api/todos` returns 201, a duplicate title returns 409, and the test checks the DB row | `backend/test_api.py`: `test_create_todo`, `test_rejects_duplicate_todo` |
| 11 | Storybook: stories, interaction tests, a11y, 4 viewports | `cd frontend && npm run storybook` (open http://localhost:6006, then the **App/Todo List** stories, the Interactions and Accessibility tabs, and the viewport toolbar) |
| 11 | The same stories as tests, plus visual regression (a screenshot per story, compared pixel by pixel) | `cd frontend && npm run test:storybook`. References: `frontend/src/__screenshots__/`. After an intended UI change: `npx vitest run --project=storybook --update` |
| 12 | Playwright on 3 engines, with reduced motion so animations do not slow tests | `cd e2e && uv run --with-requirements requirements.txt python -m pytest --browser chromium --browser firefox --browser webkit` (add `--headed --slowmo 300` so people can watch) |
| 17–18 | The pipeline as code, running on every PR push | Open `.github/workflows/ci.yml` (`pull_request` trigger, `concurrency` cancels stale runs) |
| 17, 25 | A pull request going red, then green | Follow "Break it live" below |
| 15 | Security scan | `trivy fs . --scanners vuln,secret,misconfig --severity HIGH,CRITICAL --ignore-unfixed` (prefix `DOCKER_CONFIG=/tmp/empty` if Docker Desktop is not installed). The PR comment lists findings under "Security findings" |
| 23 | AI code review | After `ALL`, the bot posts a review: a summary plus inline comments with severity and a suggested fix. Advisory only. Rules: `.github/ai-review-prompt.md` |
| 25 | Run CI on demand | Comment `ALL` on the PR. The bot reacts with 🚀 and the run starts |
| 25–26 | Report on the PR and in Slack | The bot's PR comment (results table, failed tests, coverage) and the Slack message with *View run* / *Open PR* buttons |

Running pytest does **not** wipe the seeded data: `backend/conftest.py` points tests at the test DB.
Re-run `uv run python seed.py` at any time to reset the demo content.

## Break it live (slide 14: "when a bug slips through")

Make a branch, introduce one of these bugs, push and open a PR. CI starts on the push; comment `ALL` to run it again:

1. **Backend logic bug** (caught by pytest and by E2E). In `backend/services.py`, `toggle_todo_completion`:
   `todo.completed = not todo.completed` becomes `todo.completed = True`.
   Result: `test_toggle_todo_completion` fails in "Backend · pytest". E2E is skipped because it `needs` the backend job.
2. **Accessibility regression** (caught by Storybook). In `frontend/src/App.jsx`, delete the line
   `aria-label={todo.title}` on the checkbox. Result: "Frontend · build + Storybook" fails on the axe `label` rule.
3. **Contrast regression** (caught by Storybook). On the "Add your first task above" line, change the colour `#64748b` back to `#cbd5e1`.
4. **Leaked secret** (caught by the AI review job's secret scan). In `backend/config/environment.py` add
   `API_KEY = "…"` with any made-up value of 8+ characters.
   Result: a 🛑 CRITICAL inline comment that never repeats the value, and "AI review" goes red.
5. **Skipping a layer** (caught by the AI review). Add a route in `backend/main.py` that queries `Todo.select()` directly
   instead of going through the controller and service. Result: a 🔴 HIGH "Direct database query in route handler" comment.
6. **Visual regression** (caught by Storybook screenshots). In `frontend/src/App.jsx`, change the header padding
   `padding: "20px 24px"` to `"24px 24px"`. Result: "Frontend · build + Storybook" fails with "pixels differ", and the
   `storybook-visual-diffs` artifact has the reference, actual and diff images.
7. **API contract break** (caught by pytest). In `backend/main.py`, remove `status_code=201` from the create route.
   Result: `test_create_todo` fails with `assert 200 == 201`.
8. **Vulnerable dependency** (caught by Trivy). `cd frontend && npm install --save-dev nanoid@3.3.11`.
   Result: "Security · Trivy" fails, `ci/all-passed` goes red, and the PR comment lists the nanoid CVEs with the fixed version.

Show the red `ci/...` status on the PR (its description has the test counts), the failed tests in the bot's PR comment,
and the job log. Revert the change and push again. The PR turns green.

## What the pipeline runs

```
plan      (starts on a push to a PR or an `ALL` PR comment; a new push cancels the old run; nothing runs on merge)
backend   (pytest unit + API, 90% coverage gate, coverage table in job summary)
frontend  (vite build, Storybook tests: interactions + axe a11y + visual regression + 360/768/1280/1920 viewports,
           Storybook preview artifact, visual diff images on failure)
   └─> e2e matrix: chromium | firefox | webkit   (retry once; trace, screenshot and video uploaded on failure)
security  (Trivy: vulnerable dependencies, secrets, Dockerfile misconfig; HIGH/CRITICAL with a fix fails; accepted ones in .trivyignore)
ai-review (advisory: local Ollama model reviews the diff, posts inline PR comments; not part of ci/all-passed)
report    (PR comment + job summary + Slack message, even when a suite fails)
```

Not in this demo: AWS CodeBuild, Secrets Manager and branch deploys (slides 19–22, 28). Those slides stay talk-only.
CI runs on a self-hosted runner on a laptop because it is free; the plan is to move to self-hosted runners on AWS.
Lint and format (oxlint, oxfmt) come later.

## AI review provider

Default: local Ollama with `qwen2.5-coder:7b`, so code never leaves the runner machine and there is no API key.
To switch provider, add these to `actions-runner/.env` and restart the runner (or put the key in an `AI_API_KEY` repo secret):

| Provider | `AI_BASE_URL` | `AI_MODEL` (example) | Key |
|---|---|---|---|
| Ollama (default) | `http://localhost:11434/v1` | `qwen2.5-coder:7b` | none |
| OpenRouter | `https://openrouter.ai/api/v1` | a `:free` model | `AI_API_KEY` |
| Groq | `https://api.groq.com/openai/v1` | a Groq model id | `AI_API_KEY` |
| Gemini (AI Studio) | `https://generativelanguage.googleapis.com/v1beta/openai` | a Gemini model id | `AI_API_KEY` |

Hosted providers receive the PR diff. Ollama's default context is 4096 tokens, so only the first 8,000 characters of a
diff are reviewed. For bigger PRs, raise the context in Ollama's settings and set `AI_MAX_DIFF_CHARS` (for example `40000` with 16k context).
Try the reviewer locally without posting: `git diff main > /tmp/pr.diff && python3 .github/scripts/ai_review.py --dry-run /tmp/pr.diff`.
