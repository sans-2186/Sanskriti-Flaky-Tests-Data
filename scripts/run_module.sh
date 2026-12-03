#!/usr/bin/env bash
# run_module.sh URL SHA MODULE LOG_DIR RESULT_JSON
#
# One IDoFT module. Clone that SHA, build with JDK 8 then 11 then 17,
# run iDFlakies and NonDex only in that module, and keep the logs.

set -uo pipefail

URL="${1:?url}"
SHA="${2:?sha}"
MODULE="${3:-}"
LOG_DIR="${4:?log dir}"
OUT_JSON="${5:?json}"

IDF_ROUNDS="${IDF_ROUNDS:-5}"
NONDEX_RUNS="${NONDEX_RUNS:-3}"
IDF_TIMEOUT="${IDF_TIMEOUT:-600}"
NONDEX_TIMEOUT="${NONDEX_TIMEOUT:-480}"

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=lib_build.sh
. "$HERE/lib_build.sh"

mkdir -p "$LOG_DIR"
LOG_DIR="$(cd "$LOG_DIR" && pwd)"
NAME="$(echo "$URL" | awk -F/ '{print $(NF-1)"/"$NF}' | sed 's/\.git$//')"

PL=()
if [ -n "$MODULE" ] && [ "$MODULE" != "." ]; then
  PL=(-pl "$MODULE" -am)
fi

WORKDIR="$(mktemp -d)"
CLONE="$WORKDIR/repo"
trap 'rm -rf "$WORKDIR"' EXIT

BUILD=""
JDK_USED=""
IDF_RC=""
ND_RC=""
IDF_SEC=""
ND_SEC=""

{
  echo "url=$URL"
  echo "sha=$SHA"
  echo "module=${MODULE:-<root>}"
} > "$LOG_DIR/meta.txt"

write_json() {
  python3 "$HERE/parse_failures.py" module "$LOG_DIR" "$OUT_JSON" "$NAME" "$URL" "$SHA" \
    "${HEAD_SHA:-}" "$MODULE" "$BUILD" "$JDK_USED" "$IDF_RC" "$IDF_SEC" "$ND_RC" "$ND_SEC" \
    "$IDF_ROUNDS" "$IDF_TIMEOUT" "$NONDEX_RUNS" "$NONDEX_TIMEOUT"
}

if ! clone_checkout "$URL" "$SHA" "$CLONE" "$LOG_DIR/clone.log"; then
  BUILD="$CHECKOUT"
  echo "$BUILD (see $LOG_DIR/clone.log)"
  write_json
  exit 0
fi

if ! try_build "$CLONE" "$LOG_DIR" "${PL[@]}"; then
  echo "install failed on every JDK (see $LOG_DIR/jdk-attempts.log)"
  write_json
  exit 0
fi

export JAVA_HOME="$JAVA_HOME_USED"
export PATH="$JAVA_HOME/bin:$PATH"
IDF="edu.illinois.cs:idflakies-maven-plugin:2.0.0:detect"
NONDEX="edu.illinois:nondex-maven-plugin:2.2.1:nondex"

start=$(date +%s)
timeout "$IDF_TIMEOUT" mvn -B "${SKIP[@]}" "${PL[@]}" "$IDF" \
  -Ddetector.detector_type=random-class-method \
  -Ddt.randomize.rounds="$IDF_ROUNDS" \
  -Ddt.detector.original_order.all_must_pass=false \
  -f "$CLONE/pom.xml" > "$LOG_DIR/idflakies.log" 2>&1
IDF_RC=$?
IDF_SEC=$(( $(date +%s) - start ))
echo "iDFlakies rc=$IDF_RC seconds=$IDF_SEC"

start=$(date +%s)
timeout "$NONDEX_TIMEOUT" mvn -B "${SKIP[@]}" "${PL[@]}" "$NONDEX" \
  -DnondexRuns="$NONDEX_RUNS" \
  -f "$CLONE/pom.xml" > "$LOG_DIR/nondex.log" 2>&1
ND_RC=$?
ND_SEC=$(( $(date +%s) - start ))
echo "NonDex rc=$ND_RC seconds=$ND_SEC"

# parse_failures.py reads the tools' result folders from these copies.
# NonDex's "invocations" files are large and not used.
mkdir -p "$LOG_DIR/idflakies-out" "$LOG_DIR/nondex-out"
(cd "$CLONE" && find . -path '*/.dtfixingtools/*' -type f -print0 | xargs -0 -r cp --parents -t "$LOG_DIR/idflakies-out")
(cd "$CLONE" && find . -path '*/.nondex/*' -type f ! -name invocations -print0 | xargs -0 -r cp --parents -t "$LOG_DIR/nondex-out")
# upload-artifact rejects " : < > | * ? in paths (e.g. Cucumber "Scenario: ..." reports); rename those files.
find "$LOG_DIR" -depth -name '*[":<>|*?]*' -print0 | while IFS= read -r -d '' f; do
  b=$(basename "$f")
  mv -- "$f" "$(dirname "$f")/${b//[\":<>|*?]/_}"
done

write_json
