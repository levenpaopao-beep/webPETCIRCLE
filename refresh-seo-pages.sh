#!/usr/bin/env bash
set -euo pipefail

BASE="/opt/petcircle-website"
PRERENDER="$BASE/seo-prerender"
STAMP="$(date +%Y%m%d-%H%M%S)"
STAGE="$BASE/releases/seo-auto-$STAMP"

cleanup() {
  if [ -n "${STAGE:-}" ] && [ -d "$STAGE" ]; then
    rm -rf "$STAGE"
  fi
}
trap cleanup ERR

mkdir -p "$STAGE"
cp "$PRERENDER/template/index.html" "$STAGE/index.html"

PETCIRCLE_PUBLIC_API="http://127.0.0.1:8790" /usr/bin/node "$PRERENDER/web/scripts/prerender-public-pages.mjs" "$STAGE"
/usr/bin/node "$PRERENDER/verify-stage.mjs" "$STAGE"

ln -sfn "$STAGE" "$BASE/releases/seo-current"

# Keep 5 most recent seo-auto-* releases
mapfile -t old_dirs < <(ls -1dt "$BASE/releases"/seo-auto-* 2>/dev/null | tail -n +6 || true)
for d in "${old_dirs[@]}"; do
  [ -n "$d" ] && [ "$d" != "$(readlink -f "$BASE/releases/seo-current")" ] && rm -rf "$d"
done

echo "SEO prerender switched to $STAGE"
