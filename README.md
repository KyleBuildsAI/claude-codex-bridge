<h1 align="center">Claude Codex Bridge</h1>

<p align="center">Hit a limit in Claude Code or Codex? Pick up where you left off in the other app.</p>

<p align="center">
  <a href="https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip"><strong>Download ZIP</strong></a> &nbsp; &middot; &nbsp;
  <a href="#install-or-update">How to install</a>
</p>

<p align="center">
  <img src="https://github.com/user-attachments/assets/afbf2bc2-8026-4a1c-a6ee-93e6d3627c51" width="100%" alt="Claude Codex Bridge. Switch agents. Keep your place.">
</p>

<a name="demo"></a>

https://github.com/user-attachments/assets/f2d75d24-33f1-4148-9c05-608916dface8

<p align="center">
  <a href="https://github.com/KyleBuildsAI/claude-codex-bridge/releases/latest/download/Claude-Codex-Bridge.zip"><strong>Download ZIP</strong></a> &nbsp; &middot; &nbsp;
  <a href="#install-or-update">How to install</a>
</p>

Both apps read the same short note about your goal, progress and next step. Your files stay in one folder. If you have credits left in the other app, you can keep working without buying more.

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

<a name="use-it"></a>

**Once installed**, open your project folder in either app and paste this into a new chat. Only let one app edit the project at a time.

```text
Use Claude Codex Bridge to continue this project.
```

The same request works in both directions. To update the bridge, repeat the installation steps with the latest ZIP.

<details>
<summary>Prefer to install it yourself? Windows PowerShell instructions</summary>

In File Explorer, open the folder containing `install.py`. Right-click an empty area, choose **Open in Terminal** and run this in PowerShell.

```powershell
python -I -B .\install.py
```

Look for `verified` followed by two folder locations, one for each app. To check both copies again without changing anything, run `python -I -B .\install.py --check`.

</details>

<details>
<summary>Common questions</summary>

**Already out of credits?** Open the project in the other app. The bridge can check your files, notes and recent messages from a matching chat on this computer. It may miss work that was never saved.

**Can't find a project?** Ask for it by name, then confirm the folder. For example, "Use Claude Codex Bridge to find my project called Luna and continue it."

**Do I need Obsidian?** No. If you use it, the bridge can read relevant notes. Tell the app where to find them if they're outside the project folder.

**Just want a progress update?** Paste this into the chat.

```text
Use Claude Codex Bridge to tell me where we left off.
Don't change anything.
```

**Sharing your project?** Check the shared note (`HANDOFF.md`) for private details first. You can also ask the app to skip chat history and use only project files and notes.

**Want to disconnect a project?** Open its folder and paste this into either app.

```text
Disconnect Claude Codex Bridge from this project.
Keep my handoff note.
```

</details>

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
