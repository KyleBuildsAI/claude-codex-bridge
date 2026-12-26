"""End-to-end exercises use isolated homes. No real agent or model is invoked."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "claude-codex-bridge/scripts"
sys.path.insert(0, str(SCRIPTS))
import records as db


class Bridge(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.sandbox = Path(scratch.name).resolve()
        self.project = self.sandbox / "Lumen + Render"
        self.project.mkdir()
        self.vault = self.sandbox / "Lumen notes"
        (self.vault / ".obsidian").mkdir(parents=True)
        (self.vault / "Development log.md").write_text("private text")
        self.state = self.sandbox / "private"
        self.env = dict(os.environ, CLAUDE_CODEX_BRIDGE_HOME=str(self.state),
                        USERPROFILE=str(self.sandbox), HOME=str(self.sandbox),
                        APPDATA=str(self.sandbox), XDG_CONFIG_HOME=str(self.sandbox),
                        CODEX_HOME=str(self.sandbox / ".codex"),
                        CLAUDE_CONFIG_DIR=str(self.sandbox / ".claude"))
        self.env.pop("CODEX_THREAD_ID", None)

    def cli(self, *args, event=None, fail=False):
        run = subprocess.run([sys.executable, "-I", "-B", SCRIPTS / "bridge.py", *args],
                             env=self.env, cwd=self.sandbox, capture_output=True,
                             input=json.dumps(event).encode() if event else b"", timeout=18)
        if fail:
            self.assertNotEqual(run.returncode, 0, run.stdout)
            return run.stderr.decode()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(run.stderr, run.stderr)
        return json.loads(run.stdout) if run.stdout else {}

    def enable(self, *extra):
        return self.cli("enable", self.project, "--confirm", "--vault", self.vault, *extra)

    def save(self, base, agent="codex", goal="Fix reports", fail=False):
        return self.cli("save", self.project, "--base", base, "--agent", agent, "--goal", goal,
                        "--done", "Updated reports.py", "--checks", "5 passed. Hardware pending.",
                        "--next", "Review export", fail=fail)

    def test_discovery_requires_confirmation_and_vault_choice(self):
        self.assertEqual(self.cli("find", "Lumen + Render")["projects"][0]["path"], str(self.project))
        info = self.cli("inspect", self.project)
        self.assertEqual(info["vault_candidates"][0]["path"], str(self.vault))
        self.assertIsNone(self.cli("resume", self.project)["mapping"])
        self.cli("enable", self.project, "--no-vault", fail=True)
        self.cli("enable", self.project, "--confirm", fail=True)
        self.cli("enable", self.project, "--confirm", "--vault", self.project, fail=True)
        self.assertFalse(self.state.exists())
        self.assertEqual(list(self.project.iterdir()), [])

    def test_round_trip_both_agents_and_stale_writer(self):
        a = self.enable()
        b = self.save(a["base"])
        info = self.cli("resume", self.project)
        self.assertIn("Updated by codex", info["handoff"])
        self.assertIn("Development log.md", info["vault_notes"])
        self.assertNotIn("private text", str(info))
        self.assertNotIn(str(self.vault), info["handoff"])
        self.assertIn("Checkpoint changed", self.save(a["base"], "claude", fail=True))
        self.save(b["base"], "claude")
        self.assertIn("Updated by claude", self.cli("resume", self.project)["handoff"])
        self.assertIn("Updated by codex", next(self.state.rglob("previous.md")).read_text())
        self.assertEqual((self.vault / "Development log.md").read_text(), "private text")

    def test_start_picks_only_project_vault_and_reuses_mapping(self):
        inside = self.project / "My Vault"
        (inside / ".obsidian").mkdir(parents=True)
        (inside / "PLAN.md").touch()
        first = self.cli("start", self.project)
        self.assertEqual(first["mapping"]["vault"], str(inside))
        self.assertEqual(first["vault_notes"], ["PLAN.md"])
        self.assertFalse(first["mapping"]["hooks"])
        self.assertFalse((self.project / ".codex/hooks.json").exists())
        self.assertFalse((self.project / ".claude/settings.local.json").exists())
        updated = self.save(first["base"], "claude")
        (self.project / "Second Vault/.obsidian").mkdir(parents=True)
        again = self.cli("start", self.project)
        self.assertEqual(again["mapping"]["vault"], str(inside))
        self.assertEqual(again["base"], updated["base"])
        self.assertEqual(again["updated"], [])

    def test_start_ambiguous_vault_does_not_create_project_files(self):
        for folder in ("Work", "Other"):
            (self.project / folder / ".obsidian").mkdir(parents=True)
        failure = self.cli("start", self.project, fail=True)
        self.assertIn("--vault", failure)
        self.assertFalse((self.project / "CLAUDE.md").exists())
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertFalse((self.project / "HANDOFF.md").exists())
        self.assertFalse(list(self.state.rglob("project.json")))
        mapping = self.cli("start", self.project, "--vault", self.vault)["mapping"]
        self.assertEqual(mapping["vault"], str(self.vault))
        self.cli("start", self.project, "--no-vault", fail=True)

    def test_start_no_vault_ignores_unrelated_registry_and_nearby_ones(self):
        self.cli("start", self.project.name, fail=True)
        self.cli("start", self.sandbox, fail=True)
        self.assertFalse(self.state.exists())
        config = self.sandbox / "obsidian/obsidian.json"
        config.parent.mkdir()
        config.write_text(json.dumps({"vaults": {"A": {"path": str(self.vault)}}}))
        result = self.cli("start", self.project)
        self.assertIsNone(result["mapping"]["vault"])
        self.assertNotIn("vault_notes", result)

    def test_import_preserves_frontmatter_and_existing_rule_locations(self):
        original = b"\xef\xbb\xbf---\r\nname: Sample\r\n---\r\n# Guidelines\r\n"
        (self.project / "CLAUDE.md").write_bytes(original)
        (self.project / ".claude").mkdir()
        (self.project / ".claude/CLAUDE.md").write_bytes(b"other rules")
        (self.project / "HANDOFF.md").write_bytes(b"other system")
        a = self.cli("start", self.project, "--no-vault")
        name = db.NOTES[1]
        self.assertEqual(a["mapping"]["file"], name)
        for path, target in [("CLAUDE.md", name), (".claude/CLAUDE.md", "../" + name)]:
            text = (self.project / path).read_text(encoding="utf-8")
            self.assertEqual(text.splitlines().count("@" + target), 1)
            self.assertNotIn("@HANDOFF.md", text)
        self.assertTrue((self.project / "CLAUDE.md").read_bytes().startswith(original.split(b"#")[0]))
        self.assertEqual(self.cli("start", self.project)["updated"], [])
        self.cli("disable", self.project, "--confirm")
        self.assertEqual((self.project / "CLAUDE.md").read_bytes(), original)
        self.assertEqual((self.project / ".claude/CLAUDE.md").read_bytes(), b"other rules")
        self.assertEqual((self.project / "HANDOFF.md").read_bytes(), b"other system")

    def test_existing_manual_import_is_not_duplicated_or_removed(self):
        template = b"@HANDOFF.md\n\n# Existing project rules\n"
        route = self.project / "CLAUDE.md"
        route.write_bytes(template)
        self.cli("start", self.project)
        self.assertEqual(self.cli("start", self.project)["updated"], [])
        self.assertEqual(route.read_bytes().count(b"@HANDOFF.md"), 1)
        self.cli("disable", self.project, "--confirm")
        self.assertEqual(route.read_bytes(), template)

    def test_import_examples_and_checkpoint_references_only_load_the_real_note(self):
        path = self.project / "CLAUDE.md"
        example = b"Examples\n\n~~~text\n@HANDOFF.md\n~~~\n"
        path.write_bytes(example)
        result = self.cli("start", self.project)
        self.assertIn("@HANDOFF.md", path.read_text().split("Examples")[0].splitlines())
        self.save(result["base"], goal="Discuss @docs/example.md without importing it.")
        self.assertNotIn("@docs/example.md", (self.project / "HANDOFF.md").read_text())
        self.assertEqual(self.cli("start", self.project)["updated"], [])
        self.cli("disable", self.project, "--confirm")
        self.assertEqual(path.read_bytes(), example)

    def test_start_never_links_a_separate_nested_checkout(self):
        other = self.project / "other"
        (other / ".git").mkdir(parents=True)
        (other / "Other Vault/.obsidian").mkdir(parents=True)
        info = self.cli("start", self.project)
        self.assertIsNone(info["mapping"]["vault"])
        self.assertFalse((other / "HANDOFF.md").exists())

    def test_start_upgrades_legacy_routing_and_preserves_user_edits(self):
        note = self.project / "CLAUDE.md"
        note.write_bytes((db.route("HANDOFF.md") + "Keep this\n").encode())
        self.cli("start", self.project)
        self.assertEqual(note.read_text().splitlines().count("@HANDOFF.md"), 1)
        self.assertEqual(note.read_text().count(db.MARK), 1)
        changed = note.read_bytes().replace(b"Before project work", b"Locally edited")
        note.write_bytes(changed)
        self.cli("start", self.project, fail=True)
        self.assertEqual(note.read_bytes(), changed)

    def test_unlinked_and_linked_projects_report_other_handoffs(self):
        folder = self.project / ".handoff"
        folder.mkdir()
        (self.project / "sub/.handoffs").mkdir(parents=True)
        expected = {".handoff/CODEX_HANDOFF.md", ".handoff/LOG.md", ".handoff/PASTE_INTO_CODEX.txt"}
        for path in expected:
            (self.project / path).write_text("private handoff contents")
        for operation in ("inspect", "resume"):
            report = self.cli(operation, self.project)
            self.assertEqual(set(report["existing_handoffs"]), expected)
            self.assertEqual(set(report["handoff_folders"]), {".handoff", "sub/.handoffs"})
            self.assertTrue(expected.issubset(report["project_notes"]))
            self.assertNotIn("private handoff contents", str(report))
        self.assertFalse(self.state.exists())
        self.enable()
        report = self.cli("resume", self.project)
        self.assertEqual(set(report["existing_handoffs"]), expected | {"HANDOFF.md"})
        self.assertNotIn("private handoff contents", str(report))

    def test_preserves_instructions_bom_and_foreign_checkpoint(self):
        original = b"\xef\xbb\xbf---\r\ntitle: Notes\r\n---\r\nexisting rules\r\n"
        (self.project / "AGENTS.md").write_bytes(original)
        (self.project / "HANDOFF.md").write_bytes(b"Existing project notes")
        (self.project / "AGENTS.override.md").write_text("custom")
        result = self.enable()
        self.assertEqual(result["mapping"]["file"], db.NOTES[1])
        self.assertEqual(self.enable()["updated"], [])
        for filename in ("CLAUDE.md", "AGENTS.md", "AGENTS.override.md"):
            self.assertIn(db.NOTES[1], (self.project / filename).read_text(encoding="utf-8"))
        self.save(result["base"])
        self.cli("disable", self.project, "--confirm")
        self.assertEqual((self.project / "AGENTS.md").read_bytes(), original)
        self.assertEqual((self.project / "HANDOFF.md").read_bytes(), b"Existing project notes")
        self.assertTrue((self.project / db.NOTES[1]).is_file())
        self.assertFalse((self.project / "CLAUDE.md").exists())
        self.assertEqual((self.project / "AGENTS.override.md").read_text(), "custom")

    def test_missing_vault_never_silently_reassigns(self):
        self.enable()
        self.vault.rename(self.sandbox / "moved")
        info = self.cli("resume", self.project)
        self.assertTrue(info["warnings"])
        self.assertNotIn("vault_notes", info)
        self.cli("enable", self.project, "--no-vault", "--confirm", fail=True)
        result = self.cli("enable", self.project, "--no-vault", "--confirm", "--relink")
        self.assertIsNone(result["mapping"]["vault"])

    def test_secret_or_replaced_note_is_rejected(self):
        result = self.enable()
        message = self.save(result["base"], goal="password=too-private", fail=True)
        self.assertIn("credential", message)
        path = self.project / db.NOTES[0]
        path.write_text("Owner replaced this")
        self.save(result["base"], fail=True)
        self.assertEqual(path.read_text(), "Owner replaced this")

    def test_hook_injection_and_quota_failure_without_extra_turn(self):
        ctx = {"cwd": str(self.project), "hook_event_name": "SessionStart"}
        for agent in ("codex", "claude"):
            self.assertFalse(self.cli("hook", "--agent", agent, event=ctx))
        result = self.enable("--hooks")
        self.assertTrue(result["mapping"]["hooks"])
        self.assertFalse(self.enable("--hooks")["updated"])
        self.assertFalse(self.cli("hook", "--agent", "claude", event={
            **ctx, "hook_event_name": "StopFailure", "error": "rate_limit",
            "last_assistant_message": "Do not retain this"}))
        info = self.cli("resume", self.project)
        self.assertEqual(info["last_event"]["event"], "StopFailure")
        self.assertNotIn("Do not retain this", str(info))
        for agent in ("codex", "claude"):
            value = self.cli("hook", "--agent", agent, event=ctx)
            self.assertIn("HANDOFF.md", value["hookSpecificOutput"]["additionalContext"])
            self.assertNotIn("decision", value)
        nested = self.project / "other"
        nested.mkdir()
        (nested / ".git").mkdir()
        self.assertFalse(self.cli("hook", "--agent", "codex", event={**ctx, "cwd": str(nested)}))
        self.cli("disable", self.project, "--confirm")
        self.assertFalse((self.project / ".codex/hooks.json").exists())
        self.assertFalse((self.project / ".claude/settings.local.json").exists())

    @unittest.skipUnless(shutil.which("git"), "Git not installed")
    def test_git_changes_after_abrupt_stop(self):
        subprocess.run(["git", "init", "-q", "-b", "dev", str(self.project)], check=True, env=self.env)
        info = self.enable()
        self.save(info["base"])
        (self.project / "uncommitted change.txt").write_text("new work")
        resume = self.cli("resume", self.project)
        self.assertEqual(resume["worktree"]["branch"], "dev")
        self.assertIn("? uncommitted change.txt", resume["worktree"]["changes"])
        self.assertTrue(resume["warnings"])

    def test_conflicting_files_and_broken_hooks_preflight(self):
        for name in db.NOTES:
            (self.project / name).write_text("foreign")
        self.cli("enable", self.project, "--confirm", "--no-vault", fail=True)
        self.assertFalse((self.project / "CLAUDE.md").exists())
        (self.project / db.NOTES[1]).unlink()
        (self.project / ".codex").mkdir()
        (self.project / ".codex/hooks.json").write_text("[broken")
        self.cli("enable", self.project, "--confirm", "--no-vault", "--hooks", fail=True)
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_io_rollback(self):
        original = db.atomic
        a, b = self.project / "a", self.project / "b"
        a.write_bytes(b"before")
        def attempt(path, data):
            if path == b:
                raise PermissionError("denied")
            original(path, data)
        with patch.object(db, "atomic", side_effect=attempt):
            with self.assertRaises(PermissionError):
                db.apply({a: b"after", b: b"test"})
        self.assertEqual(a.read_bytes(), b"before")
        self.assertFalse(b.exists())


if __name__ == "__main__":
    unittest.main()
