#!/usr/bin/env bash
set -euo pipefail

decision=$(cat .sec_cache/publish)
[[ "$decision" == yes || "$decision" == no ]] || exit 1
if [[ "$decision" == no ]] && git diff --quiet -- sp500_mapping.json; then
  if [[ "$PAGES_BUILD_TYPE" != legacy ]] || [[ -z $(git status --porcelain -- site-summary.json company-history/) ]]; then
    echo "No public changes."
    exit 0
  fi
  # Ignore index churn from scan timestamps alone once the branch is initialized.
  if git ls-files --error-unmatch site-summary.json >/dev/null 2>&1 && git diff --quiet -- company-history/; then
    exit 0
  fi
fi

[[ $(git ls-remote origin refs/heads/main | cut -f1) == "$GITHUB_SHA" ]] || {
  echo "main advanced during scan. Discarding stale publication." >&2
  exit 1
}

git add sp500_mapping.json
if [[ "$PAGES_BUILD_TYPE" == legacy ]]; then
  # Keep branch-based Pages publishing until the Actions publishing source is selected.
  git add site-summary.json company-history/ data.json historical_data.json official_history.json history_status.json official_scan_state.json
fi

if ! git diff --cached --quiet; then
  git config user.name 'github-actions[bot]'
  git config user.email 'github-actions[bot]@users.noreply.github.com'
  git commit -m 'Update quarterly earnings publication [skip ci]'
  git push origin HEAD:main
fi

GITHUB_SHA=$(git rev-parse HEAD) bash scripts/release-data.sh publish
