#!/usr/bin/env bash
# Runs every test of the gate and release scripts: eng/ and, where the repository has it, infra/gcp/scripts/.
# Run: bash eng/test-all.sh   (exit 0 = all passed). Finding no test at all is a failure, not a pass.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
shopt -s nullglob
ran=0
failed=()
for t in eng/test_*.py eng/test-*.sh infra/gcp/scripts/test_*.py infra/gcp/scripts/test-*.sh; do
  [ "$t" = eng/test-all.sh ] && continue
  echo "=== $t"
  case "$t" in *.py) python3 -B "$t" ;; *) bash "$t" ;; esac || failed+=("$t")
  ran=$((ran+1))
done
if [ -f infra/gcp/scripts/readback.sh ]; then
  echo "=== infra/gcp/scripts/readback.sh self-test"
  bash infra/gcp/scripts/readback.sh self-test || failed+=(readback.sh)
  ran=$((ran+1))
fi
[ "$ran" -gt 0 ] || { echo "::error::no script test was found, so nothing was tested."; exit 1; }
if [ "${#failed[@]}" -gt 0 ]; then echo "::error::${#failed[@]} of $ran script tests failed: ${failed[*]}"; exit 1; fi
echo "all $ran script tests passed"
