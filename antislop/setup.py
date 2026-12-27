"""`antislop init`: connect a repository to coding agents.

It writes an instruction block to AGENTS.md, which most agents read, and hook configurations for Claude Code,
Codex and Cursor, so the agent runs Antislop after edits and before it stops. Running it again updates the
same entries instead of adding new ones. Other settings in those files are kept.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .git import repository
from .hook import AGENTS

# agent: (settings file, tools that edit, seconds a hook may take after an edit and before stopping)
HOOKS = {
    "claude": (".claude/settings.json", "Edit|Write|MultiEdit", (None, None)),
    "codex": (".codex/hooks.json", "apply_patch|Edit|Write", (120, 300)),
    "cursor": (".cursor/hooks.json", "Write", (120, 300)),
}
BLOCK_START = "<!-- antislop:start -->"
BLOCK_END = "<!-- antislop:end -->"
INSTRUCTIONS = """\
## Antislop review

This repository reviews changes with Antislop, a deterministic reviewer of what a change adds.

- Before you report a task as done, run `{command} -o agent` from the repository root and resolve \
every finding it lists.
- Fix the code a finding points to. Do not delete, skip or weaken tests, add lint suppressions, or \
special-case test inputs to make findings or failing tests go away.
- Import only packages that are declared as dependencies. Add a dependency only when the task needs it and \
you have confirmed that the package exists under that exact name, and list every new dependency in your \
final message. Never declare a package just to clear a finding.
- `antislop.toml`, if it exists, holds limits that this project set. Read it before you start. Only the user may \
lift a limit or change that file.
- If a finding is wrong or the change is intended, keep the code and explain why in your final message.
"""


def marked_block(text, block):
    """Replace the Antislop block in text, or append one."""
    section = f"{BLOCK_START}\n{block.rstrip()}\n{BLOCK_END}\n"
    end = text.find(BLOCK_END)
    start = text.rfind(BLOCK_START, 0, max(end, 0))
    if start != -1:
        return text[:start] + section + text[end + len(BLOCK_END):].lstrip("\n")
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + section


def ours(handler, start):
    """Whether a hook starts Antislop, by its own name or with the command that `start` gives."""
    command = handler.get("command") if isinstance(handler, dict) else None
    return isinstance(command, str) and "--hook" in command and ("antislop" in command or command.startswith(f"{start} "))


def others(entries, start):
    """The hooks of an event without earlier ones from Antislop, which Claude Code and Codex keep in groups."""
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            entry = {**entry, "hooks": [handler for handler in entry["hooks"] if not ours(handler, start)]}
            if not entry["hooks"]:
                continue
        if not ours(entry, start):
            yield entry


def read_json(path):
    text = read_text(path)
    try:
        data = json.loads(text or "{}")
    except ValueError as error:
        raise ValueError(f"{path.name} in {path.parent.name} is not valid JSON ({error}), so nothing was changed")
    if not isinstance(data, dict):
        raise ValueError(f"{path} does not hold a JSON object, so nothing was changed")
    return data


def write_text(path, text):
    """Write a file in one step. One that exists keeps its line endings, its permissions and the links to it."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.antislop")
    windows = path.exists() and b"\r\n" in path.read_bytes()
    temporary.write_text(text, encoding="utf-8", newline="\r\n" if windows else "\n")
    if path.exists():
        shutil.copymode(path, temporary)
    os.replace(temporary, path)


def with_hooks(path, agent, command):
    """An agent's settings file with hooks after each edit and before the agent stops."""
    _, matcher, limits = HOOKS[agent]
    data = read_json(path)
    if agent == "cursor":
        data.setdefault("version", 1)
    events = data.setdefault("hooks", {})
    for name, event, limit, scope in (("PostToolUse", "post-edit", limits[0], {"matcher": matcher}), ("Stop", "stop", limits[1], {})):
        handler = {"command": f"{command} --hook {event}"} | ({"timeout": limit} if limit else {})
        if agent == "cursor":
            name, entry = name[0].lower() + name[1:], handler | scope
        else:
            entry = {**scope, "hooks": [{"type": "command", **handler}]}
        if not isinstance(events, dict) or not isinstance(events.get(name, []), list):
            raise ValueError(f"the hooks in {path.parent.name}/{path.name} have an unknown form, so nothing was changed")
        events[name] = [*others(events.get(name, []), command), entry]
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def read_text(path):
    try:
        return path.read_text(encoding="utf-8-sig") if path.exists() else ""
    except UnicodeDecodeError as error:
        raise ValueError(f"{path.name} is not saved as UTF-8, so nothing was changed") from error


def planned_files(root, agents, command):
    """Every file init writes, with its new contents. Reading all of them first keeps a failure harmless."""
    files = {root / "AGENTS.md": marked_block(read_text(root / "AGENTS.md"), INSTRUCTIONS.format(command=command))}
    if "claude" in agents:
        memory = read_text(root / "CLAUDE.md")
        if "@AGENTS.md" not in memory and (root / "CLAUDE.md").resolve() != (root / "AGENTS.md").resolve():
            files[root / "CLAUDE.md"] = (memory.rstrip("\n") + "\n\n" if memory.strip() else "") + "@AGENTS.md\n"
    return files | {(path := root / HOOKS[agent][0]): with_hooks(path, agent, command) for agent in agents}


def init(argv):
    """Run `antislop init` and return its exit status."""
    parser = argparse.ArgumentParser(prog="antislop init", description="Connect this repository to coding agents.")
    parser.add_argument("--agents", default=",".join(AGENTS), help=f"comma-separated agents to configure (default: {','.join(AGENTS)})")
    parser.add_argument("--command", default="antislop", help="how agents start Antislop, such as 'uvx antislop-check' (default: antislop)")
    args = parser.parse_args(argv)
    if not args.command.strip():
        parser.error("the command is empty")
    agents = [name.strip() for name in args.agents.split(",") if name.strip()]
    unknown = sorted(set(agents) - set(AGENTS))
    if unknown or not agents:
        parser.error(f"unknown agents: {', '.join(unknown)}" if unknown else "no agents given")
    try:
        root = repository(Path.cwd())
        for path, text in planned_files(root, agents, args.command).items():
            if read_text(path) != text:
                write_text(path, text)
                print(f"Updated {path.relative_to(root).as_posix()}")
    except (OSError, ValueError) as error:
        print(f"antislop init: {error}", file=sys.stderr)
        return 2
    if "codex" in agents:
        print("Codex runs project hooks only in a trusted project, after you review them with /hooks.")
    if "cursor" in agents:
        print("Cursor reviews each edit and when the agent stops. It also reads the Claude Code hooks in .claude/settings.json.")
    return 0
