<p align="center">
  <a href="https://github.com/user-attachments/assets/f2d75d24-33f1-4148-9c05-608916dface8">
    <img src="https://github.com/user-attachments/assets/afbf2bc2-8026-4a1c-a6ee-93e6d3627c51" width="100%" alt="Claude Codex Bridge. Switch agents. Keep your place. Watch the 24-second demo.">
  </a>
</p>

<p align="center">
  <a href="https://github.com/user-attachments/assets/f2d75d24-33f1-4148-9c05-608916dface8"><strong>&#9654; Watch the 24-second demo</strong></a> &nbsp; &middot; &nbsp;
  <a href="https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip"><strong>Download the portable ZIP</strong></a> &nbsp; &middot; &nbsp;
  <a href="#install-or-update">Install or update</a> &nbsp; &middot; &nbsp;
  <a href="#what-changes">What changes</a>
</p>

https://github.com/user-attachments/assets/f2d75d24-33f1-4148-9c05-608916dface8

# Claude Codex Bridge

Switch between Claude Code and Codex on the same computer, even if one runs out of quota mid-task. Both agents share a short Markdown handoff with the goal, what changed, what was tested and what to do next. If the last session ended abruptly, the receiving agent can check Git, Obsidian notes and a short excerpt from local session history.

The bridge runs locally using the Python standard library. It never launches the other agent, calls a model API, edits session databases or requests an extra model turn. The active agent uses its usual quota to read notes, work and write the checkpoint.

## Use it

Open a fresh session after installation. In Codex use `$claude-codex-bridge`. In Claude Code use `/claude-codex-bridge`. The same plain-English request works in either client.

> Use Claude Codex Bridge to continue this project where the previous agent stopped.

You can also give an exact path. For a read-only catch-up, ask "Where did we leave off on Luna?" and name the skill. To switch, stop the previous writer, open the same checkout and ask the new agent to continue. Never let two agents write the same files at once.

1. **Identify the checkout.** The skill checks matching folders, worktrees, Obsidian vaults and project notes. If it finds a new project by name, confirm the location once. In a specified current folder or at an explicit path, setup runs automatically in both directions. No separate request is needed when switching agents.
2. **Recover work.** The active agent checks instructions, changes, recent logs and the next task. After a cutoff it can read a small excerpt from a matching local conversation. No outgoing summary is required.
3. **Hand off.** The active agent writes an initial checkpoint, then updates it at milestones and before stopping. It records actions, checks, blockers and the next step. A revision check catches competing saves. Actual files and evidence take priority over stale notes.

The skill runs `bridge.py start "absolute project path"` for setup and subsequent switches. It reuses the same note and saved vault. On first use it links the only vault in the checkout, proceeds without one if absent, or asks for a choice if there are several. An external or specific vault can be selected with `--vault "absolute path"`. Use `--no-vault` to opt out. The command prepares the note and returns the project context, then the active agent supplies the written summary. For read-only catch-up, `resume` does not create or modify anything.

## What changes

| Location | Effect |
| --- | --- |
| Confirmed folder | Creates `HANDOFF.md`. If an unrelated file owns that name, uses `CLAUDE-CODEX-HANDOFF.md`. If both are occupied, setup stops. |
| Startup instructions | Adds a [Claude import](https://code.claude.com/docs/en/memory#imports) in `CLAUDE.md` and a read-first instruction in [Codex project rules](https://learn.chatgpt.com/docs/agent-configuration/agents-md) in `AGENTS.md`. Also covers existing `AGENTS.override.md` or `.claude/CLAUDE.md`. Existing rules stay in place. |
| Optional project hooks | With explicit consent, merges into `.codex/hooks.json` and `.claude/settings.local.json`. No global hook or trust changes. |
| User profile | `~/.claude-codex-bridge/` keeps local search roots, per-worktree mappings, the previous note and the latest optional snapshot. Absolute vault paths stay here. |
| Obsidian vault | The bridge reads relevant notes. It does not edit the vault or require the Obsidian app to be running. If the project itself is a vault, setup files are created in that project. |

Review project files before sharing them. The checkpoint and startup rules can appear in Git changes. Hook files can contain absolute executable paths. The bridge never stages, commits, pushes, or publishes anything.

### How startup works

The project instructions tell both agents to read the handoff before working. Optional [Codex hooks](https://learn.chatgpt.com/docs/hooks) and [Claude Code hooks](https://code.claude.com/docs/en/hooks) provide a startup reminder and capture local Git state on stop or before compaction. Claude's `StopFailure` can also capture a quota failure. Codex requires reviewing new hooks in `/hooks` and trusting the project. The reminders work alongside the project rules. Hooks cannot recover an unfinished thought or force an agent to obey a note.

### Recovery limits

- Both `inspect` and `resume` list up to 18 project notes, 20 handoff files and 20 handoff folders. They check hidden handoffs, selected agent instruction folders and planning notes even in unlinked projects. Discovery uses names and file metadata, skips links, Git internals and test fixtures, and stops at five levels, 900 folders or 20,000 entries. Inspect a specific subfolder for older material.
- Folder search is bounded. Use an explicit path or additional search root if a project is missing. On Python 3.11+, matching project names from local Codex settings are also considered.
- Session recovery checks a bounded set of recent local JSONL files for the exact working folder. It reads up to six recent chat messages from a selected session. No tool output or full transcript is copied into the checkpoint. Sensitive-value filtering is best effort. The receiving agent sees the excerpt, so avoid private sessions you do not want it to process.
- A hard crash can leave an old checkpoint. Reconcile actual changes, test results and any still-running jobs before continuing. Without Git or a matching transcript, inspect the working files and notes manually.

## Install or update

Use Python 3.10 or newer on the computer where both agents work. Git is optional for project status. Extract the ZIP, open PowerShell in the folder containing `install.py`, and run

```powershell
python -I -B .\install.py
python -I -B .\install.py --check
```

The installer verifies copies under `~/.codex/skills/claude-codex-bridge` and `~/.claude/skills/claude-codex-bridge`. It respects `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, and `CLAUDE_CODEX_BRIDGE_HOME`. Pass `--root "D:\Projects"` to add a local search root. Repeat it for additional locations. Rerunning preserves unrelated files and refuses to overwrite locally edited skill files.

To unlink a project, ask either agent to disconnect the bridge there. Or run this after confirming the folder

```powershell
$b = "$HOME\.codex\skills\claude-codex-bridge\scripts\bridge.py"
python -I -B $b disable "D:\Projects\Luna" --confirm
```

This removes managed startup instructions, configured bridge hooks and the mapping. It preserves handoff notes. Disconnect linked projects before removing the two skill directories. Private backups and settings remain until you remove them.

## Verify and inspect

Run `python -B -m unittest discover -s tests -v` for isolated tests. They exercise both directions with temporary projects, synthetic conversations and mock hook events. The suite has been run on Windows. It does not launch either client or verify live model behavior.

[Skill instructions](claude-codex-bridge/SKILL.md) | [Upstream revisions and license notices](claude-codex-bridge/NOTICES.md)

The portable package includes the skill, installer, tests and upstream license notices. It excludes local settings, vaults, conversation logs and reference checkouts.
