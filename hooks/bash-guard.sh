#!/usr/bin/env bash
# PreToolUse hook for Bash: exit 2 blocks the command, stderr is the reason shown to Claude.
# Only command-position words are inspected (start, or after ; && || | & ( ) `),
# so quoted text such as a commit message never triggers a rule.

if ! command -v jq >/dev/null 2>&1; then
  echo "bash-guard: jq not found, command check skipped" >&2
  exit 0
fi

input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty')
[ -n "$cmd" ] || exit 0

block() {
  echo "bash-guard: $1" >&2
  exit 2
}

US=$'\x1f'
SEGS=()
cur=""
word=""
inword=0

flush_word() {
  if [ "$inword" = 1 ]; then cur="${cur}${word}${US}"; fi
  word=""
  inword=0
}
flush_seg() {
  flush_word
  if [ -n "$cur" ]; then SEGS+=("$cur"); fi
  cur=""
}

# Split into segments of unquoted words (quotes removed, bash 3.2 compatible).
q=""
ret=""
i=0
n=${#cmd}
while [ "$i" -lt "$n" ]; do
  c="${cmd:$i:1}"
  if [ "$q" = "'" ]; then
    if [ "$c" = "'" ]; then q=""; else word+="$c"; fi
  elif [ "$q" = '"' ]; then
    case "$c" in
      '"') q="" ;;
      '\') i=$((i + 1)); word+="${cmd:$i:1}" ;;
      '$')
        if [ "${cmd:$((i + 1)):1}" = "(" ]; then i=$((i + 1)); flush_seg; q=""; ret+="d"
        else word+="$c"; fi ;;
      *) word+="$c" ;;
    esac
  else
    case "$c" in
      "'" | '"') q="$c"; inword=1 ;;
      '\') i=$((i + 1)); word+="${cmd:$i:1}"; inword=1 ;;
      ' ' | $'\t') flush_word ;;
      ';' | '&' | '|' | $'\n' | '`') flush_seg ;;
      '(') flush_seg; ret+="p" ;;
      ')') flush_seg; [ "${ret: -1}" = d ] && q='"'; ret="${ret%?}" ;;
      *) word+="$c"; inword=1 ;;
    esac
  fi
  i=$((i + 1))
done
flush_seg

rm_target_ok() {
  local p="$1" rel part idx last tmpd
  local -a parts
  # shellcheck disable=SC2088
  case "$p" in
    / | '~' | '~/' | '$HOME' | '${HOME}' | '$HOME/' | '${HOME}/' | .. | . | ./) return 1 ;;
    ../* | */.. | */../*) return 1 ;;
  esac
  tmpd="${TMPDIR%/}"
  case "$p" in
    /tmp/?* | /private/tmp/?* | '$TMPDIR'/?* | '${TMPDIR}'/?*) return 0 ;;
  esac
  if [ -n "$tmpd" ]; then
    case "$p" in "$tmpd"/?*) return 0 ;; esac
  fi
  case "$p" in
    /*)
      if [ -n "$cwd" ]; then
        case "$p" in "$cwd"/?*) rel="${p#"$cwd"/}" ;; *) return 1 ;; esac
      else
        return 1
      fi ;;
    '~'* | '$'*) return 1 ;;
    *) rel="${p#./}" ;;
  esac
  IFS=/ read -ra parts <<<"$rel"
  last=$((${#parts[@]} - 1))
  idx=0
  for part in "${parts[@]}"; do
    case "$part" in
      node_modules | dist | build | __pycache__) return 0 ;;
      worktrees) [ "$idx" -lt "$last" ] && return 0 ;;
    esac
    idx=$((idx + 1))
  done
  return 1
}

is_env_file() {
  local b="${1##*/}"
  b="${b#<}"
  case "$b" in
    .env.example | .env.sample | .env.template) return 1 ;;
    .env | .env.[A-Za-z0-9_-]*) return 0 ;;
  esac
  return 1
}

