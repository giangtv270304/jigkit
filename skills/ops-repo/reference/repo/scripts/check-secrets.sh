#!/usr/bin/env bash
# Fails when a staged or committed secret file is plaintext or encrypted with another environment's password.
set -euo pipefail

failed=0
while IFS= read -r file; do
  case "$file" in
    inventory/group_vars/*/vault.yml) env=$(basename "$(dirname "$file")") ;;
    *) env=$(basename "$file" .yml); env=${env#secrets.} ;;
  esac
  header=$(git show ":$file" | sed -n 1p)
  if [[ "$header" != "\$ANSIBLE_VAULT;"*";$env" ]]; then
    echo "not encrypted for '$env': $file" >&2
    failed=1
  fi
done < <(git ls-files -- 'inventory/group_vars/*/vault.yml' 'services/*/secrets.*.yml' ':!services/_template')

if [[ $failed -ne 0 ]]; then
  echo "Create or edit secrets with: make secret ENV=<env> FILE=<path>. A value that was already pushed must be rotated." >&2
fi
exit $failed
