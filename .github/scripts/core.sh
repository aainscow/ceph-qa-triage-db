#!/bin/bash
# Clone the core this DB names (core: repo and branch in qa-triage-db.yaml, read as the
# launchers read them) into $RUNNER_TEMP/core, once, and print where it is.
set -euo pipefail
core=${RUNNER_TEMP:-/tmp}/core
if [ ! -d "$core/.git" ]; then
    field() { awk -v key="$1" '/^core:[ \t]*$/ {i=1; next} /^[^ \t#]/ {i=0}
                               i && $1 == key ":" {print $2; exit}' qa-triage-db.yaml; }
    git clone --quiet --depth 50 --branch "$(field branch)" "$(field repo)" "$core"
fi
echo "$core"
