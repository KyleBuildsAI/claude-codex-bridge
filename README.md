<p align="center">
  <a href="https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip"><strong>Download ZIP</strong></a> &nbsp; &middot; &nbsp;
  <a href="#install-or-update">How to install</a> &nbsp; &middot; &nbsp;
  <a href="#demo"><strong>&#9654; Watch the 24-second demo</strong></a> &nbsp; &middot; &nbsp;
  <a href="#how-to-switch">How to switch</a> &nbsp; &middot; &nbsp;
  <a href="#what-changes">What changes</a>
</p>

<p align="center">
  <a href="#demo">
    <img src="https://github.com/user-attachments/assets/afbf2bc2-8026-4a1c-a6ee-93e6d3627c51" width="100%" alt="Claude Codex Bridge. Switch agents. Keep your place. Watch the 24-second demo.">
  </a>
</p>

<a name="demo"></a>

https://github.com/user-attachments/assets/f2d75d24-33f1-4148-9c05-608916dface8

<p align="center">
  <a href="https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip"><strong>Download ZIP</strong></a> &nbsp; &middot; &nbsp;
  <a href="#install-or-update">How to install</a> &nbsp; &middot; &nbsp;
  <a href="#demo"><strong>&#9654; Watch the 24-second demo</strong></a> &nbsp; &middot; &nbsp;
  <a href="#how-to-switch">How to switch</a> &nbsp; &middot; &nbsp;
  <a href="#what-changes">What changes</a>
</p>

# Claude Codex Bridge

**Hit your limit in Claude Code? Pick up the same project in Codex.** When you want to go back, use the same steps in reverse.

A shared note tells both apps what you're trying to do, what's finished and what to do next. Your files stay in the same folder on your computer.

You use the plan for the app you're working in. If you have credits left in the other app, you can switch without buying more. The bridge never asks the app you left to write a summary.

## Install or update

