import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class InstallTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name).resolve()
        self.installer = Path(__file__).resolve().parents[1] / "install.py"
        self.state = self.folder / "state"
        self.env = dict(os.environ, HOME=str(self.folder), USERPROFILE=str(self.folder),
                        APPDATA=str(self.folder), XDG_CONFIG_HOME=str(self.folder),
                        CODEX_HOME=str(self.folder / "codex"), CLAUDE_CONFIG_DIR=str(self.folder / "claude"),
                        CLAUDE_CODEX_BRIDGE_HOME=str(self.state))

    def invoke(self, script, *args, error=False):
        result = subprocess.run([sys.executable, "-I", "-B", script, *args],
                                env=self.env, cwd=self.folder, capture_output=True, timeout=18)
        if error:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def bridge(self, agent, *args):
        script = self.folder / agent / "skills/claude-codex-bridge/scripts/bridge.py"
        return self.invoke(script, *args)

    def test_two_installs_and_protected_edits(self):
        self.invoke(self.installer, "--check", error=True)
        self.assertEqual(list(self.folder.iterdir()), [])
        first = self.invoke(self.installer, "--root", self.folder)
        self.assertEqual(len(first["verified"]), 2)
        self.assertEqual(json.loads((self.state / "config.json").read_bytes())["roots"], [str(self.folder)])
        self.assertEqual(self.invoke(self.installer, "--check")["updated"], 0)
        self.assertEqual(self.invoke(self.installer, "--root", self.folder)["updated"], 0)
        for agent in ("codex", "claude"):
            self.assertEqual(self.bridge(agent, "find", ".")["projects"][0]["path"], str(self.folder))
        custom = self.folder / "codex/skills/claude-codex-bridge/SKILL.md"
        custom.write_text("owner modifications")
        self.assertIn(b"Locally edited", self.invoke(self.installer, error=True))
        self.assertEqual(custom.read_text(), "owner modifications")

    def test_read_only_resume_does_not_create_project_state(self):
        self.invoke(self.installer)
        project = self.folder / "Just looking"
        project.mkdir()
        for agent in ("codex", "claude"):
            self.assertIsNone(self.bridge(agent, "resume", project)["mapping"])
        self.assertEqual(list(project.iterdir()), [])
        self.assertFalse(self.state.exists())

    def test_start_from_either_install_sets_up_one_shared_handoff(self):
        self.invoke(self.installer)
        for first, second in (("codex", "claude"), ("claude", "codex")):
            with self.subTest(first=first):
                project = self.folder / f"Start from {first}"
                project.mkdir()
                for name in ("CLAUDE.md", "AGENTS.md"):
                    (project / name).write_text("Existing project policy\n")
                args, checkpoint, vault = (), "HANDOFF.md", None
                if first == "claude":
                    (project / "HANDOFF.md").write_text("Keep the original")
                    checkpoint = "CLAUDE-CODEX-HANDOFF.md"
                    vault = self.folder / "External notes"
                    (vault / ".obsidian").mkdir(parents=True)
                    args = ("--vault", vault)
                initial = self.bridge(first, "start", project, *args)
                self.assertEqual(initial["mapping"]["file"], checkpoint)
                self.assertEqual(initial["mapping"]["vault"], str(vault) if vault else None)
                note = project / checkpoint
                self.assertEqual(initial["handoff"], note.read_text(encoding="utf-8"))
                claude = (project / "CLAUDE.md").read_text(encoding="utf-8")
                agents = (project / "AGENTS.md").read_text(encoding="utf-8")
                self.assertEqual(claude.splitlines().count("@" + checkpoint), 1)
                self.assertLess(claude.index("@" + checkpoint), claude.index("Existing project policy"))
                self.assertRegex(agents.split("Existing project policy")[0], rf"(?i)\bread\b.*{checkpoint}")
                self.assertIn("Existing project policy", agents)

                base = initial["base"]
                for writer, reader in ((first, second), (second, first)):
                    saved = self.bridge(writer, "save", project, "--agent", writer, "--base", base,
                                        "--goal", "Prepare release", "--done", f"Checked by {writer}",
                                        "--checks", "Passing", "--next", "Review output")
                    before = {p: p.read_bytes() for p in project.iterdir() if p.is_file()}
                    resumed = self.bridge(reader, "start", project)
                    self.assertEqual(resumed["base"], saved["base"])
                    for key in ("root", "file", "vault", "hooks"):
                        self.assertEqual(resumed["mapping"][key], initial["mapping"][key])
                    self.assertEqual(resumed["handoff"], before[note].decode("utf-8"))
                    self.assertIn(f"Checked by {writer}", resumed["handoff"])
                    self.assertEqual({p: p.read_bytes() for p in project.iterdir() if p.is_file()}, before)
                    base = resumed["base"]
                if vault:
                    self.assertEqual((project / "HANDOFF.md").read_text(), "Keep the original")
