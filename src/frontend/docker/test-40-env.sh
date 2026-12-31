#!/usr/bin/env bash
# Tests docker/40-env.sh without a container. Run: bash docker/test-40-env.sh   (exit 0 = every case behaved)
# The result is a script the browser runs before the app starts, so each case is EXECUTED with node, not only grepped.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
w="$(mktemp -d)"; trap 'rm -rf "$w"' EXIT
fails=0

# $1 name  $2 want, as JSON of [auth mode, release]  $3.. VAR=value
check() {
  local name="$1" want="$2" got; shift 2
  env -u AUTH_MODE -u RELEASE_VERSION -u RELEASE_BUILD -u RELEASE_COMMIT ENV_JS="$w/env.js" "$@" sh "$here/40-env.sh" 2>"$w/err" \
    || { echo "FAIL $name: exited non-zero: $(cat "$w/err")"; fails=$((fails+1)); return; }
  got="$(node -e 'const window = {}; eval(require("fs").readFileSync(process.argv[1], "utf8")); console.log(JSON.stringify([window.__APP_AUTH_MODE__, window.__APP_RELEASE__ ?? null]))' "$w/env.js" 2>&1)"
  if [ "$got" = "$want" ]; then echo "PASS $name"; else echo "FAIL $name: want $want, got $got"; fails=$((fails+1)); fi
}

V=RELEASE_VERSION=1.4.2; B=RELEASE_BUILD=418; C=RELEASE_COMMIT=abc1234
check release-is-written    '["gateway",{"version":"1.4.2","build":"418","commit":"abc1234"}]' "$V" "$B" "$C"
check no-release            '["gateway",null]'
check no-build-number       '["gateway",null]' "$V" "$C"
check version-with-a-quote  '["gateway",null]' "RELEASE_VERSION=1.4.2'};alert(1);//" "$B" "$C"
# grep judges each line on its own, so a value whose FIRST line is good must be refused for each of the three.
check second-line-in-version '["gateway",null]' "RELEASE_VERSION=1.4.2
';alert(1)" "$B" "$C"
check second-line-in-build  '["gateway",null]' "$V" "RELEASE_BUILD=418
';alert(1)" "$C"
check second-line-in-commit '["gateway",null]' "$V" "$B" "RELEASE_COMMIT=abc1234
';alert(1)"
check dev-mode-still-works  '["dev",null]' AUTH_MODE=dev
if ENV_JS="$w/bad.js" AUTH_MODE=nonsense sh "$here/40-env.sh" 2>/dev/null; then echo "FAIL unknown-auth-mode accepted"; fails=$((fails+1)); else echo "PASS unknown-auth-mode-refused"; fi

if [ "$fails" = 0 ]; then echo "ALL PASS"; else echo "$fails FAILED"; exit 1; fi
