#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
target="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
mkdir -p "$target"/{rules,skills,agents,hooks}
for item in rules/*.md skills/* agents/*.md hooks/*.py; do
  if [ -e "$target/$item" ] || [ -L "$target/$item" ]; then
    echo "skip  $item"
  else
    ln -s "$PWD/$item" "$target/$item"
    echo "link  $item"
  fi
done
if [ -e "$target/settings.json" ]; then
  echo "settings.json exists: merge it by hand"
else
  cp settings.json "$target/settings.json"
  echo "copy  settings.json"
fi
