"""Run Antislop from coding-agent hooks: Claude Code, Codex and Cursor.

Each agent sends its hook event as JSON on stdin and expects feedback in its own form. The agent is detected
from the event, because environment variables leak between agents started from one another.

- Claude Code and Codex: exit status 2 with the report on stderr reaches the model, after an edit and when
  the agent tries to stop. `stop_hook_active` marks a stop that a hook already continued.
- Cursor: a `stop` hook continues the agent with `{"followup_message": ...}` on stdout, and `loop_count`
  counts earlier continuations. After an edit, a `postToolUse` hook reaches the model with
  `{"additional_context": ...}`; exit status 2 does not. The command-line agent runs no `stop` hook with `--print`.

The hook blocks at most once per stop, and setup or review problems never block the agent.
"""

import json
import os
import re
import sys
import tempfile
from pathlib import Path

from .changes import review
from .git import Change, repository
from .languages import language_of
from .output import agent_report

EVENTS = ("post-edit", "stop")
UNFINISHED_WORK = ("changed-expectation", "unused-function", "unused-import", "unused-file", "missing-file", "stale-docs", "missing-companion")  # fair only once the whole change is written
AGENTS = ("claude", "codex", "cursor")
CURSOR_EVENTS = {"afterFileEdit", "stop", "postToolUse", "afterTabFileEdit", "subagentStop"}
PATCH_PATHS = re.compile(r"^\*\*\* (?:Add File|Update File|Move to): (.+?)\s*$", re.MULTILINE)


def detect_agent(payload):
    if "conversation_id" in payload or payload.get("hook_event_name") in CURSOR_EVENTS:
        return "cursor"
    if "turn_id" in payload:
        return "codex"
    return "claude"


def project_root(agent, payload):
    """The repository holding the agent's workspace, and the directory relative paths start from."""
    roots = payload.get("workspace_roots") if agent == "cursor" else None
    variable = {"claude": "CLAUDE_PROJECT_DIR", "cursor": "CURSOR_PROJECT_DIR"}.get(agent, "")
    for candidate in (*(roots if isinstance(roots, list) else ()), os.environ.get(variable), payload.get("cwd"), os.getcwd()):
        if isinstance(candidate, str) and candidate and Path(candidate).is_dir():
            return repository(candidate).resolve(), Path(candidate)


def edited_paths(agent, payload, working):
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if agent == "codex":
        names = PATCH_PATHS.findall(str(tool_input.get("command"))) if payload.get("tool_name") == "apply_patch" else []
    else:
        names = [name for key in ("file_path", "notebook_path") if isinstance(name := tool_input.get(key), str)]
    working = Path(payload["cwd"]) if isinstance(payload.get("cwd"), str) else working
    return [(working / name).resolve() for name in names]


def first_stop(agent, payload):
    """Whether no hook has continued this stop yet, so the hook may block it once."""
    if agent == "cursor":
        if payload.get("status") not in (None, "completed") or payload.get("loop_count"):
            return False
        return claim(payload)
    return payload.get("stop_hook_active") is not True


def claim(payload):
    """Cursor runs hooks from .cursor/hooks.json and .claude/settings.json alike, so answer each event once."""
    from hashlib import sha256  # slow, and only needed here
    key = "\0".join(str(payload.get(name, "")) for name in ("conversation_id", "generation_id", "loop_count", "tool_use_id"))
    marker = Path(tempfile.gettempdir()) / "antislop-hooks" / sha256(key.encode()).hexdigest()
    try:
        marker.parent.mkdir(exist_ok=True)
        with open(marker, "x"):
            return True
    except FileExistsError:
        return False
    except OSError:
        return True


def run_hook(event, *, agent=None, skip=(), select=(), on=(), base=None):
    try:
        payload = json.loads(sys.stdin.buffer.read())  # always UTF-8, unlike the text of a console on Windows
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        print("antislop: the hook expects the event JSON on stdin", file=sys.stderr)
        return 1
    agent = agent or detect_agent(payload)
    try:
        root, working = project_root(agent, payload)
        if event == "stop":
            if not first_stop(agent, payload):
                return 0
            names = None
        elif agent == "cursor" and (payload.get("hook_event_name") != "postToolUse" or not claim(payload)):
            return 0
        else:
            names = {path.relative_to(root).as_posix() for path in edited_paths(agent, payload, working)
                     if path.is_relative_to(root) and path.is_file() and language_of(path)}
            if not names:
                return 0
        result = review(Change(root, base), skip=(*skip, *UNFINISHED_WORK) if event == "post-edit" else skip, select=select, on=on,
                        only=names and names.__contains__)
    except (OSError, ValueError) as error:
        print(f"antislop: {error}", file=sys.stderr)
        return 1
    if not result.findings:
        return 0
    report = agent_report(result, applied=event == "post-edit")
    if agent == "cursor":
        print(json.dumps({"followup_message" if event == "stop" else "additional_context": report}))
        return 0
    print(report, file=sys.stderr)
    return 2
