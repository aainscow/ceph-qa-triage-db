#!/bin/bash
# Make the site GitHub Pages serves in _site: the library's index, and a page for each
# run triaged, whose results are kept in the triage-results branch (runs/<run>/). It
# runs the core this DB names, with this DB.
set -euo pipefail
repo="https://github.com/${GITHUB_REPOSITORY}"
core=$(.github/scripts/core.sh)
rm -rf triaged
mkdir -p triaged/runs
if git fetch -q --depth 1 origin triage-results 2>/dev/null; then
    git --work-tree=triaged checkout FETCH_HEAD -- runs 2>/dev/null || true
    git reset -q
fi
python "$core" --db . --archive https index --out _site --runs triaged/runs \
    --source "${repo}/blob/${GITHUB_SHA}/library/problems" \
    --triage "${repo}/actions/workflows/triage.yml"
