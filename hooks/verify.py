#!/usr/bin/env python3
"""SubagentStop: developer may not stop while build, vet or tests of the Go packages it edited fail."""
import json
import subprocess
import sys
from pathlib import Path


def edited_go_files(transcript):
    files = set()
    for line in Path(transcript).read_text(errors="replace").splitlines():
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("name") in ("Edit", "Write"):
                path = Path((block.get("input") or {}).get("file_path") or "")
                if path.suffix == ".go" and path.parent.is_dir():
                    files.add(path.resolve())
    return files


def packages_by_module(files):
    modules = {}
    for file in files:
        root = next((d for d in file.parents if (d / "go.mod").exists()), None)
        if root:
            modules.setdefault(root, set()).add(f"./{file.parent.relative_to(root)}")
    return modules


def main():
    data = json.load(sys.stdin)
    if data.get("agent_type") != "developer" or data.get("stop_hook_active"):
        return
    if (data.get("last_assistant_message") or "").lstrip("*`# ").startswith(("NEEDS_REPLAN", "BLOCKED")):
        return
    transcript = data.get("agent_transcript_path")
    if not transcript or not Path(transcript).exists():
        return
    for root, packages in packages_by_module(edited_go_files(transcript)).items():
        for command in (["go", "build", "./..."], ["go", "vet", *sorted(packages)], ["go", "test", *sorted(packages)]):
            run = subprocess.run(command, cwd=root, capture_output=True, text=True)
            if run.returncode:
                output = (run.stdout + run.stderr)[-3000:]
                print(f"verify: `{' '.join(command)}` fails in {root}\n{output}", file=sys.stderr)
                sys.exit(2)


main()
