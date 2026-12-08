## What and why

<!-- What does this PR change, and why? One or two sentences a reviewer can read in 10 seconds. -->

Closes #

## Type of change

- [ ] 🐛 Bug fix
- [ ] ✨ New feature
- [ ] ♻️ Refactor (no behaviour change)
- [ ] 🎨 UI / styling
- [ ] 🧪 Tests only
- [ ] 🔧 CI / tooling / config
- [ ] 📝 Docs

## Area

- [ ] Backend (FastAPI, Peewee, SQLite)
- [ ] Frontend (React, Vite)
- [ ] Database / data model
- [ ] CI / infrastructure

## How it was tested

<!-- Tick what you ran. CI runs these too: comment BACKEND, FRONTEND or ALL on this PR to re-run them. -->

- [ ] Backend: `cd backend && uv run pytest --cov=. --cov-fail-under=90`
- [ ] Storybook: `cd frontend && npm run test:storybook` (interactions, a11y, 4 viewports)
- [ ] E2E: `cd e2e && uv run --with-requirements requirements.txt python -m pytest`
- [ ] Manually in the browser with seed data (`cd backend && uv run python seed.py`)

**Steps for the reviewer to verify:**

1.
2.

## Screenshots / recordings

<!-- UI changes: before and after. Include mobile (360px) if layout changed. Delete this section otherwise. -->

| Before | After |
|---|---|
|   |   |

## Checklist

- [ ] **Bug fix:** a test is included that fails without the fix and passes with it
- [ ] New or changed behaviour is covered by tests at the lowest layer that can catch it (unit, API, Storybook, E2E)
- [ ] New UI has a Storybook story, and has no a11y violations (labels, contrast, keyboard)
- [ ] Works on mobile, tablet and desktop widths
- [ ] No secrets, tokens or `.env` files committed
- [ ] Data model changes: seed data (`backend/seed.py`) updated and migration notes below
- [ ] Docs (`README.md`, `CLAUDE.md`, `DEMO.md`) updated if commands or setup changed

## Risks and rollout

<!-- What could break? Anything to watch after merge? Write "None" if trivial. -->

## CI commands

Comment one of these words on this PR to run a suite. The bot reacts with 🚀, then posts a report here and in Slack.

| Comment | Runs |
|---|---|
| `BACKEND` | pytest unit + API tests with the coverage gate |
| `FRONTEND` | Vite build + Storybook tests (interactions, a11y, viewports) |
| `ALL` | Everything, plus E2E on Chromium, Firefox and WebKit |
