"""Reset the database and load demo todos.

    uv run python seed.py                 # development DB (todos_development.sqlite)
    APP_ENV=test uv run python seed.py    # test DB
"""
from models import db, Todo

TODOS = [
    ("Write pytest unit tests for grading module", "Parametrize score boundaries: 95 -> A, 82 -> B, 40 -> F", True),
    ("Add API tests for /api/courses", "Fresh DB per run; assert status, body and side effects", True),
    ("Storybook stories for TodoItem", "Mobile, tablet, laptop and wide viewports with a11y checks", False),
    ("Playwright E2E on Chromium, Firefox and WebKit", "Trace, screenshot and video kept on failure", False),
    ("Wire GitHub Actions to the self-hosted runner", "runs-on: self-hosted; cancel stale runs on new push", True),
    ("Post test summary on every PR", "Coverage table and JUnit results in the job summary", False),
    ("Move DB credentials to Secrets Manager", "No .env files or static keys in the repo", False),
    ("Regression test for the quiz timer bug", "Must fail before the fix, pass after", False),
]


def seed():
    db.connect(reuse_if_open=True)
    db.drop_tables([Todo], safe=True)
    db.create_tables([Todo])
    for title, description, completed in TODOS:
        Todo.create(title=title, description=description, completed=completed)
    print(f"Seeded {len(TODOS)} todos into {db.database}")


if __name__ == "__main__":
    seed()
