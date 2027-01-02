#!/usr/bin/env bash
# Put a finished desktop build on the rolling release WITHOUT a moment of
# having none (audit, 2027-01-01). The old way deleted the release first and
# then created the new one, so one failed upload left nobody anything to
# download and no update feed.
#
# Order: the new installers go up beside the old ones; latest.json goes up
# under a spare name; only then is it swapped in, the tag moved and the old
# files removed. A failure at any step before the swap leaves the previous
# build exactly as it was.
#
# Needs: TAG, TITLE, NOTES, DIST (the folder to publish), GITHUB_REPOSITORY,
# GITHUB_SHA, and a `gh` that is signed in.
set -euo pipefail

: "${TAG:?}" "${TITLE:?}" "${NOTES:?}" "${DIST:?}"
: "${GITHUB_REPOSITORY:?}" "${GITHUB_SHA:?}"
repo="$GITHUB_REPOSITORY"

[ -s "$DIST/latest.json" ] || { echo "::error::$DIST/latest.json is missing, so nothing is published."; exit 1; }

files=()
for f in "$DIST"/*; do
  case "${f##*/}" in latest.json|latest.next.json) ;; *) files+=("$f") ;; esac
done

if ! gh release view "$TAG" --repo "$repo" >/dev/null 2>&1; then
  gh release create "$TAG" "${files[@]}" "$DIST/latest.json" \
    --repo "$repo" --target "$GITHUB_SHA" --title "$TITLE" --notes "$NOTES" --latest=false
  exit 0
fi

rid=$(gh api "repos/$repo/releases/tags/$TAG" --jq .id)
# "id<TAB>name" for every file on the release.
assets() { gh api --paginate "repos/$repo/releases/$rid/assets?per_page=100" --jq '.[] | [.id, .name] | @tsv'; }
id_of() { assets | awk -F'\t' -v n="$1" '$2 == n { print $1 }'; }

gh release upload "$TAG" "${files[@]}" --repo "$repo" --clobber
cp "$DIST/latest.json" "$DIST/latest.next.json"
gh release upload "$TAG" "$DIST/latest.next.json" --repo "$repo" --clobber

new_id=$(id_of latest.next.json)
[ -n "$new_id" ] || { echo "::error::The new latest.json did not arrive, so the previous build stays."; exit 1; }
old_id=$(id_of latest.json)

# The swap: two small calls. If the rename will not go through, the file is
# uploaded under its real name instead, so the feed is not left missing.
if [ -n "$old_id" ]; then gh api -X DELETE "repos/$repo/releases/assets/$old_id" >/dev/null; fi
swapped=no
for _ in 1 2 3 4 5; do
  if gh api -X PATCH "repos/$repo/releases/assets/$new_id" -f name=latest.json >/dev/null; then
    swapped=yes
    break
  fi
  sleep "${RETRY_SECONDS:-10}"
done
if [ "$swapped" = no ]; then
  gh release upload "$TAG" "$DIST/latest.json" --repo "$repo" --clobber
fi
rm -f "$DIST/latest.next.json"

gh api -X PATCH "repos/$repo/git/refs/tags/$TAG" -f sha="$GITHUB_SHA" -F force=true >/dev/null
gh api -X PATCH "repos/$repo/releases/$rid" -f target_commitish="$GITHUB_SHA" >/dev/null
gh release edit "$TAG" --repo "$repo" --title "$TITLE" --notes "$NOTES" --latest=false

# Only now do the previous build's files go.
assets | while IFS=$'\t' read -r id name; do
  if [ "$name" != latest.json ] && [ ! -e "$DIST/$name" ]; then
    gh api -X DELETE "repos/$repo/releases/assets/$id" >/dev/null
  fi
done
