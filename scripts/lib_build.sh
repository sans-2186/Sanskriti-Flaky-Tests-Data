#!/usr/bin/env bash
# Sourced by run_module.sh and run_flakesync_nod.sh.
#
# try_build CLONE LOG_DIR [mvn -pl args...]
#   Builds with JDK 8, then 11, then 17. Every JDK is written to
#   LOG_DIR/jdk-attempts.log (and stdout) with its result and, on failure,
#   the reason. Sets BUILD ("install ok" / "install failed"), JDK_USED and
#   JAVA_HOME_USED.

BUILD_TIMEOUT="${BUILD_TIMEOUT:-600}"

SKIP=(
  -Dcheckstyle.skip=true -Dfindbugs.skip=true -Dspotbugs.skip=true
  -Dpmd.skip=true -Dfmt.skip=true -Dformatter.skip=true
  -Dspotless.check.skip=true -Drat.skip=true -Dlicense.skip=true
  -Denforcer.skip=true -Djacoco.skip=true -Dmaven.javadoc.skip=true
  -Dmaven.source.skip=true -Dgpg.skip=true -DskipITs=true
  -DfailIfNoTests=false -Ddependency-check.skip=true
)

# Sets PICKED to the JDK home for version $1, or PICK_REASON when there is none.
pick_java() {
  local v="$1" name="JAVA_HOME_${v}_X64" c ver want tried=""
  local cands=()
  PICKED=""
  PICK_REASON=""
  if [ -n "${!name+x}" ]; then
    cands+=("${!name}")
  fi
  cands+=("/usr/lib/jvm/temurin-${v}-jdk-amd64" "/usr/lib/jvm/java-${v}-openjdk-amd64")
  if [ "$v" = "8" ]; then want='version "1\.8'; else want="version \"${v}[.\"]"; fi
  for c in "${cands[@]}"; do
    if [ ! -x "$c/bin/java" ]; then
      tried="$tried $c(no bin/java)"
      continue
    fi
    ver="$("$c/bin/java" -version 2>&1 | head -1)"
    if echo "$ver" | grep -qE "$want"; then
      PICKED="$c"
      return 0
    fi
    tried="$tried $c(reports: $(echo "$ver" | tr '"' "'"))"
  done
  PICK_REASON="no JDK $v found; ${name}=${!name:-unset}; tried:$tried"
  return 1
}

build_failure_reason() {
  local log="$1" rc="$2" line
  if [ "$rc" = "124" ]; then
    echo "timeout after ${BUILD_TIMEOUT}s"
    return
  fi
  line="$(grep -m1 -E '^\[ERROR\] (Failed to execute goal|Non-resolvable|.*Could not (resolve|find)|.*FAILURE)' "$log")"
  if [ -z "$line" ]; then
    line="$(grep -m1 '^\[ERROR\]' "$log")"
  fi
  if [ -z "$line" ]; then
    line="rc=$rc with no [ERROR] line; last line: $(tail -1 "$log")"
  fi
  echo "$line" | cut -c1-300 | tr '"' "'"
}

attempt_note() {
  echo "$2" >> "$1/jdk-attempts.log"
  echo "[jdk-attempt] $2"
}

try_build() {
  local clone="$1" log_dir="$2"
  shift 2
  local pl=("$@") v jh ver log rc start sec
  BUILD="install failed"
  JDK_USED=""
  JAVA_HOME_USED=""
  : > "$log_dir/jdk-attempts.log"
  for v in 8 11 17; do
    if ! pick_java "$v"; then
      attempt_note "$log_dir" "jdk=$v result=not_attempted reason=\"$PICK_REASON\""
      continue
    fi
    jh="$PICKED"
    ver="$("$jh/bin/java" -version 2>&1 | head -1 | tr '"' "'")"
    log="$log_dir/install-jdk${v}.log"
    {
      echo "JAVA_HOME=$jh"
      echo "java -version: $ver"
      echo "cmd: mvn -B -DskipTests ${SKIP[*]} ${pl[*]} install -f $clone/pom.xml"
    } > "$log"
    start=$(date +%s)
    JAVA_HOME="$jh" PATH="$jh/bin:$PATH" timeout "$BUILD_TIMEOUT" \
      mvn -B -DskipTests "${SKIP[@]}" "${pl[@]}" install -f "$clone/pom.xml" >> "$log" 2>&1
    rc=$?
    sec=$(( $(date +%s) - start ))
    if [ "$rc" -eq 0 ]; then
      attempt_note "$log_dir" "jdk=$v java_home=$jh version=\"$ver\" result=ok rc=0 seconds=$sec log=install-jdk${v}.log"
      BUILD="install ok"
      JDK_USED="$v"
      JAVA_HOME_USED="$jh"
      cp "$log" "$log_dir/install.log"
      return 0
    fi
    attempt_note "$log_dir" "jdk=$v java_home=$jh version=\"$ver\" result=failed rc=$rc seconds=$sec reason=\"$(build_failure_reason "$log" "$rc")\" log=install-jdk${v}.log"
  done
  return 1
}

# clone_checkout URL SHA CLONE LOG: sets CHECKOUT ("ok"/"clone failed"/"checkout failed") and HEAD_SHA.
clone_checkout() {
  local url="$1" sha="$2" clone="$3" log="$4"
  HEAD_SHA=""
  if ! git clone --filter=blob:none "$url" "$clone" > "$log" 2>&1; then
    CHECKOUT="clone failed"
    return 1
  fi
  if ! git -C "$clone" checkout --force "$sha" >> "$log" 2>&1; then
    CHECKOUT="checkout failed"
    return 1
  fi
  HEAD_SHA="$(git -C "$clone" rev-parse HEAD)"
  echo "HEAD=$HEAD_SHA" >> "$log"
  if [ "${HEAD_SHA#"$sha"}" = "$HEAD_SHA" ]; then
    echo "HEAD $HEAD_SHA does not match requested $sha" >> "$log"
    CHECKOUT="checkout failed"
    return 1
  fi
  CHECKOUT="ok"
  return 0
}
