#!/usr/bin/env python3
"""PreToolUse (Bash): exit 2 blocks the command, stderr tells Claude why."""
import json
import re
import shlex
import sys

READERS = {"cat", "head", "tail", "less", "more", "bat", "grep", "rg", "sed", "awk", "cut", "sort", "strings"}
SAFE_RM = re.compile(r"^(/private)?/tmp/[^/]|(^|/)(node_modules|dist|build)/?$")


def commands(line):
    lex = shlex.shlex(line.replace("\n", " ; "), posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split, lex.commenters = True, ""
    current = []
    for token in lex:
        if set(token) <= set(";&|()"):
            yield current
            current = []
        else:
            current.append(token)
    yield current


def is_env(token):
    name = token.rsplit("/", 1)[-1]
    return name == ".env" or (name.startswith(".env.") and name not in (".env.example", ".env.sample"))


def problem(words):
    while words and (words[0] in ("sudo", "command", "env") or re.match(r"^\w+=", words[0])):
        words = words[1:]
    if not words:
        return None
    name, args = words[0].rsplit("/", 1)[-1], words[1:]
    flags = "".join(a[1:] for a in args if re.match(r"^-[a-zA-Z]+$", a))
    if name in READERS and any(is_env(a) for a in args):
        return "reads a real .env file. Read .env.example, or give the user the command to run."
    if name == "rm" and "f" in flags and re.search("[rR]", flags):
        bad = [a for a in args if not a.startswith("-") and (".." in a or not SAFE_RM.search(a))]
        if bad:
            return f"rm -rf on {bad[0]}. Allowed: /tmp/..., node_modules, dist, build. Write the full path, no variables."
    if name == "git":
        if "push" in args and ("--force" in args or "f" in flags or any(a.startswith("+") for a in args)):
            return "force push rewrites remote history. Use --force-with-lease after the user agrees."
        if "reset" in args and "--hard" in args:
            return "git reset --hard discards local work. Use git stash push -u."
        if "clean" in args and "f" in flags:
            return "git clean -f deletes untracked files. Preview with git clean -n."
        if ("checkout" in args or "restore" in args) and "." in args:
            return "discards every uncommitted change. Name the files."
        if "branch" in args and "D" in flags:
            return "git branch -D deletes unmerged work. Use git branch -d."
    return None


def main():
    line = (json.load(sys.stdin).get("tool_input") or {}).get("command") or ""
    try:
        parts = list(commands(line))
    except ValueError:
        parts = [part.split() for part in re.split(r"[;&|\n]+", line)]
    for words in parts:
        reason = problem(words)
        if reason:
            print(f"guard: {reason}", file=sys.stderr)
            sys.exit(2)


main()
