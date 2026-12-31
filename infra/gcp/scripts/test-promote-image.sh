#!/usr/bin/env bash
# Tests promote-image.sh against a stubbed skopeo. No network, no registry.
# Run: bash infra/gcp/scripts/test-promote-image.sh   (exit 0 = every case behaved)
# Every refusal must exit 1 AND print its text; and nothing here may ever call `docker build`.
set -uo pipefail
src="$(cd "$(dirname "$0")" && pwd)"
fails=0
A="sha256:$(printf 'a%.0s' {1..64})"
B="sha256:$(printf 'b%.0s' {1..64})"

# $1 name  $2 stub (ok|copyfail|unreadable|absent)  $3 digest the destination reports  $4 want rc  $5 want text  $6.. args
check() {
  local name="$1" mode="$2" got="$3" want="$4" text="$5" w sys out rc; shift 5
  w="$(mktemp -d)"; mkdir "$w/bin" "$w/home"
  if [ "$mode" != absent ]; then
    cat > "$w/bin/skopeo" <<STUB
#!/usr/bin/env bash
echo "\$*" >> "$w/log"
case "$mode:\$1" in
  copyfail:copy) echo denied >&2; exit 1 ;;
  unreadable:inspect) exit 1 ;;
  *:manifest-digest) echo "$got" ;;
esac
STUB
    chmod +x "$w/bin/skopeo"
  fi
  # "absent" must be true on a machine that has skopeo in a system directory: use a copy of those without it.
  sys=/usr/bin:/bin
  if [ "$mode" = absent ]; then
    mkdir "$w/sys"; ln -s /usr/bin/* /bin/* "$w/sys/" 2>/dev/null; rm -f "$w/sys/skopeo"; sys="$w/sys"
  fi
  out="$(env -u DOCKER_CONFIG HOME="$w/home" PATH="$w/bin:$sys" GITHUB_STEP_SUMMARY="$w/summary" \
         bash "$src/promote-image.sh" "$@" 2>&1)"; rc=$?
  log="$(cat "$w/log" 2>/dev/null)"
  if [ "$rc" = "$want" ] && grep -qF -- "$text" <<<"$out"; then echo "PASS $name  rc=$rc"; else
    echo "FAIL $name  rc=$rc (want $want), want text '$text', got: $out"; fails=$((fails+1)); fi
  rm -rf "$w"
}

check promoted            ok         "$A" 0 "same digest, not rebuilt" auth r/dev "$A" r/staging c1
if grep -qF -- "copy --all --preserve-digests" <<<"$log" && grep -qF -- "docker://r/dev/auth@$A docker://r/staging/auth:c1" <<<"$log"; then
  echo "PASS copies-by-digest-and-preserves-it"; else echo "FAIL copies-by-digest-and-preserves-it: $log"; fails=$((fails+1)); fi
check digest-changed      ok         "$B" 1 "::error::promote-image: refusing to ship auth: r/staging/auth:c1 carries digest '$B'" auth r/dev "$A" r/staging c1
check result-unreadable   unreadable ""   1 "carries digest '<unreadable>'" auth r/dev "$A" r/staging c1
check copy-fails          copyfail   "$A" 1 "refusing to ship auth: copying" auth r/dev "$A" r/staging c1
check no-skopeo           absent     ""   1 "skopeo is not on this runner" auth r/dev "$A" r/staging c1
check no-digest           ok         "$A" 1 "'' is not an image digest" auth r/dev "" r/staging c1
[ -z "$log" ] && echo "PASS no-digest-copies-nothing" || { echo "FAIL no-digest-copies-nothing: $log"; fails=$((fails+1)); }
check a-tag-is-not-a-digest ok       "$A" 1 "'latest' is not an image digest" auth r/dev latest r/staging c1
check no-source-registry  ok         "$A" 1 "no source registry" auth "" "$A" r/staging c1
check no-destination      ok         "$A" 1 "the destination is incomplete" auth r/dev "$A" "" c1
check bad-image-name      ok         "$A" 1 "is not an image name" "../auth" r/dev "$A" r/staging c1
check missing-argument    ok         "$A" 1 "usage:" auth r/dev "$A" r/staging

if grep -Eq '^[^#]*docker (buildx )?build' "$src/promote-image.sh"; then echo "FAIL never-builds"; fails=$((fails+1)); else echo "PASS never-builds"; fi
if [ "$fails" = 0 ]; then echo "ALL PASS"; else echo "$fails FAILED"; exit 1; fi