check_git() {
  local k=0 sub="" a
  while [ "$k" -lt "$#" ]; do
    k=$((k + 1))
    a="${!k}"
    case "$a" in
      -C | -c | --git-dir | --work-tree | --namespace) k=$((k + 1)) ;;
      -*) ;;
      *) sub="$a"; break ;;
    esac
  done
  [ -n "$sub" ] || return 0
  shift "$k"
  local force=0 dir=0
  case "$sub" in
    push)
      for a in "$@"; do
        case "$a" in
          --force | -f) force=1 ;;
          -[a-zA-Z]*) case "$a" in --*) ;; *f*) force=1 ;; esac ;;
          +?*) force=1 ;;
        esac
      done
      [ "$force" = 1 ] && block "git push --force (or a +refspec) rewrites remote history. Use git push --force-with-lease." ;;
    checkout | restore)
      local staged=0 worktree=0
      for a in "$@"; do
        case "$a" in
          --staged | -S) staged=1 ;;
          --worktree | -W) worktree=1 ;;
        esac
      done
      [ "$sub" = restore ] && [ "$staged" = 1 ] && [ "$worktree" = 0 ] && return 0
      for a in "$@"; do
        case "$a" in
          . | ./ | :/ | '*' | ':/*') block "git $sub $a discards every uncommitted change. Name the files, or git stash push -u -m <tag> first." ;;
        esac
      done ;;
    branch)
      for a in "$@"; do
        case "$a" in
          --force) force=1 ;;
          --delete) dir=1 ;;
          --*) ;;
          -*) case "$a" in *D*) force=1; dir=1 ;; esac; case "$a" in *d*) dir=1 ;; esac; case "$a" in *f*) force=1 ;; esac ;;
        esac
      done
      [ "$force" = 1 ] && [ "$dir" = 1 ] && block "git branch -D deletes a branch even if it is not merged. Use git branch -d." ;;
    stash)
      [ "${1:-}" = clear ] && block "git stash clear drops every stash for good. Drop one with git stash drop <ref> after checking it." ;;
    reset)
      for a in "$@"; do
        [ "$a" = "--hard" ] && block "git reset --hard discards local work. Use git stash push -u -m <tag> or git reset --mixed."
      done ;;
    clean)
      for a in "$@"; do
        case "$a" in
          --force) force=1 ;;
          --*) ;;
          -*) case "$a" in *f*) force=1 ;; esac; case "$a" in *d*) dir=1 ;; esac ;;
        esac
      done
      [ "$force" = 1 ] && [ "$dir" = 1 ] && block "git clean -fd deletes untracked files for good. Use git clean -nd to preview, then name the paths." ;;
  esac
  return 0
}

check_rm() {
  local rec=0 frc=0 endopt=0 a
  local -a ops=()
  for a in "$@"; do
    if [ "$endopt" = 1 ]; then ops+=("$a")
    else
      case "$a" in
        --) endopt=1 ;;
        --recursive) rec=1 ;;
        --force) frc=1 ;;
        --*) ;;
        -?*) case "$a" in *[rR]*) rec=1 ;; esac; case "$a" in *f*) frc=1 ;; esac ;;
        *) ops+=("$a") ;;
      esac
    fi
  done
  [ "$rec" = 1 ] && [ "$frc" = 1 ] || return 0
  for a in ${ops[@]+"${ops[@]}"}; do
    rm_target_ok "$a" || block "rm -rf on '$a' is not allowed. Only /tmp, \$TMPDIR, node_modules, dist, build, __pycache__ or a worktree are; otherwise drop -f or name a safe path. The guard does not expand variables: write the path itself (\"\$TMPDIR/x\" or /private/tmp/...), not \$T/x."
  done
  return 0
}

check_env_read() {
  local name="$1" a total n=0
  shift
  total=$#
  for a in "$@"; do
    n=$((n + 1))
    case "$a" in -*) continue ;; esac
    # cp: the last operand is the destination, only sources are reads
    [ "$name" = cp ] && [ "$n" = "$total" ] && continue
    is_env_file "$a" && block "$name on '$a' reads a real .env file. Read .env.example for variable names only."
  done
  return 0
}

