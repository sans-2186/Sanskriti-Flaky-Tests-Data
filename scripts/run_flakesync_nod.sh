#!/usr/bin/env bash
# run_flakesync_nod.sh URL SHA MODULE TESTS_FILE LOG_ROOT OUT_JSON
#
# TESTS_FILE holds IDoFT NOD tests of one module, one per line. Clone and
# check out SHA, install the module with JDK 8, then 11, then 17, and hand
# every test to flakesync_tests.py (baseline runs, FlakeSync, patch check).
# Logs: LOG_ROOT/flakesync/<slug>/ (build) and .../<slug>/<Class.method>/.

set -uo pipefail

URL="${1:?}"
SHA="${2:?}"
MODULE="${3:-}"
TESTS_FILE="${4:?}"
LOG_ROOT="${5:?}"
OUT_JSON="${6:?}"

HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=lib_build.sh
. "$HERE/lib_build.sh"

NAME="$(echo "$URL" | awk -F/ '{print $(NF-1)"/"$NF}' | sed 's/\.git$//')"
SLUG="$(echo "${NAME}__${MODULE:-root}__${SHA:0:10}" | tr '/ ' '__')"
GROUP_DIR="$LOG_ROOT/flakesync/$SLUG"
mkdir -p "$GROUP_DIR"

PL=()
if [ -n "$MODULE" ] && [ "$MODULE" != "." ]; then
  PL=(-pl "$MODULE" -am)
fi

WORKDIR="$(mktemp -d)"
CLONE="$WORKDIR/repo"
trap 'rm -rf "$WORKDIR"' EXIT

BUILD="install failed"
JDK_USED=""
JAVA_HOME_USED=""
HEAD_SHA=""
if clone_checkout "$URL" "$SHA" "$CLONE" "$GROUP_DIR/clone.log"; then
  if ! try_build "$CLONE" "$GROUP_DIR" "${PL[@]}"; then
    echo "install failed on every JDK (see $GROUP_DIR/jdk-attempts.log)"
  fi
else
  BUILD="$CHECKOUT"
  echo "$BUILD (see $GROUP_DIR/clone.log)"
fi

FS_SKIP="$(printf '%s\n' "${SKIP[@]}")"
FS_CLONE="$CLONE" FS_MODULE="$MODULE" FS_JAVA_HOME="$JAVA_HOME_USED" FS_JDK="$JDK_USED" \
FS_BUILD="$BUILD" FS_HEAD_SHA="$HEAD_SHA" FS_NAME="$NAME" FS_URL="$URL" FS_SHA="$SHA" \
FS_GROUP_DIR="$GROUP_DIR" FS_OUT="$OUT_JSON" FS_TESTS="$TESTS_FILE" FS_SKIP="$FS_SKIP" \
FS_PLUGIN="edu.utexas.ece:flakesync-maven-plugin:1.0-SNAPSHOT" \
FS_GOAL_TIMEOUT="${GOAL_TIMEOUT:-480}" FS_RUN_TIMEOUT="${RUN_TIMEOUT:-300}" \
FS_BASELINE_RUNS="${BASELINE_RUNS:-10}" FS_VERIFY_RUNS="${VERIFY_RUNS:-10}" \
FS_M2_REPO="${M2_REPO:-$HOME/.m2/repository}" \
  python3 "$HERE/flakesync_tests.py"
