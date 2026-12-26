"""Read-only candidate discovery. No note content, Git commands or automatic selection."""
from collections import deque
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import re
import stat
import sys


_SKIP = {
    "node_modules", "vendor", "__pycache__", "venv", "env", "dist", "build",
    "target", "bin", "obj", "out", "cache", "temp", "logs", "coverage",
    "library", "packages-cache", "intermediate", "system volume information", "$recycle.bin",
}
_MARKERS = {
    ".git", "agents.md", "claude.md", "handoff.md", "readme.md", "package.json",
    "pyproject.toml", "cargo.toml", "go.mod", "project.godot", "projectsettings", "pom.xml",
}
# Extra paths are only eligible during a note scan of a chosen project.
# Project and vault discovery must not descend into agent or metadata folders.
_HANDOFF_DIRS = {".handoff", ".handoffs", ".handover", "handoff", "handoffs", "handover"}
_AGENT_DIRS = {".agent", ".agents", ".claude", ".codex", ".github", ".cursor", ".windsurf"}
_HIDDEN_NOTES = _AGENT_DIRS | _HANDOFF_DIRS | {
    ".planning", ".plans", ".context", ".memory", ".memory-bank", ".notes", ".checkpoints",
}
_AGENT_SUBDIRS = _HIDDEN_NOTES | {
    "rules", "instructions", "memory", "plans", "notes", "tasks", "checkpoints", "context",
}
_SKIP_NOTES = {
    "fixtures", "__fixtures__", "__snapshots__", "test-results", "playwright-report",
    "pr-bodies", "credentials", "secrets", "generated",
}
_NOTE_TYPES = (".md", ".markdown", ".mdx", ".txt", ".rst", ".mdc", ".adoc")
_HIDDEN_FILES = {".handoff.md", ".handoff.txt", ".claude.md", ".agents.md", ".cursorrules"}
_STRUCTURED = {"handoff.json", "checkpoint.json", "state.json", "latest.json", "handoff.yaml", "handoff.yml"}
_PRIVATE = re.compile(r"\b(?:credentials?|passwords?|secrets?|api keys?|tokens?|auth|settings)\b")
_PRIORITY = {
    "handoff": 0, "agents": 1, "agents override": 1, "claude": 1, "welcome": 2,
    "development log": 3, "build queue": 3, "readme": 4, "start here": 4, "home": 4,
    "index": 4, "status": 5, "progress": 5, "next steps": 5, "roadmap": 5, "backlog": 5,
    "claude local": 1, "copilot instructions": 1, "codex": 1, "instructions": 1,
    "plan": 5, "state": 5, "memory": 5, "tasks": 5, "todo": 5, "next": 5,
    "design": 5, "learning": 5, "next ideas": 5, "open questions": 5, "decisions": 5,
    "unfinished work": 5, "original idea": 5, "resume": 5, "checkpoint": 5,
}
_TOPICS = re.compile(
    r"\b(?:handoffs?|checkpoints?|sessions?|status|log|queue|tasks?|todo|plans?|notes?|"
    r"specs?|requirements|decisions?|architecture|roadmap|backlog|changelog|resume|context|"
    r"progress|memory|next steps|questions|instructions|priorities|blockers)\b"
)
_HANDOFF_NAME = re.compile(r"\b(?:hand ?offs?|handover|paste into (?:codex|claude)|session summary)\b")
_PRIMARY_HANDOFF = {
    "handoff", "hand off", "handover", "codex handoff", "claude handoff", "claude codex handoff",
    "handoff to codex", "handoff to claude", "paste into codex", "paste into claude",
    "log", "latest", "state", "next", "checkpoint", "current", "summary", "resume",
}


