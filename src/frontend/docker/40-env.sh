#!/bin/sh
# Rewrites the SPA's runtime config (env.js) from container env vars, before nginx starts serving.
# The value lands inside a single-quoted JS string literal below; a mode keyword can legitimately
# contain no quotes, backslashes or newlines, so those are stripped outright rather than escaped —
# a crafted value must not be able to break out of its literal in a script that runs before the app
# bootstraps.
#
# The SPA needs ONE setting:
#   AUTH_MODE   gateway (default) | dev
# AUTH_PROVIDER (embedded | usp) is for nginx, not the browser: see 16-nginx-profile.sh. There are
# no client ids, authorities or scopes here any more — the browser performs no identity-provider
# interaction, and the Auth service owns every one of those values.
#
# It also gets the release this image was built as, for the footer. RELEASE_VERSION, RELEASE_BUILD and RELEASE_COMMIT
# are baked in by the Dockerfile's build arguments, not set per environment. They are written only when all three look
# like a release; anything else leaves the global out and the footer says "Local build".
#
# ENV_JS is for docker/test-40-env.sh only.
set -e
ENV_JS="${ENV_JS:-/usr/share/nginx/html/env.js}"
sanitize() { printf '%s' "$1" | tr -d "'\\\\\n\r"; }
AUTH_MODE_S=$(sanitize "${AUTH_MODE:-gateway}")
case "$AUTH_MODE_S" in
  gateway|dev) ;;
  *) echo "40-env.sh: AUTH_MODE must be 'gateway' or 'dev'. Refusing to start." >&2; exit 1 ;;
esac
cat > "$ENV_JS" <<EOJS
window.__APP_AUTH_MODE__ = '${AUTH_MODE_S}';
EOJS

# `sanitize` first: it joins the lines of a multi-line value, and grep judges each line on its own.
VERSION_S=$(sanitize "${RELEASE_VERSION:-}")
BUILD_S=$(sanitize "${RELEASE_BUILD:-}")
COMMIT_S=$(sanitize "${RELEASE_COMMIT:-}")
if printf '%s' "$VERSION_S" | grep -Eqx '[0-9]+\.[0-9]+\.[0-9]+' \
  && printf '%s' "$BUILD_S" | grep -Eqx '[1-9][0-9]*' \
  && printf '%s' "$COMMIT_S" | grep -Eqx '[0-9a-f]{7,40}'; then
  cat >> "$ENV_JS" <<EOJS
window.__APP_RELEASE__ = { version: '${VERSION_S}', build: '${BUILD_S}', commit: '${COMMIT_S}' };
EOJS
fi
