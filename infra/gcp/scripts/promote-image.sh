#!/usr/bin/env bash
# Copy ONE image, by digest, from the environment below into this one. Staging and prod never build.
# See docs/ci-gate-and-releases.md.
#
#   promote-image.sh <image> <source-registry> <sha256:digest> <destination-registry> <tag>
#   e.g. promote-image.sh auth <region>-docker.pkg.dev/<project>/<prefix>-dev-containers sha256:... \
#                              <region>-docker.pkg.dev/<project>/<prefix>-staging-containers <commit>
#
# Exit 0 only when <destination-registry>/<image>:<tag> exists AND carries exactly the source digest. Every other
# outcome (no digest passed, no skopeo, a failed copy, a changed or unreadable digest) prints an `::error::` and exits
# 1. There is NO fallback build: an image built here would be one that no earlier environment ever ran.
#
# skopeo, not `docker buildx imagetools create`: that command can wrap a single-manifest image in a new index, which
# changes the digest. `skopeo copy --preserve-digests` fails rather than change it. `--all`, because an image may itself
# be an index (docker adds one for a provenance attestation), and skopeo otherwise copies only the member that matches
# the machine it runs on: another digest, or no copy at all.
#
# Registry access comes from the docker config file that `gcloud auth configure-docker` writes. The identity needs
# reader on the source registry and writer on the destination.
set -uo pipefail

[ "$#" -eq 5 ] || { echo "::error::promote-image: usage: promote-image.sh <image> <source-registry> <sha256:digest> <destination-registry> <tag>"; exit 1; }
image="$1"; from="$2"; digest="$3"; to="$4"; tag="$5"

refuse() {
  echo "::error::promote-image: refusing to ship ${image}: $1"
  echo "### ${image}: NOT promoted. $1" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
  exit 1
}

[[ "$image" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || refuse "'$image' is not an image name."
[ -n "$from" ] || refuse "no source registry was passed on. The environment below did not report one, so there is nothing to promote."
[[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || refuse "'$digest' is not an image digest. The environment below did not report what it built and ran, so there is nothing to promote."
[ -n "$to" ] && [ -n "$tag" ] || refuse "the destination is incomplete ('$to', '$tag')."
command -v skopeo >/dev/null || refuse "skopeo is not on this runner. Install it on the runner; do not build here instead."

auth=()
config="${DOCKER_CONFIG:-$HOME/.docker}/config.json"
[ -f "$config" ] && auth=(--authfile "$config")
# Plain http, for a registry on this machine only (the end-to-end check in the docs). Never set in a workflow.
tls="${PROMOTE_TLS_VERIFY:-true}"

src="${from}/${image}@${digest}"
dst="${to}/${image}:${tag}"
if ! skopeo copy --all --preserve-digests --retry-times 2 ${auth[@]+"${auth[@]}"} \
       --src-tls-verify="$tls" --dest-tls-verify="$tls" "docker://${src}" "docker://${dst}"; then
  refuse "copying ${src} to ${dst} failed. Check that this environment's deploy identity can read the source registry."
fi

# The digest of the raw manifest: `inspect` without --raw also resolves an index to one platform.
manifest="$(mktemp)"; trap 'rm -f "$manifest"' EXIT
got=""
if skopeo inspect --raw ${auth[@]+"${auth[@]}"} --tls-verify="$tls" "docker://${dst}" > "$manifest"; then
  got="$(skopeo manifest-digest "$manifest")"
fi
if [ "$got" != "$digest" ]; then
  refuse "${dst} carries digest '${got:-<unreadable>}', not ${digest}."
fi
echo "promoted ${src}"
echo "      to ${dst}  (same digest, not rebuilt)"
echo "- \`${image}\` promoted, not rebuilt: \`${digest}\`" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
