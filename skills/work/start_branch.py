#!/usr/bin/env python3
"""Start and finish a task branch in the repo's main checkout, so .env and secrets stay where they are.

Usage:
  start_branch.py start <repo> <branch>   switch to the default branch, pull, create or switch to <branch>
  start_branch.py finish <repo>           after the PR is merged: back to the default branch, pull, delete the branch

Exit 2 when tracked files have uncommitted changes: nothing is switched, stashed or overwritten.
"""
import argparse
import json
import shutil
import subprocess
import sys


def git(repo, *args, check=True):
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=120)
    if check and out.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {out.stderr.strip() or out.stdout.strip()}")
    return out


def default_branch(repo):
    ref = git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False).stdout.strip()
    if ref:
        return ref.split("/", 1)[1]
    for name in ("main", "master"):
        if git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}", check=False).returncode == 0:
            return name
    sys.exit("cannot tell the default branch: set it with `git remote set-head origin --auto`")


def has_remote(repo):
    return bool(git(repo, "remote", check=False).stdout.split())


def block_if_dirty(repo, action):
    dirty = git(repo, "status", "--porcelain", "--untracked-files=no").stdout.splitlines()
    if dirty:
        files = "\n".join(f"  {line}" for line in dirty)
        print(f"cannot {action}: tracked files have uncommitted changes in {repo}\n{files}\n"
              "Ask the user whether to commit, stash or discard them. Nothing was changed.", file=sys.stderr)
        sys.exit(2)


def untracked(repo):
    out = git(repo, "status", "--porcelain", "--untracked-files=normal").stdout.splitlines()
    return [line[3:] for line in out if line.startswith("??")]


def update_default(repo, default):
    git(repo, "switch", default)
    if has_remote(repo):
        git(repo, "pull", "--ff-only", "origin", default)


def start(repo, branch):
    current = git(repo, "branch", "--show-current").stdout.strip()
    default = default_branch(repo)
    if current == branch:
        state = "already_on_branch"
    else:
        block_if_dirty(repo, f"switch to {branch}")
        exists = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode == 0
        if exists:
            git(repo, "switch", branch)
            state = "switched"
        else:
            update_default(repo, default)
            git(repo, "switch", "-c", branch)
            state = "created"
    base = git(repo, "merge-base", "HEAD", default).stdout.strip()
    return {"repo": repo, "branch": branch, "state": state, "default": default, "base": base,
            "untracked_carried_over": untracked(repo)}


def is_merged(repo, branch, default):
    ref = f"origin/{default}" if has_remote(repo) else default
    if git(repo, "merge-base", "--is-ancestor", branch, ref, check=False).returncode == 0:
        return True
    if not shutil.which("gh"):
        return False
    out = subprocess.run(["gh", "pr", "list", "--head", branch, "--state", "merged", "--json", "number"],
                         cwd=repo, capture_output=True, text=True, timeout=60)
    return out.returncode == 0 and out.stdout.strip() not in ("", "[]")


def finish(repo):
    default = default_branch(repo)
    branch = git(repo, "branch", "--show-current").stdout.strip()
    block_if_dirty(repo, f"leave {branch}")
    if has_remote(repo):
        git(repo, "fetch", "origin", default)
    if branch == default:
        update_default(repo, default)
        return {"repo": repo, "branch": default, "deleted": None}
    if not is_merged(repo, branch, default):
        print(f"{branch} is not merged into {default}: stayed on {branch}, nothing deleted", file=sys.stderr)
        sys.exit(3)
    update_default(repo, default)
    git(repo, "branch", "-D", branch)
    return {"repo": repo, "branch": default, "deleted": branch}


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("repo")
    s.add_argument("branch")
    f = sub.add_parser("finish")
    f.add_argument("repo")
    a = p.parse_args()
    repo = git(a.repo, "rev-parse", "--show-toplevel").stdout.strip()
    result = start(repo, a.branch) if a.cmd == "start" else finish(repo)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
