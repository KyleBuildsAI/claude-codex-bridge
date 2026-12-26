import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "claude-codex-bridge" / "scripts"))
import discovery


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.folder("Projects")
        self.registry = self.base / "obsidian.json"

    def folder(self, name):
        path = self.base / name
        path.mkdir(parents=True, exist_ok=True)
        return path

    def vault(self, name):
        return self.folder(name + "/.obsidian").parent

    def test_search_does_not_pick_a_duplicate_name_or_merge_worktrees(self):
        first = self.folder("Projects/Studio/.git").parent
        second = self.folder("Projects/Other/Studio")
        (second / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
        self.folder("Projects/Studio Plus/.git")
        self.folder("Projects/other-repo/node_modules/Studio/.git")
        self.folder("Projects/.hidden/Studio/.git")
        matches = discovery.find_projects("studio", [self.root, first])
        self.assertEqual({m["path"] for m in matches[:2]}, {str(first), str(second)})
        self.assertEqual(len(matches), 3)
        self.assertEqual(matches[0]["name"], "Studio")
        self.assertTrue(all(m["reasons"] for m in matches))
        json.dumps(matches)

    def test_explicit_path_spaces_missing_and_non_git(self):
        bare = self.folder("Audio + films")
        self.assertEqual(discovery.find_projects(str(bare), [self.root])[0]["path"], str(bare))
        self.assertEqual(discovery.find_projects(str(self.root / "Absent"), [self.root]), [])
        self.assertEqual(discovery.find_projects(str(bare), [], limit=0), [])
        self.assertEqual(discovery.find_projects("Audio", [bare], limit=-1), [])

    def test_name_ranking_limit_typo_and_nested_repo(self):
        match = self.folder("Projects/Nested/Depth-Video")
        (match / "pyproject.toml").touch()
        self.folder("Projects/Depth Video Tools/.git")
        self.folder("Projects/Novels/.git")
        self.assertEqual(discovery.find_projects("depth video", [self.root], limit=1)[0]["path"], str(match))
        self.assertEqual(discovery.find_projects("Dept Video", [self.root])[0]["path"], str(match))
        self.assertEqual(discovery.find_projects("zzzzzzz", [self.root]), [])

    def test_marker_locations_and_registry_with_stale_entries(self):
        parent = self.vault("Projects")
        project = self.vault("Projects/Blue")
        nested = self.vault("Projects/Blue/docs/Design")
        adjacent = self.vault("Projects/Blue Notes")
        outside = self.vault("Other/Blue")
        library = self.vault("Library/Blue")
        self.folder("Other/Stale")
        self.registry.write_text(json.dumps({"vaults": {
            "1": {"path": str(outside)},
            "2": {"path": str(adjacent)},
            "3": {"path": str(self.base / "Other/Stale")},
            "4": {"path": ["no"]},
            "5": None,
        }}), encoding="utf-8")
        found = discovery.find_vaults(project, registry=self.registry, roots=[library.parent])
        self.assertEqual(found[0]["path"], str(project))
        self.assertEqual({m["path"] for m in found},
                         {str(p) for p in [parent, project, nested, adjacent, outside, library]})
        self.assertEqual(len(found), 6)
        self.assertTrue(all(m["reasons"] for m in found))
        json.dumps(found)

    def test_registry_error_and_hidden_folders(self):
        project = self.folder("Projects/Blue")
        self.vault("Projects/Blue/node_modules/Blue")
        for invalid in ["{", "null", '{"vaults": null}', '{"vaults": [3]}']:
            self.registry.write_text(invalid, encoding="utf-8")
            self.assertEqual(discovery.find_vaults(project, registry=self.registry), [])

    @unittest.skipUnless(os.name == "nt", "Windows registry convention")
    def test_appdata_default_location_and_long_project_path(self):
        project = self.folder("Projects/Blue")
        vault = self.vault("Private/Blue Notes")
        appdata = self.folder("AppData")
        registry = self.folder("AppData/obsidian") / "obsidian.json"
        registry.write_text(json.dumps({"vaults": {"abc": {"path": str(vault)}}}), encoding="utf-8")
        with patch.dict(os.environ, APPDATA=str(appdata)):
            hits = discovery.find_vaults(Path("\\\\?\\" + str(project)))
            self.assertEqual([m["path"] for m in hits], [str(vault)])

    def test_depth_bound_and_explicit_override(self):
        deep = self.folder("Projects/A/B/C/D/E/F/Deep")
        (deep / "AGENTS.md").touch()
        self.assertEqual(discovery.find_projects("Deep", [self.root]), [])
        self.assertEqual(discovery.find_notes(self.root), [])
        self.assertEqual(discovery.find_projects(str(deep), [self.root])[0]["path"], str(deep))
        self.assertEqual(discovery.find_notes(deep), ["AGENTS.md"])

    def test_ranked_relative_notes_without_content_reads(self):
        nested = self.folder("Projects/04 Delivery")
        for note in ["Welcome.md", "CLAUDE.md", "AGENTS.md", "HANDOFF.md", "readme.MD"]:
            (self.root / note).touch()
        for note in ["Build queue.md", "Development log.md", "Plan.md", "Topic.md", "launch.py"]:
            (nested / note).touch()
        (self.folder("Projects/.obsidian") / "CLAUDE.md").touch()
        (self.folder("Projects/build") / "Welcome.md").touch()
        with patch.object(Path, "read_text", side_effect=AssertionError("no note reads")):
            notes = discovery.find_notes(self.root, limit=7)
        self.assertEqual(set(notes), {"Welcome.md", "CLAUDE.md", "AGENTS.md", "HANDOFF.md",
                                      "readme.MD", "04 Delivery/Build queue.md",
                                      "04 Delivery/Development log.md"})
        self.assertEqual(discovery.find_notes(self.root, limit=0), [])
        self.assertEqual(discovery.find_notes(self.base / "Missing"), [])

    def test_symlink_escape_and_loop(self):
        target = self.vault("External/Someproject")
        (target / "HANDOFF.md").touch()
        try:
            (self.root / "Someproject").symlink_to(target, target_is_directory=True)
            (self.root / "loop").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        self.assertFalse(discovery.find_notes(self.root))
        self.assertFalse(discovery.find_projects("Someproject", [self.root]))
        self.assertFalse(discovery.find_vaults(self.root, registry=self.registry))

    def test_new_logs_win_a_crowded_shortlist(self):
        for index in range(40):
            log = self.root / f"Session {index:02d}.md"
            log.touch()
            os.utime(log, (1000 + index, 1000 + index))
        self.assertEqual(discovery.find_notes(self.root, limit=2), ["Session 39.md", "Session 38.md"])

    def test_ship_it_shortlist_includes_hidden_handoff_and_vault(self):
        vault = self.vault("Projects/Game Vault")
        (vault / "Decisions").mkdir()
        handoff = self.folder("Projects/.handoff")
        expected = set()
        for folder, names in (
            (self.root, ("CLAUDE.md", "DESIGN.md", "LEARNING.md", "NEXT_IDEAS.md", "README.md")),
            (handoff, ("CODEX_HANDOFF.md", "LOG.md", "PASTE_INTO_CODEX.txt")),
            (vault, ("Home.md", "PLAN.md", "Open Questions.md", "Original Idea.md",
                     "The Game Today.md", "Unfinished Work.md", "What ChatGPT Did.md",
                     "Decisions/One Folder.md", "Decisions/No Copying, No Code.md")),
        ):
            for name in names:
                path = folder / name
                path.touch()
                expected.add(path.relative_to(self.root).as_posix())
        for noise in ("src/engine/verify/fixtures", ".handoff/evidence", ".handoff/pr-bodies",
                      ".handoff/session-notes-2026-11", "test-results"):
            folder = self.folder("Projects/" + noise)
            for i in range(24):
                (folder / f"status-{i}.txt").touch()
        with patch.object(Path, "read_bytes", side_effect=AssertionError("no note reads")):
            notes = discovery.find_notes(self.root)
        self.assertEqual(expected - set(notes), set())
        self.assertFalse(any("fixtures" in n or "test-results" in n for n in notes))

    def test_selective_hidden_paths_do_not_broaden_project_search(self):
        files = [".claude/CLAUDE.md", ".codex/AGENTS.md", ".agents/handoff.md",
                 ".github/copilot-instructions.md", "sub/.HANDOFF/NEXT.md",
                 ".planning/STATE.md", ".handoff.md", ".cursor/rules/project.mdc",
                 "docs/handoffs/Session-2026-01-01.md", "AGENTS.override.md"]
        for relative in files + [".git/PLAN.md", ".obsidian/HANDOFF.md", ".private/README.md",
                                 ".claude/settings.json", ".codex/auth.json", ".env.local.md",
                                 ".handoff/credentials.txt", ".github/pull_request_template.md",
                                 ".claude/projects/private/LOG.md", ".agents/skills/secret/SKILL.md"]:
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.assertEqual(set(discovery.find_notes(self.root, limit=100)), set(files))
        self.assertFalse(discovery.find_projects("handoff", [self.root]))
        self.vault("Projects/.handoff/archive")
        self.assertEqual([v["path"] for v in discovery.find_vaults(self.root, registry=self.registry)],
                         [str(self.root)])

    def test_redirected_handoff_folder_is_not_followed(self):
        elsewhere = self.folder("Other")
        (elsewhere / "CODEX_HANDOFF.md").touch()
        redirected = self.root / ".handoff"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(elsewhere), str(redirected))
        else:
            redirected.symlink_to(elsewhere, target_is_directory=True)
        self.assertFalse(discovery.find_notes(self.root))

    def test_handoff_history_cannot_crowd_out_live_project_notes(self):
        handoff = self.folder("Projects/.handoff")
        for i in range(40):
            file = handoff / f"handoff-{i:02d}.md"
            file.touch()
            os.utime(file, (1000 + i, 1000 + i))
        for name in ("CODEX_HANDOFF.md", "LOG.md", "PASTE_INTO_CODEX.txt"):
            (handoff / name).touch()
            os.utime(handoff / name, (10, 10))
        (self.root / "AGENTS.md").touch()
        (self.vault("Projects/Vault") / "PLAN.md").touch()
        info = discovery.note_inventory(self.root)
        self.assertEqual(len(info["project_notes"]), 18)
        for name in [".handoff/CODEX_HANDOFF.md", ".handoff/LOG.md", ".handoff/PASTE_INTO_CODEX.txt",
                     ".handoff/handoff-39.md", "AGENTS.md", "Vault/PLAN.md"]:
            self.assertIn(name, info["project_notes"])
        self.assertNotIn(".handoff/handoff-00.md", info["project_notes"])
        self.assertIn(".handoff/LOG.md", info["existing_handoffs"])

    def test_index_search_respects_missing_folders_and_names(self):
        import sys
        if sys.version_info < (3, 11):
            self.skipTest("Additional Codex index requires tomllib")
        path = self.folder("Separate/Extra project")
        config = self.folder("User/Codex")
        (config / "config.toml").write_text(
            f"[projects.{json.dumps(str(path))}]\n[projects.{json.dumps(str(self.base / 'Missing'))}]\n"
            "secret = 'unrelated'\n", encoding="utf-8")
        with patch.dict(os.environ, CODEX_HOME=str(config)):
            hits = discovery.codex_projects("Extra project")
            self.assertEqual([m['path'] for m in hits], [str(path)])
            self.assertNotIn("unrelated", str(hits))
            self.assertFalse(discovery.codex_projects("Missing"))


if __name__ == "__main__":
    unittest.main()
