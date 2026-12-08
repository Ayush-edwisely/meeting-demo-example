#!/usr/bin/env bash
# Set a commit status on the commit under test: status.sh <context> <state> [description]
# state: pending | success | failure (a job's job.status maps straight onto it).
# ponytail: commit statuses, not check runs. Check runs created from comment-triggered runs get filed under
# whichever check suite GitHub picks (they showed up as "CodeQL / ..."); a status always shows under its own name.
set -eo pipefail
gh api "repos/$GITHUB_REPOSITORY/statuses/$SHA" -f state="$2" -f context="$1" -f description="${3:0:140}" \
  -f target_url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID" > /dev/null
echo "$1 = $2${3:+ ($3)}"
