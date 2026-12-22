"""Shared comment filter for comment-guard (per edit) and verify_before_stop (whole diff at stop).

A new comment line is flagged unless it is a tool directive, or a doc comment the repo's linter demands:
Go doc comments above exported declarations only when .golangci.* enables godot, godoclint or revive's
`exported` rule; JSDoc above `export` only when the ESLint config turns on jsdoc/require-jsdoc.
"""
import os
import re

COMMENT = {
    "go": r"^(//|/\*)", "ts": r"^(//|/\*)", "tsx": r"^(//|/\*)", "js": r"^(//|/\*)",
    "jsx": r"^(//|/\*)", "mjs": r"^(//|/\*)", "cjs": r"^(//|/\*)", "sql": r"^--",
}
DIRECTIVE = re.compile(r"^(//go:|//nolint|// ?@|// ?\+build|//export |// ?eslint-|/\* ?eslint-|// ?@ts-|"
                       r"/// ?<reference|// ?prettier-ignore|//lint:|// ?#nosec|-- name: )")
GO_EXPORTED = re.compile(r"^(func (\([^)]*\) )?[A-Z]|type [A-Z]|var [A-Z]|const [A-Z])")
GENERATED = re.compile(r"(/apispec/|/docs/swagger\.|/docs/docs\.go$|/node_modules/|/dist/|/mocks/|\.generated\.|"
                       r"_gen\.go$|\.pb\.go$|\.gen\.ts$|\.d\.ts$)")
GOLANGCI = (".golangci.yml", ".golangci.yaml", ".golangci.toml", ".golangci.json")
ESLINT = ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", "eslint.config.ts", ".eslintrc",
          ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json", ".eslintrc.yml", ".eslintrc.yaml", "package.json")
RULE = "~/.claude/rules/comments.md"


def ext(path):
    return path.rsplit(".", 1)[-1] if "." in os.path.basename(path) else ""


def checked(path):
    return ext(path) in COMMENT and not GENERATED.search("/" + path.lstrip("/"))


def _find_up(start, names, stop=None):
    d = os.path.abspath(start)
    while True:
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                try:
                    with open(p, encoding="utf-8", errors="replace") as f:
                        yield n, f.read()
                except OSError:
                    pass
        if stop and os.path.abspath(d) == os.path.abspath(stop):
            return
        parent = os.path.dirname(d)
        if parent == d:
            return
        d = parent


def _yaml_lists(text):
    """Return ({linter names under enable:}, {under disable:}, default_all) from a .golangci.yml, line based."""
    enable, disable, mode, mode_indent, default_all = set(), set(), None, -1, False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        s = line.strip()
        if re.match(r"^(default:\s*all|enable-all:\s*true)$", s):
            default_all = True
        if mode and indent <= mode_indent and not s.startswith("- "):
            mode = None
        m = re.match(r"^(enable|disable):\s*$", s)
        if m:
            mode, mode_indent = m.group(1), indent
            continue
        m = re.match(r"^- ([\w-]+)$", s)
        if mode and m:
            (enable if mode == "enable" else disable).add(m.group(1))
    return enable, disable, default_all


def _revive_exported(text):
    m = re.search(r"-\s*name:\s*exported\b(.*?)(?=\n\s*-\s*name:|\Z)", text, re.S)
    return bool(m) and not re.search(r"disabled:\s*true", m.group(1))


def go_docs_required(start, stop=None):
    for name, text in _find_up(start, GOLANGCI, stop):
        if name.endswith((".yml", ".yaml")):
            enable, disable, default_all = _yaml_lists(text)
            def on(x):
                return x in enable or (default_all and x not in disable)
        else:
            def on(x, t=text):
                return re.search(r"[\"']%s[\"']" % x, t) is not None
        if on("godot") or on("godoclint") or (on("revive") and _revive_exported(text)):
            return True
        return False
    return False


def js_docs_required(start, stop=None):
    for _, text in _find_up(start, ESLINT, stop):
        if re.search(r"jsdoc/require-jsdoc[\"']?\s*[:=,]\s*\[?\s*[\"']?(error|warn|1|2)", text):
            return True
    return False


def flag(lines, is_new, path, docs_go=False, docs_js=False):
    """Return [(index, trimmed line)] for new comment lines in `lines` that the rule does not allow."""
    pat = COMMENT.get(ext(path))
    if not pat:
        return []
    comment = re.compile(pat)
    trimmed = [ln.strip() for ln in lines]
    out, i, n = [], 0, len(trimmed)
    while i < n:
        if not comment.search(trimmed[i]):
            i += 1
            continue
        j = i
        while j < n and (comment.search(trimmed[j]) or trimmed[j].startswith("*")):
            j += 1
        nxt = trimmed[j] if j < n else ""
        doc = (docs_go and ext(path) == "go" and GO_EXPORTED.search(nxt)) or \
              (docs_js and nxt.startswith("export ") and trimmed[i].startswith("/**"))
        if not doc:
            for k in range(i, j):
                if comment.search(trimmed[k]) and not DIRECTIVE.search(trimmed[k]) and is_new(k):
                    out.append((k, trimmed[k]))
        i = j
    return out


def docs_flags(path, stop=None):
    d = os.path.dirname(os.path.abspath(path))
    if ext(path) == "go":
        return go_docs_required(d, stop), False
    return False, js_docs_required(d, stop)


ADVICE = (f"Delete them unless each passes the test in {RULE} (external quirk or intentional oddity, "
          "required swag/godoc, nolint reason). Move the reason to the commit, PR or TASK.md, the intent to a "
          "name, the ops hint to the log message.")
