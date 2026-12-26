"""Exercise hook planning and real shell launches with isolated mock scripts."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "claude-codex-bridge/scripts"))
from project_hooks import hook_changes


class HookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.script = self.root / "Local agent & user's tool" / "bridge.py"
        self.script.parent.mkdir()
        self.script.write_text(
            "import sys, json\n"
            "print(json.dumps([sys.argv[1:], json.load(sys.stdin), sys.flags.isolated]))\n",
            encoding="utf-8",
        )
        self.claude = self.root / ".claude/settings.local.json"
        self.codex = self.root / ".codex/hooks.json"

    def plan(self, remove=False):
        return hook_changes(self.root, self.script, remove=remove)

    def test_add_replan_and_remove(self):
        changes = self.plan()
        self.assertEqual(set(changes), {self.claude, self.codex})
        for path, data in changes.items():
            self.assertFalse(path.parent.exists())
            hooks = json.loads(data)["hooks"]
            events = {"SessionStart", "Stop", "PreCompact"}
            if path == self.claude:
                events.add("StopFailure")
            self.assertEqual(set(hooks), events)
            path.parent.mkdir()
            path.write_bytes(data)
        self.assertEqual(self.plan(), {})
        self.script.unlink()
        self.assertEqual(self.plan(remove=True), {self.claude: None, self.codex: None})

    def test_preserves_unrelated_hooks_and_settings(self):
        unrelated = {"type": "command", "command": "echo bridge.py hook --agent codex"}
        config = {"env": {"LANG": "en"}, "hooks": {
            "Stop": [{"matcher": "*", "hooks": [unrelated]}],
            "UserPromptSubmit": [],
        }}
        for path in (self.claude, self.codex):
            path.parent.mkdir()
            path.write_text(json.dumps(config), encoding="utf-8-sig")
        for path, data in self.plan().items():
            self.assertEqual(json.loads(data)["hooks"]["Stop"][0], config["hooks"]["Stop"][0])
            path.write_bytes(data)
        self.assertEqual(self.plan(), {})
        for data in self.plan(remove=True).values():
            self.assertEqual(json.loads(data), config)

    def test_does_not_delete_user_handler_added_to_same_group(self):
        config = json.loads(self.plan()[self.codex])
        extra = {"type": "command", "command": "echo hello"}
        config["hooks"]["Stop"][0]["hooks"].append(extra)
        self.codex.parent.mkdir()
        self.codex.write_text(json.dumps(config), encoding="utf-8")
        self.assertEqual(json.loads(self.plan(remove=True)[self.codex]),
                         {"hooks": {"Stop": [{"hooks": [extra]}]}})

    def test_rejects_bad_settings(self):
        self.codex.parent.mkdir()
        for raw in ("", "{", "[]", '{"hooks": {},"hooks":{}}', '{"hooks": null}',
                    '{"hooks": {"Stop": [null]}}', '{"hooks": {"Stop": [{"hooks": [1]}]}}',
                    '{"timeout": NaN}'):
            with self.subTest(raw=raw):
                self.codex.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.plan()
                self.assertEqual(self.codex.read_text(encoding="utf-8"), raw)
        self.assertFalse(self.claude.parent.exists())

    def test_rejects_redirected_parent(self):
        target = self.root / "elsewhere"
        target.mkdir()
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(target), str(self.codex.parent))
        else:
            self.codex.parent.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.plan()

    def check_run(self, command, agent):
        event = {"hook_event_name": "SessionStart", "cwd": str(self.root)}
        result = subprocess.run(command, cwd=self.root, input=json.dumps(event).encode(),
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), [["hook", "--agent", agent], event, 1])

    def test_exec_and_shell_with_literal_paths(self):
        for directory in (self.script.parent, self.root / "Cash$true %TEMP% ! & 'example'"):
            if directory != self.script.parent:
                directory.mkdir()
                self.script = Path(shutil.copy2(self.script, directory / "bridge.py"))
            plan = self.plan()
            claude = json.loads(plan[self.claude])["hooks"]["SessionStart"][0]["hooks"][0]
            self.check_run([claude["command"], *claude["args"]], "claude")
            codex = json.loads(plan[self.codex])["hooks"]["SessionStart"][0]["hooks"][0]
            if os.name != "nt":
                self.check_run(["/bin/sh", "-c", codex["command"]], "codex")
                continue
            cmd = codex["commandWindows"]
            self.check_run(f'cmd.exe /D /C "{cmd}"', "codex")
            for shell in ("powershell.exe", "pwsh.exe"):
                if shutil.which(shell):
                    self.check_run([shell, "-NoProfile", "-NonInteractive", "-Command", cmd], "codex")


if __name__ == "__main__":
    unittest.main()
