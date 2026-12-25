# Jigkit

A small Claude Code setup for daily work on Go services: 4 rules, 3 skills, 4 agents, 2 hooks.

Rules, skills and agents are instructions: Claude reads them and decides. Hooks are code that Claude Code runs, so Claude cannot skip them.

| Part | What it does | When it loads |
|---|---|---|
| `rules/` | Git, safety, how to work with me, context and history | Every session |
| `skills/` | `work` (one task from goal to handover), `go-service`, `sdk-wrapper` | Name and description at start; the body on `/name` or when the work matches |
| `agents/` | `architect`, `tester`, `developer`, `reviewer` | When `/work` or the main session calls one; each has its own context |
| `hooks/guard.py` | Blocks dangerous Bash commands and reads of real `.env` files | Before every Bash command |
| `hooks/verify.py` | Sends `developer` back once if build, vet or tests fail in the Go packages it edited | When `developer` stops |

## How a task runs

`/work <name>` → `architect` plans → **you approve** → `tester` writes tests → `developer` writes code → `verify.py` checks → `reviewer` looks for problems → **you decide**.

Bugs and small work skip `architect`. Changes to money, auth or data get an extra `reviewer` run on that angle only.

## Install

Needs Python 3, Git, and Go for `verify.py`. Try it first without touching your current setup:

```bash
export CLAUDE_CONFIG_DIR=~/.claude-mini && ./install.sh && claude
```

Then install it for real, in a new terminal:

```bash
./install.sh
```

It links the files into `~/.claude` and never overwrites: a name that already exists is skipped. If you already have a `settings.json`, copy the `hooks` and `deny` parts from this one by hand.

To check the hooks, ask Claude to run `git reset --hard`. It must be blocked. To uninstall, delete the links and those two parts of `settings.json`.

## Context of an application

This lives in the application's workspace, not in the kit:

```text
workspace/
├── CLAUDE.md              map of the services, shared conventions (about 300 words)
├── knowledge/
│   ├── history.md         all past work, one line each, newest first
│   ├── flows/             one page per business flow
│   ├── contracts/         APIs and events between services
│   └── research/          analyses you asked for
├── work/<slug>/TASK.md    one file per task
└── <repo>/CLAUDE.md       what the service does, commands, what must not break (100-200 words)
```

With a single repo, put `knowledge/` and `work/` inside it. Do not list folders or functions in `CLAUDE.md`: the code shows them, and the list goes stale.

## Changing the kit

Add something when the same mistake happens a second time. If a machine can detect it, put it in a hook; if not, add one line to a rule. Then run the tests:

```bash
python3 -m unittest discover -s tests
```

This repo is public. Run `git config core.hooksPath .githooks` once, so commits are checked for secrets and for the names in your denylist (see `denylist.example.txt`).
