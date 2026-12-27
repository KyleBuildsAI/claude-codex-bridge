# Release checks

Use throwaway projects and fresh sessions. Keep personal projects and credentials out of the tests. Record which checks used live models and which used local test responses.

1. Extract the download. Check that it contains only `SKILL.md`, `NOTICES.md` and `agents/openai.yaml` inside `claude-codex-bridge/`. Compare each with the source. Verify both clients discover the skill from their personal skills folders.
2. Start a project with only `.handoff/status.md`. Ask where work stopped. Verify the answer reflects the hidden note and no files changed. Then request a handoff. Check for `HANDOFF.md`, `AGENTS.md` and `CLAUDE.md`. Verify the next session can find the pending task.
3. In a second project, put three tasks in an Obsidian vault, a detail needed for the first in `.handoff/`, and unrelated text in `HANDOFF.md`. Include existing instructions in both apps' files, `AGENTS.override.md` and `.claude/CLAUDE.md`.
4. Have Codex complete only task one. Confirm Claude Code loads `CLAUDE-CODEX-HANDOFF.md` at startup with task two next. Complete only task two in the Claude Code role. Confirm a fresh Codex session reads the updated note before completing task three.
5. Verify all three results, the original notes, existing instructions and frontmatter. Check there is one bridge block in each instruction file. Repeat the startup checks with both note names and with and without the override files.
