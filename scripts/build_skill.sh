#!/bin/bash
# Build the Agensi-ready skill zip from skill/nhs-waiting-times (text files only; data downloads at runtime).
# Usage: scripts/build_skill.sh [path/to/nhs_intel.db for the smoke test]  ->  dist/nhs-waiting-times.zip
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="nhs-waiting-times"
STAGE="$ROOT/dist/$NAME"
rm -rf "$STAGE" "$ROOT/dist/$NAME.zip"
mkdir -p "$STAGE"
cp -R "$ROOT/skill/$NAME/." "$STAGE/"

# Smoke test the staged script alone, as Agensi runs it (-B: no __pycache__).
TMP="$(mktemp -d)"
cp "$STAGE/scripts/nhs.py" "$TMP/run.py"
DB_ARGS=()
[ $# -ge 1 ] && DB_ARGS=(--db "$1")
python3 -I -B "$TMP/run.py" "${DB_ARGS[@]+"${DB_ARGS[@]}"}" info > /dev/null
python3 -I -B "$TMP/run.py" "${DB_ARGS[@]+"${DB_ARGS[@]}"}" profile --trust "Chelsea and Westminster" --specialty Cardiology > /dev/null
rm -rf "$TMP"

find "$STAGE" \( -name "__pycache__" -o -name ".DS_Store" \) -prune -exec rm -rf {} +
(cd "$STAGE" && zip -qr -X "../$NAME.zip" .)
echo "Built dist/$NAME.zip ($(du -h "$ROOT/dist/$NAME.zip" | cut -f1), $(cd "$STAGE" && find . -type f | wc -l | tr -d ' ') files)"
