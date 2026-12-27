# Release checks

Use throwaway projects and fresh sessions. Keep personal projects and credentials out of the tests. Record which checks used live models and which used local test responses.

1. Extract both ZIPs. The skill-only ZIP contains just `SKILL.md`, `NOTICES.md` and `agents/openai.yaml` inside `claude-codex-bridge/`. The Windows ZIP contains the same three files under `skills/claude-codex-bridge/` plus `Install.bat` in the top folder. Compare them with the source.
   - Run the extracted installer twice in an isolated Windows profile. Use spaces and punctuation in both paths. Verify both apps discover one copy each. Check that the second run leaves identical files unchanged.
   - Repeat with an older Codex copy under `.codex/skills/`. Verify backups of changed files and preservation of unrelated files. Check that missing inputs and conflicting Codex copies stop installation before any skill changes.
2. Start a project with only `.handoff/status.md`. Ask where work stopped. Verify the answer reflects the hidden note and no files changed. Then request a handoff. Check for `HANDOFF.md`, `AGENTS.md` and `CLAUDE.md`. Verify the next session can find the pending task.
3. In a second project, put three tasks in an Obsidian vault, a detail needed for the first in `.handoff/`, and unrelated text in `HANDOFF.md`. Include existing instructions in both apps' files, `AGENTS.override.md` and `.claude/CLAUDE.md`.
4. Have Codex complete only task one. Confirm Claude Code loads `CLAUDE-CODEX-HANDOFF.md` at startup with task two next. Complete only task two in the Claude Code role. Confirm a fresh Codex session reads the updated note before completing task three.
5. Verify all three results, the original notes, existing instructions and frontmatter. Check there is one bridge block in each instruction file. Repeat the startup checks with both note names and with and without the override files.