is_source() {
  case "$1" in
    *.go | *.ts | *.tsx | *.js | *.jsx | *.sql) ;;
    *) return 1 ;;
  esac
  local tmpd="${TMPDIR%/}"
  case "/${1#/}" in
    /tmp/* | /private/tmp/* | '/$TMPDIR'/* | '/${TMPDIR}'/*) return 1 ;;
    */node_modules/* | */dist/* | */mocks/* | *.generated.* | *_gen.go | *.pb.go | *.gen.ts | *.d.ts) return 1 ;;
  esac
  if [ -n "$tmpd" ]; then
    case "$1" in "$tmpd"/*) return 1 ;; esac
  fi
  return 0
}

SRC_MSG="bypasses the comment and format hooks. Use Edit or Write for source files; a generator (go run gen.go > out.go, sqlc, gofmt -w) is fine."

# Hand-written source goes through Edit/Write so comment-guard and the formatter run on it.
check_source_write() {
  local name="$1" heredoc=0 a prev="" target=""
  shift
  for a in "$@"; do
    case "$a" in '<<'*) heredoc=1 ;; esac
  done
  for a in "$@"; do
    target=""
    case "$prev" in '>' | '>>' | '1>' | '1>>' | '>|') target="$a" ;; esac
    if [ -z "$target" ]; then
      case "$a" in
        '>>'?* ) target="${a#>>}" ;;
        '1>>'?* ) target="${a#1>>}" ;;
        '>|'?* ) target="${a#>|}" ;;
        '>'?* ) target="${a#>}" ;;
        '1>'?* ) target="${a#1>}" ;;
      esac
    fi
    prev="$a"
    [ -n "$target" ] && is_source "$target" || continue
    case "$name" in
      cat | echo | printf) block "$name > '$target' $SRC_MSG" ;;
    esac
    [ "$heredoc" = 1 ] && block "heredoc into '$target' $SRC_MSG"
  done
  if [ "$name" = tee ]; then
    for a in "$@"; do
      case "$a" in -*) continue ;; esac
      is_source "$a" && block "tee '$a' $SRC_MSG"
    done
  fi
  return 0
}

SCRIPT_WRITE='(open\([^)]*\.(go|tsx?|jsx?|sql)["'"'"'][[:space:]]*,[[:space:]]*["'"'"'][wax]|\.(go|tsx?|jsx?|sql)["'"'"'][[:space:]]*\)[[:space:]]*\.(write_text|open\([[:space:]]*["'"'"'][wax])|(writeFileSync|appendFileSync|writeFile)\([[:space:]]*["'"'"'][^"'"'"']*\.(go|tsx?|jsx?|sql)["'"'"'])'
check_script_write() {
  local hit
  hit=$(printf '%s' "$cmd" | grep -Eo "$SCRIPT_WRITE" | head -n 1)
  [ -n "$hit" ] || return 0
  printf '%s' "$hit" | grep -Eq '(/tmp/|\$TMPDIR|/node_modules/|_gen\.go|\.pb\.go)' && return 0
  block "$1 writing a source file ($hit) $SRC_MSG"
}

for seg in ${SEGS[@]+"${SEGS[@]}"}; do
  IFS="$US" read -ra w <<<"$seg"
  k=0
  while [ "$k" -lt "${#w[@]}" ]; do
    t="${w[$k]}"
    case "$t" in
      [A-Za-z_]*=*) k=$((k + 1)) ;;
      sudo | env | command | builtin | exec | time | nohup | nice)
        k=$((k + 1))
        while [ "$k" -lt "${#w[@]}" ] && [[ "${w[$k]}" == -* ]]; do k=$((k + 1)); done ;;
      *) break ;;
    esac
  done
  [ "$k" -lt "${#w[@]}" ] || continue
  name="${w[$k]##*/}"
  [ -n "$name" ] || name="${w[$k]}"
  args=("${w[@]:$((k + 1))}")
  check_source_write "$name" ${args[@]+"${args[@]}"}
  case "$name" in
    python | python3 | python3.* | node | perl | ruby) check_script_write "$name" ;;
  esac
  case "$name" in
    git) check_git ${args[@]+"${args[@]}"} ;;
    rm) check_rm ${args[@]+"${args[@]}"} ;;
    cat | head | tail | less | more | bat | source | . | grep | sed | awk | cp)
      check_env_read "$name" ${args[@]+"${args[@]}"} ;;
  esac
done
exit 0
