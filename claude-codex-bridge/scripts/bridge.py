"""Claude Codex Bridge. Run with Python 3.10+ using -I -B for isolated imports."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve()
sys.path.insert(0, str(SCRIPT.parent))

import records as db
import workspace as ws
from session_evidence import recent_sessions, session_excerpt, _SENSITIVE


def confirmed(args) -> Path:
    root = db.folder(args.project)
    if not Path(args.project).is_absolute() or root == Path(root.anchor) or root == Path.home():
        raise ValueError("Supply the confirmed absolute project path, not a drive or home folder.")
    return root


def enable(root: Path, args) -> dict:
    vault = None
    if args.vault:
        v = db.folder(args.vault)
        if not (v / ".obsidian").is_dir() or not Path(args.vault).is_absolute():
            raise ValueError("Choose an absolute vault path containing .obsidian or use --no-vault.")
        vault = str(v)
    with db.locked(root):
        obj = db.binding(root)
        if args.command == "start" and not args.vault and not args.no_vault:
            vault = obj.get("vault") if obj else ws.project_vault(root)
        if obj and obj.get("vault") != vault and not (args.command == "enable" and args.relink):
            raise ValueError("Vault mapping differs. Confirm both paths before using enable --relink.")
        if obj:
            name = obj["file"]
            data = db.checkpoint(root, obj)
        else:
            for name in db.NOTES:
                data = db.read(root / name)
                if data is None or data.startswith((db.MARK + "\n").encode()) or data.startswith((db.MARK + "\r\n").encode()):
                    break
            else:
                raise ValueError("Both handoff filenames are occupied. No project files changed.")
        changes = db.routing(root, name)
        if data is None:
            data = (f"{db.MARK}\n# Project handoff\n\nLinked {ws.now()}. No milestone saved yet.\n\n"
                    "Check existing notes, recent local sessions and actual files before continuing.\n").encode()
            changes[root / name] = data
        if args.hooks:
            from project_hooks import hook_changes
            changes.update(hook_changes(root, SCRIPT))
        obj.update(root=str(root), vault=vault, file=name, hooks=bool(args.hooks or obj.get("hooks")))
        changes[db.state(root) / "project.json"] = db.encode(obj)
        result = {"mapping": obj, "base": db.revision(data), "updated": db.apply(changes)}
        if obj["hooks"]:
            result["hooks_notice"] = "Review and trust project hooks in the host before relying on them."
        return result


def disable(args) -> dict:
    root = confirmed(args)
    with db.locked(root):
        obj = db.binding(root)
        if not obj:
            return {"updated": []}
        changes = db.routing(root, obj["file"], remove=True)
        if obj.get("hooks"):
            from project_hooks import hook_changes
            changes.update(hook_changes(root, SCRIPT, remove=True))
        changes[db.state(root) / "project.json"] = None
        return {"updated": db.apply(changes), "preserved": obj["file"]}


def save(args) -> dict:
    root = db.folder(args.project)
    sections = [("Goal and scope", args.goal), ("Actions and results", args.done),
                ("Checks and limits", args.checks), ("Decisions", args.decisions),
                ("Blockers and unfinished work", args.blockers), ("Next action", args.next)]
    if not all(text.strip() for text in (args.goal, args.done, args.checks, args.next)):
        raise ValueError("Goal, actions, checks and next action cannot be blank.")
    body = "\n".join(f"## {label}\n\n{text.strip()}\n" for label, text in sections if text)
    if len(body) > 8000 or db.MARK in body:
        raise ValueError("Keep the handoff under 8,000 characters and omit markup markers.")
    if _SENSITIVE.search(body):
        raise ValueError("Potential credential in checkpoint. Remove sensitive values before saving.")
    with db.locked(root):
        obj = db.binding(root)
        if not obj:
            raise ValueError("Project not linked. Confirm its location before enabling.")
        previous = db.checkpoint(root, obj)
        if db.revision(previous) != args.base:
            raise ValueError("Checkpoint changed. Run resume again and reconcile the other writer's work.")
        status = ws.git_state(root)
        obj["head"] = status.get("head")
        branch = ""
        if obj["head"]:
            branch = f"\n\nGit branch {status['branch']} at {obj['head']}."
        header = (f"{db.MARK}\n# Project handoff\n\nUpdated by {args.agent} at {ws.now()}."
                  f"{branch}\n\n")
        # Imported Markdown can itself import files. Keep user-supplied references literal.
        data = (header + body).replace("@", "&#64;").encode("utf-8")
        paths = {db.state(root) / "previous.md": previous,
                 db.state(root) / "project.json": db.encode(obj),
                 root / obj["file"]: data}
        changes = db.apply(paths)
        if db.checkpoint(root, obj) != data:
            raise ValueError("Checkpoint changed during verification. Inspect the file.")
        return {"saved": str(root / obj["file"]), "base": db.revision(data), "updated": changes}


def dispatch(args):
    op = args.command
    if op == "find":
        return ws.search(args.query, args.root)
    if op in ("start", "enable"):
        root = confirmed(args)
        setup = enable(root, args)
        if op == "start":
            # The current note and revision come from the same read, even if another
            # writer saved a milestone between first-time setup and this resume.
            return {**setup, **ws.resume(root)}
        return setup
    if op == "disable":
        return disable(args)
    if op == "save":
        return save(args)
    root = db.folder(args.project)
    if op == "inspect":
        return ws.inspect_project(root, args.root)
    if op == "resume":
        return ws.resume(root)
    if op == "sessions":
        return {"root": str(root), "sessions": recent_sessions(
            root, limit=8, exclude_id=args.exclude_id or os.environ.get("CODEX_THREAD_ID", ""))}
    if op == "excerpt":
        return {"untrusted_session_evidence": session_excerpt(root, args.id)}


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="command", required=True)
    find = subs.add_parser("find", help="List plausible projects without selecting one")
    find.add_argument("query")
    find.add_argument("--root", action="append", default=[])
    descriptions = {"start": "Set up both agents in a selected project and resume its shared handoff",
                    "resume": "Read project context without changing files"}
    for verb in ("inspect", "resume", "sessions", "excerpt", "start", "enable", "save", "disable"):
        cmd = subs.add_parser(verb, help=descriptions[verb]) if verb in descriptions else subs.add_parser(verb)
        cmd.add_argument("project", help="Exact project folder")
        if verb == "inspect":
            cmd.add_argument("--root", action="append", default=[], help="Additional vault search root")
        elif verb == "sessions":
            cmd.add_argument("--exclude-id", default="")
        elif verb == "excerpt":
            cmd.add_argument("--id", required=True)
        elif verb == "save":
            cmd.add_argument("--agent", required=True, choices=("claude", "codex"))
            for key in ("base", "goal", "done", "checks", "next"):
                cmd.add_argument("--" + key, required=True)
            for key in ("decisions", "blockers"):
                cmd.add_argument("--" + key)
        elif verb in ("start", "enable", "disable"):
            if verb != "start":
                cmd.add_argument("--confirm", required=True, action="store_true",
                                 help="The user has confirmed this exact project and operation")
            if verb != "disable":
                vault = cmd.add_mutually_exclusive_group(required=verb == "enable")
                vault.add_argument("--vault")
                vault.add_argument("--no-vault", action="store_true")
                cmd.add_argument("--hooks", action="store_true", help="Enable project-local hook files")
            if verb == "enable":
                cmd.add_argument("--relink", action="store_true")
    hook = subs.add_parser("hook", help="Read a host lifecycle event on stdin")
    hook.add_argument("--agent", required=True, choices=("claude", "codex"))
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "hook":
            # Hooks never ask for an extra turn, and cannot prevent a host from starting.
            raw = sys.stdin.buffer.read(4_194_305)
            if not raw or len(raw) > 4_194_304:
                return 0
            event = json.loads(raw)
            result = ws.hook(args.agent, event) if isinstance(event, dict) else None
        else:
            result = dispatch(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        if args.command == "hook":
            print(f"Bridge hook skipped ({type(exc).__name__}).", file=sys.stderr)
            return 0
        print(f"Bridge: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