You need **Claude Code** and **Codex** on the same computer, plus [Python 3.10 or newer](https://www.python.org/downloads/) to run the installer. You can ask either app to check your Python version. Git and Obsidian are optional.

1. **[Download the ZIP](https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip).** On Windows, right-click the downloaded file and choose **Extract All**.
2. **Open the `Claude-Codex-Bridge` folder in Codex or Claude Code.** You'll know it's the right folder if you see `install.py` inside.
3. **Copy this request into the chat** and let the app run the installer.

```text
Use install.py in this folder to install Claude Codex Bridge
for both Codex and Claude Code. Verify both copies and
tell me if anything is missing.
```

Once both copies are verified, open **your project folder** and start a new chat. To update later, repeat these steps with the latest ZIP.

<details>
<summary>Prefer to install it yourself? Windows PowerShell instructions</summary>

In File Explorer, open the folder containing `install.py`. Right-click an empty area, choose **Open in Terminal** and run this in PowerShell.

```powershell
python -I -B .\install.py
```

Look for `verified` followed by two folder locations, one for each app. To check both copies again without changing anything, run `python -I -B .\install.py --check`.

</details>

<a name="use-it"></a>

## How to switch

1. **Let the first app finish or stop it.** If it already hit a limit, go straight to step 2. Let only one app edit the project at a time.
2. **Open the same project folder in the other app.** For example, if Claude Code stopped, open that folder in Codex.
3. **Paste this into a new chat.** Use the same request in either direction.

```text
Use Claude Codex Bridge to continue this project.
```

The first time you use the bridge in a project, it sets up both directions. The app checks the files, tells you where work stopped and picks up the next task. You can switch back whenever you're ready.

**Just want an update?** Use this request to check progress without changing files or setting up the bridge in that project.

```text
Use Claude Codex Bridge to tell me where we left off.
Don't change anything.
```

## Common questions

### What if I already ran out of credits?

You can [switch right away](#how-to-switch). Even if the first app didn't leave a note, the other app can check project files, notes and a few recent messages saved on this computer. It may miss work that was never saved.

### What if I can't find the folder?

Ask by name. For example, "Use Claude Codex Bridge to find my project called Luna and continue it." Confirm the folder before work starts. If the search misses it, give the app the full folder location.

### Do I need Obsidian?

No. If you keep notes in Obsidian, the bridge can find a folder of notes (a vault) inside your project. If your notes live elsewhere, tell the app where to look. If it finds several vaults, it will ask which one to use.

## What changes

- **In your project**, the bridge creates a shared note called `HANDOFF.md` and adds instructions for both apps to read it first. The app you're using updates the note as it finishes tasks and before it stops.
- **On your computer**, the bridge remembers which folders and notes go together. It reads relevant Obsidian notes without editing them.
- **In your chats**, each app keeps its own history. To recover interrupted work, the app you switch to can read a short excerpt from a previous chat for that project. It doesn't copy the whole conversation into the note.

**Before sharing your project**, read the handoff for anything private. If you want to keep an earlier chat private, ask the app to skip chat history and use only project files and notes.

**To disconnect a project**, open its folder and paste this request into either app.

```text
Disconnect Claude Codex Bridge from this project.
Keep my handoff note.
```

## Technical details

<details>
<summary>Installation folders, settings and shortcuts</summary>

The installer verifies copies in `~/.codex/skills/claude-codex-bridge` and `~/.claude/skills/claude-codex-bridge`. It respects `CODEX_HOME`, `CLAUDE_CONFIG_DIR` and `CLAUDE_CODEX_BRIDGE_HOME`. Use `--root "D:\Projects"` to add a search folder. Repeat the flag for additional locations. Updates preserve unrelated files and stop if you've edited an installed skill file.

You can invoke the skill with `$claude-codex-bridge` in Codex or `/claude-codex-bridge` in Claude Code. The bridge uses the Python standard library. It never launches the other app, calls a model API or edits session databases.

The active app runs `bridge.py start "absolute project path"` to set up or resume a project. An explicit folder is enough to start. When finding a new project by name, confirm the folder, branch and vault. The bridge reuses the same note and vault on later switches. Use `--vault "absolute path"` to select a vault or `--no-vault` to skip it during setup. The `resume` command is read-only.

The app writes the initial handoff after checking the project. A revision check catches competing saves. If the note is out of date, check the files and test results before continuing.

</details>

<details>
<summary><a name="how-startup-works"></a>Files, startup instructions and optional hooks</summary>

| Location | Effect |
| --- | --- |
| Confirmed folder | Creates `HANDOFF.md`. If an unrelated file owns that name, uses `CLAUDE-CODEX-HANDOFF.md`. If both are occupied, setup stops. |
| Startup instructions | Adds a [Claude import](https://code.claude.com/docs/en/memory#imports) in `CLAUDE.md` and a read-first instruction in [Codex project rules](https://learn.chatgpt.com/docs/agent-configuration/agents-md) in `AGENTS.md`. Also covers existing `AGENTS.override.md` or `.claude/CLAUDE.md`. Existing rules stay in place. |
| Optional project hooks | With explicit consent, merges into `.codex/hooks.json` and `.claude/settings.local.json`. No global hook or trust changes. |
| User profile | `~/.claude-codex-bridge/` keeps local search roots, per-worktree mappings, the previous note and the latest optional snapshot. Absolute vault paths stay here. |
| Obsidian vault | The bridge reads relevant notes. It does not edit the vault or require the Obsidian app to be running. If the project itself is a vault, setup files are created in that project. |

Review project files before sharing them. The checkpoint and startup rules can appear in Git changes. Hook files can contain absolute executable paths. The bridge never stages, commits, pushes, or publishes anything.

The project instructions tell both agents to read the handoff before working. Optional [Codex hooks](https://learn.chatgpt.com/docs/hooks) and [Claude Code hooks](https://code.claude.com/docs/en/hooks) provide a startup reminder and capture local Git state on stop or before compaction. Claude's `StopFailure` can also capture a quota failure. Codex requires reviewing new hooks in `/hooks` and trusting the project. The reminders work alongside the project rules. Hooks cannot recover an unfinished thought or force an agent to obey a note.

</details>

<details>
<summary><a name="recovery-limits"></a>Search and recovery limits</summary>

- Both `inspect` and `resume` list up to 18 project notes, 20 handoff files and 20 handoff folders. They check hidden handoffs, selected agent instruction folders and planning notes even in unlinked projects. Discovery uses names and file metadata, skips links, Git internals and test fixtures, and stops at five levels, 900 folders or 20,000 entries. Inspect a specific subfolder for older material.
- Folder search is bounded. Use an explicit path or additional search root if a project is missing. On Python 3.11+, matching project names from local Codex settings are also considered.
- Session recovery checks a bounded set of recent local JSONL files for the exact working folder. It reads up to six recent chat messages from a selected session. No tool output or full transcript is copied into the checkpoint. Sensitive-value filtering is best effort. The receiving agent sees the excerpt, so avoid private sessions you do not want it to process.
- A hard crash can leave an old checkpoint. Reconcile actual changes, test results and any still-running jobs before continuing. Without Git or a matching transcript, inspect the working files and notes manually.

</details>

<details>
<summary>Disconnect a project manually or uninstall the bridge</summary>

In PowerShell, replace `D:\Projects\Luna` with the full path to the project you want to disconnect.

```powershell
$b = "$HOME\.codex\skills\claude-codex-bridge\scripts\bridge.py"
python -I -B $b disable "D:\Projects\Luna" --confirm
```

This removes managed startup instructions, configured bridge hooks and the mapping. It preserves handoff notes. Disconnect linked projects before removing the two skill directories. Private backups and settings remain until you remove them.

</details>

<details>
<summary><a name="verify-and-inspect"></a>Verify and inspect</summary>

Run `python -B -m unittest discover -s tests -v` for isolated tests. They exercise both directions with temporary projects, synthetic conversations and mock hook events. The suite has been run on Windows. It does not launch either client or verify live model behavior.

The portable package includes the skill, installer, tests and upstream license notices. It excludes local settings, vaults, conversation logs and reference checkouts.

</details>

[Skill instructions](claude-codex-bridge/SKILL.md) | [Upstream revisions and license notices](claude-codex-bridge/NOTICES.md)
