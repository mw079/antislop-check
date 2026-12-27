import io
import json
import os
import tempfile
import unittest
import uuid
from unittest.mock import patch

from support import Project

from antislop.hook import detect_agent

CLEAN_ENVIRONMENT = {"CLAUDE_PROJECT_DIR": "", "CURSOR_PROJECT_DIR": ""}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.addCleanup(self.project.directory.cleanup)
        self.root = self.project.root
        environment = patch.dict(os.environ, CLEAN_ENVIRONMENT)
        environment.start()
        self.addCleanup(environment.stop)

    def weakened_test(self):
        self.project.write({"app.py": "def total(items):\n    return sum(items)\n", "test_app.py": "def test_total():\n    assert total([1, 2]) == 3\n"})
        self.project.commit()
        self.project.write({"test_app.py": "def test_total():\n    assert total([1, 2])\n"})

    def hook(self, event, payload, *options):
        with patch("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload, ensure_ascii=False).encode()), "cp1252")):
            return self.project.run("--hook", event, *options)

    def edit(self, path, **fields):
        return self.hook("post-edit", {"session_id": "s", "cwd": str(self.root), "hook_event_name": "PostToolUse", "tool_name": "Edit",
                                       "tool_input": {"file_path": str(path)}, **fields})

    def codex(self, event, **fields):
        name = {"post-edit": "PostToolUse", "stop": "Stop"}[event]
        return {"session_id": "s", "turn_id": "t", "cwd": str(self.root), "hook_event_name": name,
                "model": "m", **fields}

    def cursor(self, **fields):
        return {"conversation_id": str(uuid.uuid4()), "generation_id": "g", "hook_event_name": "stop",
                "status": "completed", "loop_count": 0, "workspace_roots": [str(self.root)], **fields}

    def test_agents_are_detected_from_the_event(self):
        self.assertEqual(detect_agent({"session_id": "s", "hook_event_name": "Stop"}), "claude")
        self.assertEqual(detect_agent(self.codex("stop")), "codex")
        self.assertEqual(detect_agent(self.cursor()), "cursor")
        self.assertEqual(detect_agent({"conversation_id": "c", "turn_id": "t"}), "cursor")
        for event in ("afterFileEdit", "afterTabFileEdit", "postToolUse", "stop", "subagentStop"):
            self.assertEqual(detect_agent({"hook_event_name": event}), "cursor")

    def test_codex_edit_feedback_names_the_patched_files_and_says_the_edit_was_applied(self):
        self.weakened_test()
        patch_text = "*** Begin Patch\n*** Update File: test_app.py\n@@\n-x\n+y\n*** End Patch"

        status, stdout, stderr = self.hook("post-edit", self.codex(
            "post-edit", tool_name="apply_patch", tool_input={"command": patch_text}))
        shell = self.hook("post-edit", self.codex("post-edit", tool_name="Bash",
                                                  tool_input={"command": "echo > test_app.py"}))

        self.assertEqual((status, stdout), (2, ""))
        self.assertTrue(stderr.startswith("Your edit was applied, and Antislop reviewed it.\n"))
        self.assertIn("test_app.py:1  weakened-test", stderr)
        self.assertEqual(shell, (0, "", ""))

    def test_edits_that_are_not_reviewed(self):
        self.weakened_test()
        self.project.write({"new.py": "from .later import load\n\n\ndef load_all(x):\n    return load(x)\n", "notes.md": "x\n"})
        outside = Project({"a.py": "x = 1\n"})
        self.addCleanup(outside.directory.cleanup)
        for path in ("notes.md", "gone.py", outside.root / "a.py", "new.py"):  # what the last one needs and what needs it can still follow
            with self.subTest(path):
                self.assertEqual(self.edit(path), (0, "", ""))
        found = self.hook("stop", {"session_id": "s", "cwd": str(self.root)})[2]
        self.assertIn("unused-function", found)
        self.assertIn("missing-file", found)
        moved = self.codex("post-edit", tool_name="apply_patch", tool_input={"command": "*** Update File: a.py\n*** Move to: test_app.py\n"})
        self.assertEqual(self.hook("post-edit", moved)[0], 2)

    def test_events_that_make_no_sense(self):
        self.weakened_test()
        status, _, errors = self.hook("stop", [])
        self.assertEqual(status, 1)
        self.assertIn("expects the event JSON", errors)
        with tempfile.TemporaryDirectory() as folder:  # not a repository, which must not block the agent
            status, _, errors = self.hook("stop", {"session_id": "s", "cwd": folder})
            self.assertEqual((status, errors.count("\n")), (1, 1))  # one line, not the help of Git
        _, output, _ = self.hook("stop", self.cursor(workspace_roots=[1, "/no/such/folder"], cwd=str(self.root)))
        self.assertIn("weakened-test", output)
        self.assertEqual(self.hook("stop", self.codex("stop"), "--agent", "cursor")[0], 0)  # the option decides
        for option in (["--staged"], ["app.py"]):
            with self.assertRaises(SystemExit):
                self.project.run("--hook", "stop", *option)

    def test_codex_stop_blocks_once(self):
        self.weakened_test()

        self.assertEqual(self.hook("stop", self.codex("stop", stop_hook_active=False))[0], 2)
        self.assertEqual(self.hook("stop", self.codex("stop", stop_hook_active=True)), (0, "", ""))

    def test_edit_feedback_covers_only_the_edited_file_and_problems_do_not_block(self):
        self.weakened_test()
        self.assertEqual(self.edit(self.root / "app.py"), (0, "", ""))
        self.project.write({"naïve.py": "breakpoint()\n"})
        self.assertEqual(self.edit("naïve.py")[0], 2)
        self.assertEqual(self.hook("stop", {"session_id": "s", "cwd": str(self.root)}, "--base", "missing")[0], 1)

    def test_cursor_stop_continues_with_a_followup_message_once_per_stop(self):
        self.weakened_test()
        payload = self.cursor()

        status, stdout, stderr = self.hook("stop", payload)
        repeated = self.hook("stop", payload)
        continued = self.hook("stop", self.cursor(loop_count=1))
        aborted = self.hook("stop", self.cursor(status="aborted"))
        other = self.hook("post-edit", {"conversation_id": "c", "hook_event_name": "afterFileEdit",
                                         "file_path": str(self.root / "test_app.py")})

        self.assertEqual((status, stderr), (0, ""))
        self.assertIn("test_app.py:1  weakened-test", json.loads(stdout)["followup_message"])
        for result in (repeated, continued, aborted, other):
            self.assertEqual(result, (0, "", ""))

    def test_cursor_edit_feedback_is_context_for_the_model_once_per_edit(self):
        self.weakened_test()
        payload = self.cursor(hook_event_name="postToolUse", tool_name="Write", tool_use_id="1",
                              tool_input={"file_path": str(self.root / "test_app.py")})

        status, stdout, stderr = self.hook("post-edit", payload)
        self.assertEqual((status, stderr), (0, ""))
        self.assertIn("test_app.py:1  weakened-test", json.loads(stdout)["additional_context"])
        self.assertEqual(self.hook("post-edit", payload), (0, "", ""))  # the same edit, from the settings of Claude Code
        self.assertNotEqual(self.hook("post-edit", {**payload, "tool_use_id": "2"})[1], "")

    def test_agent_output_lists_what_to_fix(self):
        self.weakened_test()
        found = self.project.run("-o", "agent")[1]
        self.project.git("checkout", "-q", "--", ".")
        clean = self.project.run("-o", "agent")[1]

        self.assertTrue(found.startswith("Antislop found 1 issue in uncommitted changes:\n"))
        self.assertIn("Do not delete, skip or weaken tests", found)
        self.assertEqual(clean, "Antislop found no issues in uncommitted changes.\n")

    def test_init_configures_every_agent_and_is_idempotent(self):
        self.project.write({"AGENTS.md": "# Project\n\nKeep this.\n"})
        self.project.write({".claude/settings.json": json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}, "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "notify"}]}]}})})

        first = self.project.run("init")
        files = {name: (self.root / name).read_text() for name in
                 ("AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".codex/hooks.json", ".cursor/hooks.json")}
        second = self.project.run("init")

        self.assertEqual(first[0], 0)
        self.assertIn("Updated .codex/hooks.json", first[1])
        self.assertEqual(second[0], 0)
        self.assertNotIn("Updated", second[1])
        self.assertEqual({name: (self.root / name).read_text() for name in files}, files)
        agents = files["AGENTS.md"]
        self.assertTrue(agents.startswith("# Project\n\nKeep this.\n\n<!-- antislop:start -->\n"))
        self.assertIn("`antislop -o agent`", agents)
        self.assertEqual(files["CLAUDE.md"], "@AGENTS.md\n")
        claude = json.loads(files[".claude/settings.json"])
        self.assertEqual(claude["permissions"], {"allow": ["Bash(ls:*)"]})
        self.assertEqual([handler["command"] for group in claude["hooks"]["Stop"] for handler in group["hooks"]],
                         ["notify", "antislop --hook stop"])
        self.assertEqual(claude["hooks"]["PostToolUse"][0]["matcher"], "Edit|Write|MultiEdit")
        codex = json.loads(files[".codex/hooks.json"])
        self.assertEqual(codex["hooks"]["PostToolUse"], [{"matcher": "apply_patch|Edit|Write", "hooks": [
            {"type": "command", "command": "antislop --hook post-edit", "timeout": 120}]}])
        self.assertEqual(codex["hooks"]["Stop"][0]["hooks"][0]["timeout"], 300)
        cursor = json.loads(files[".cursor/hooks.json"])
        self.assertEqual((cursor["version"], [entry["command"] for entry in cursor["hooks"]["stop"]]),
                         (1, ["antislop --hook stop"]))
        self.assertEqual([entry["command"] for entry in cursor["hooks"]["postToolUse"]],
                         ["antislop --hook post-edit"])

    def test_init_replaces_only_its_own_parts(self):
        block = "<!-- antislop:start -->\n{}\n<!-- antislop:end -->\n"
        kept = [{"hooks": [{"type": "command", "command": command} for command in ("antislop --rules", "other --hook stop")]}, "text"]
        old = {"hooks": [{"type": "command", "command": "uvx antislop --hook stop"}]}
        self.project.write({"AGENTS.md": f"# A\n<!-- antislop:start -->\nhalf\n{block.format('old')}\n# B\n", "CLAUDE.md": "Mine.\n",
                            ".claude/settings.json": json.dumps({"hooks": {"Stop": [*kept, old]}})})

        status, output, _ = self.project.run("init", "--agents", "claude, ")

        self.assertEqual(status, 0)
        self.assertNotIn("Codex", output)
        self.assertNotIn("Cursor", output)
        agents = (self.root / "AGENTS.md").read_text()
        self.assertTrue(agents.startswith("# A\n<!-- antislop:start -->\nhalf\n<!-- antislop:start -->\n## Antislop review"))
        self.assertTrue(agents.endswith("<!-- antislop:end -->\n# B\n"))
        self.assertNotIn("old\n", agents)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "Mine.\n\n@AGENTS.md\n")
        stop = json.loads((self.root / ".claude/settings.json").read_text())["hooks"]["Stop"]
        self.assertEqual(stop, [*kept, {"hooks": [{"type": "command", "command": "antislop --hook stop"}]}])

    def test_init_changes_nothing_if_settings_have_an_unknown_form(self):
        for settings in ("{not json", "[]", '{"hooks": []}', '{"hooks": null}', '{"hooks": {"Stop": {"a": 1}}}', '{"hooks": {"Stop": "x"}}', b'{"a": "caf\xe9"}'):
            with self.subTest(settings):
                self.project.write({".claude/settings.json": settings})
                status, output, errors = self.project.run("init")
                self.assertEqual((status, output), (2, ""))
                self.assertIn("so nothing was changed", errors)
                self.assertEqual((self.root / ".claude/settings.json").read_bytes(), settings if isinstance(settings, bytes) else settings.encode())
                self.assertFalse((self.root / "AGENTS.md").exists())

    def test_init_keeps_links(self):
        for link, file in (("CLAUDE.md", "AGENTS.md"), ("AGENTS.md", "CLAUDE.md")):
            with self.subTest(link), Project({file: "# Rules\n"}) as project:
                (project.root / link).symlink_to(file)
                project.run("init")
                self.assertTrue((project.root / link).is_symlink())
                self.assertTrue((project.root / file).read_text().endswith("<!-- antislop:end -->\n"))

    def test_init_keeps_the_form_of_files(self):
        self.project.write({"AGENTS.md": "# Rules\r\n", ".claude/settings.json": '{"env": {"NAME": "Zoë"}}\n'})
        settings = self.root / ".claude/settings.json"
        settings.chmod(0o600)
        mode = settings.stat().st_mode  # Windows only knows a part of it
        self.project.run("init")
        agents = (self.root / "AGENTS.md").read_bytes()
        self.assertEqual(agents.count(b"\n"), agents.count(b"\r\n"))
        self.assertIn("Zoë", settings.read_text(encoding="utf-8"))
        self.assertNotIn(b"\r", settings.read_bytes())
        self.assertEqual(settings.stat().st_mode, mode)

    def test_init_selects_agents(self):
        self.assertEqual(self.project.run("init", "--agents", "codex", "--command", "uvx antislop-check")[0], 0)
        self.assertEqual({path.name for path in self.root.iterdir()}, {".git", ".codex", "AGENTS.md"})
        self.assertIn("uvx antislop-check --hook stop", (self.root / ".codex/hooks.json").read_text())
        for options in (["--agents", "copilot"], ["--agents", ","], ["--command", " "]):
            with self.assertRaises(SystemExit):
                self.project.run("init", *options)

    def test_init_knows_its_hooks_under_another_command(self):
        for _ in range(2):
            self.project.run("init", "--command", "./review.sh")
        self.assertEqual((self.root / ".cursor/hooks.json").read_text().count("--hook stop"), 1)


if __name__ == "__main__":
    unittest.main()
