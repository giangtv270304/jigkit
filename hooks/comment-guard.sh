#!/usr/bin/env bash
# Kept as the hook entry point in settings; the check is comment_guard.py (shared filter in commentlib.py).
src="${BASH_SOURCE[0]}"
while [ -L "$src" ]; do
  dir="$(cd "$(dirname "$src")" && pwd)"
  src="$(readlink "$src")"
  case "$src" in /*) ;; *) src="$dir/$src" ;; esac
done
exec python3 "$(cd "$(dirname "$src")" && pwd)/comment_guard.py"
