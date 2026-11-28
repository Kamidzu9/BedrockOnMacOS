#!/bin/bash
# Apply a patch series in order to a git tree, committing each patch, and record how each one applied:
# clean, 3way, fuzz-C1 (git apply -C1) or fuzz-F3 (patch -F3), or FAIL with git's first errors.
# A failed patch is skipped and the series goes on, so later failures can be knock-on effects of an earlier one.
# usage: apply-patch-series.sh <git tree> <patch directory> <result .tsv>
T="$1"; P="$2"; OUT="$3"; : > "$OUT"
for p in "$P"/*.patch; do
  n=$(basename "$p")
  if git -C "$T" apply --index "$p" 2>/dev/null; then r=clean
  elif git -C "$T" apply --index -3 "$p" >"$T/.git/apply-series.log" 2>&1 && ! grep -q conflict "$T/.git/apply-series.log"; then r=3way
  elif git -C "$T" apply --index -C1 "$p" 2>/dev/null; then r=fuzz-C1
  elif (cd "$T" && patch -p1 -F3 -s --dry-run -i "$p" >/dev/null 2>&1 && patch -p1 -F3 -s -i "$p" >/dev/null 2>&1 && git add -A); then r=fuzz-F3
  else
    git -C "$T" reset -q --hard HEAD
    r="FAIL: $(git -C "$T" apply --check "$p" 2>&1 | grep -E 'error' | head -3 | tr '\n' ' ')"
  fi
  case "$r" in FAIL*) ;; *) git -C "$T" -c user.name=x -c user.email=x@x commit -qm "$n" --allow-empty;; esac
  echo "$n	$r" >> "$OUT"
done