def _words(value: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


def _directory(value) -> Path | None:
    try:
        path = Path(value).expanduser()
        if os.name == "nt" and path.drive.startswith("\\\\") and not re.fullmatch(
                r"\\\\\?\\[a-zA-Z]:", path.drive):
            return None  # Do not probe network shares from old registry entries.
        mode = path.lstat()
        if stat.S_ISDIR(mode.st_mode) and not _link(mode):
            return path.resolve(strict=True)
    except (OSError, RuntimeError, TypeError, ValueError):
        pass
    return None


def _link(mode: os.stat_result) -> bool:
    return stat.S_ISLNK(mode.st_mode) or bool(
        getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _walk(roots, depth: int, *, max_dirs=1600, max_entries=32000, notes=False):
    """Breadth first, with shared budgets across roots and no followed links."""
    pending = deque((path, 0) for value in roots if (path := _directory(value)))
    seen = set()
    while pending and len(seen) < max_dirs and max_entries:
        folder, level = pending.popleft()
        if folder in seen:
            continue
        seen.add(folder)
        children, files, markers = [], [], set()
        parent = folder.name.casefold()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if max_entries == 0:
                        break
                    max_entries -= 1
                    name = entry.name.casefold()
                    dot = name.startswith(".")
                    if name in _SKIP or (notes and name in _SKIP_NOTES):
                        continue
                    if dot and name not in {".git", ".obsidian"} and not (
                            notes and (name in _HIDDEN_NOTES or name in _HIDDEN_FILES)):
                        continue
                    try:
                        if entry.is_symlink() or (os.name == "nt" and _link(entry.stat(follow_symlinks=False))):
                            continue
                        directory = entry.is_dir(follow_symlinks=False)
                        if name in _MARKERS or (name == ".obsidian" and directory):
                            markers.add(name)
                        if directory and level < depth and (not dot or name in _HIDDEN_NOTES):
                            if notes and parent in _AGENT_DIRS and name not in _AGENT_SUBDIRS:
                                continue
                            if notes and parent in _HANDOFF_DIRS and name in {"evidence", "scripts"}:
                                continue
                            children.append(entry.name)
                        elif notes and entry.is_file(follow_symlinks=False) and (
                                name.endswith(_NOTE_TYPES) or name in _HIDDEN_FILES or name in _STRUCTURED):
                            files.append(entry.name)
                    except OSError:
                        continue
        except OSError:
            continue
        yield folder, level, files, markers
        for child in sorted(children, key=str.casefold):
            if len(pending) + len(seen) >= max_dirs:
                break
            pending.append((folder / child, level + 1))


def _match(query: str, name: str) -> tuple[int, str]:
    if not query:
        return 0, ""
    label = _words(name)
    if query == label:
        return 100, "exact name"
    if query in label:
        return 82, "partial name"
    if set(query.split()).issubset(label.split()):
        return 78, "matching words"
    if len(query) >= 4 and SequenceMatcher(None, query, label).ratio() >= 0.76:
        return 60, "similar name"
    return 0, ""


def _item(path: Path, *reasons: str) -> dict:
    return {"path": str(path), "name": path.name or str(path),
            "reasons": [reason for reason in reasons if reason]}


def find_projects(query: str, roots: list[Path], *, limit: int = 12) -> list[dict]:
    """Look up an explicit path, or rank named projects across configured roots."""
    raw = query.strip().strip('"')
    if limit <= 0 or not raw:
        return []
    if raw in (".", "..", "~") or "/" in raw or "\\" in raw or Path(raw).is_absolute():
        folder = _directory(raw)
        return [_item(folder, "explicit path")] if folder else []
    query = _words(raw)[:200]
    hits = []
    for folder, level, _, markers in _walk(roots, depth=5):
        score, reason = _match(query, folder.name)
        evidence = sorted(markers & _MARKERS)
        if score and (evidence or level <= 1 or score == 100):
            marker = evidence[0] if evidence else "folder only"
            hits.append((-(score + bool(evidence) * 5), level, str(folder).casefold(),
                         _item(folder, reason, marker)))
    return [item[-1] for item in sorted(hits, key=lambda hit: hit[:3])[:limit]]


def _registry_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "obsidian/obsidian.json"


def _registered(registry: Path):
    try:
        with registry.open("rb") as file:
            data = file.read(524289)
        if len(data) > 524288:
            return
        config = json.loads(data)
    except (OSError, ValueError, RecursionError):
        return
    if not isinstance(config, dict) or not isinstance(config.get("vaults"), dict):
        return
    for record in list(config["vaults"].values())[:128]:
        raw = record.get("path") if isinstance(record, dict) else None
        if not isinstance(raw, str) or not Path(raw).is_absolute():
            continue
        folder = _directory(raw)
        if folder is not None:
            yield folder


def find_vaults(root: Path, *, registry: Path | None = None,
                roots: list[Path] | None = None, limit: int = 10) -> list[dict]:
    """Suggest marked vaults by location and name. Even exact matches require confirmation."""
    project = _directory(root)
    if not project or limit <= 0:
        return []
    candidates = {}

    def add(folder, rank, reason):
        score, reasons = candidates.setdefault(folder, (0, []))
        if reason not in reasons:
            reasons.append(reason)
        candidates[folder] = (max(score, rank), reasons)

    for folder in [project, *project.parents]:
        if _directory(folder / ".obsidian"):
            if folder == project:
                add(folder, 400, "project is vault")
            else:
                add(folder, 250, "contains project")
    for folder, _, _, markers in _walk([project], 4, max_dirs=500, max_entries=12000):
        if folder != project and ".obsidian" in markers:
            add(folder, 230, "inside project")
    if project.parent != project.parent.parent:
        for folder, level, _, markers in _walk([project.parent], 1, max_dirs=250, max_entries=8000):
            if level and folder != project and ".obsidian" in markers:
                add(folder, 100, "near project")
    for folder, _, _, markers in _walk(roots or [], 4):
        if ".obsidian" in markers:
            add(folder, 50, "search root")
    for folder in _registered(registry or _registry_path()):
        if _directory(folder / ".obsidian"):
            add(folder, 25, "Obsidian registry")
    hits = []
    for folder, (rank, reasons) in candidates.items():
        score, reason = _match(_words(project.name), folder.name)
        hits.append((-(rank + score), str(folder).casefold(), _item(folder, *reasons, reason)))
    return [item[-1] for item in sorted(hits, key=lambda hit: hit[:2])[:limit]]


def note_inventory(folder: Path, *, limit: int = 18) -> dict[str, list[str]]:
    """Report handoffs independently of the note shortlist. Only inspect names and metadata."""
    root = _directory(folder)
    result = {"project_notes": [], "existing_handoffs": [], "handoff_folders": []}
    if not root or limit <= 0:
        return result
    notes, handoffs, vaults = [], [], set()
    for parent, level, files, markers in _walk([root], 5, max_dirs=900, max_entries=20000, notes=True):
        if ".obsidian" in markers:
            vaults.add(parent)
        rel = parent.relative_to(root)
        parts = [part.casefold() for part in rel.parts]
        direct = parent.name.casefold() in _HANDOFF_DIRS
        in_handoff = direct or any(part in _HANDOFF_DIRS for part in parts)
        in_vault = parent in vaults or any(p in vaults for p in parent.parents)
        historical = any(part in {"archive", "archives", "history", "old"} or
                         part.startswith("session-notes-") for part in parts)
        if direct and len(result["handoff_folders"]) < 20:
            result["handoff_folders"].append(rel.as_posix())
        for filename in files:
            stem = _words(Path(filename).stem)
            if _PRIVATE.search(stem) or stem in {"pull request template", "issue template"}:
                continue
            named = bool(_HANDOFF_NAME.search(stem))
            if filename.casefold() in _STRUCTURED and not (named or in_handoff):
                continue
            is_handoff = not historical and (in_handoff or named)
            if historical:
                priority = 10
            elif is_handoff:
                priority = 0 if stem in _PRIMARY_HANDOFF else 2
            elif stem in _PRIORITY:
                priority = _PRIORITY[stem]
            elif in_vault:
                priority = 6
            else:
                priority = 7 if _TOPICS.search(stem) else 8
            file = parent / filename
            path = file.relative_to(root).as_posix()
            try:
                stamp = file.stat(follow_symlinks=False).st_mtime
            except OSError:
                continue
            rank = (priority, level if priority < 5 else 0, -stamp, level, path.casefold(), path)
            (handoffs if is_handoff else notes).append(rank)
    # Keep both the current handoff and project context visible in a long session history.
    handoffs.sort()
    notes.sort()
    slots = max(1, limit // 3, limit - len(notes))
    shortlist = sorted(handoffs[:slots] + notes[:limit])[:limit]
    result["project_notes"] = [item[-1] for item in shortlist]
    result["existing_handoffs"] = [item[-1] for item in handoffs[:20]]
    return result


def find_notes(folder: Path, *, limit: int = 18) -> list[str]:
    return note_inventory(folder, limit=limit)["project_notes"]


def codex_projects(query: str) -> list[dict]:
    """Complement the folder search with project table names. Don't parse account settings."""
    try:
        import tomllib
    except ImportError:  # Python 3.10
        return []
    if not query.strip() or "/" in query or "\\" in query:
        return []
    config = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    hits = []
    try:
        with config.open("rb") as file:
            headers = file.read(2_000_000).decode("utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return []
    for header in headers:
        if not header.lstrip().startswith("[projects."):
            continue
        try:
            label = next(iter(tomllib.loads(header)["projects"]))
            path = Path(label)
        except (ValueError, StopIteration, KeyError):
            continue
        score, reason = _match(_words(query)[:200], path.name)
        if not score or not path.is_absolute():
            continue
        actual = _directory(path)
        if actual:
            hits.append((-score, _item(actual, reason, "Codex project")))
    return [item for _, item in sorted(hits, key=lambda pair: pair[0])[:12]]
