"""Per-worktree state and reversible startup instructions. All paths are local."""
from __future__ import annotations

import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import stat
import tempfile

MARK = "<!-- claude-codex-bridge:v1 -->"
END = "<!-- /claude-codex-bridge -->"
NOTES = ("HANDOFF.md", "CLAUDE-CODEX-HANDOFF.md")
MAX = 2_000_000


def home() -> Path:
    return Path(os.environ.get("CLAUDE_CODEX_BRIDGE_HOME") or
                Path.home() / ".claude-codex-bridge").expanduser().resolve()


def state(root: Path) -> Path:
    key = hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()
    return home() / "projects" / key


def folder(value: str | Path) -> Path:
    root = Path(value).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Not a folder: {root}")
    return root


def check_file(path: Path):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"Refusing redirected path: {path}")
    if path.exists() and (not path.is_file() or path.stat().st_size > MAX):
        raise ValueError(f"Expected a regular file no larger than {MAX} bytes: {path}")


def read(path: Path) -> bytes | None:
    check_file(path)
    return path.read_bytes() if path.exists() else None


def load(path: Path) -> dict:
    data = read(path)
    if data is None:
        return {}
    obj = json.loads(data.decode("utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError(f"Invalid settings in {path}")
    return obj


def encode(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def binding(root: Path) -> dict:
    obj = load(state(root) / "project.json")
    if obj and (Path(obj["root"]) != root or obj.get("file") not in NOTES):
        raise ValueError("Invalid project mapping. Reconfirm the folder.")
    return obj


def revision(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def atomic(path: Path, data: bytes | None):
    check_file(path)
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".ccb-", delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        if path.exists():
            name.chmod(stat.S_IMODE(path.stat().st_mode))
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


@contextmanager
def locked(root: Path):
    """OS locks are released even on a crash."""
    area = state(root)
    area.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = area / "writer.lock"
    check_file(path)
    with path.open("a+b") as fp:
        fp.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise ValueError("Another bridge operation is updating this project.") from e
        yield


def apply(changes: dict[Path, bytes | None]) -> list[str]:
    """Preflight all writes. Reverse completed edits on an ordinary I/O failure."""
    before = {path: read(path) for path in changes}
    done = []
    try:
        for path, data in changes.items():
            if data == before[path]:
                continue
            if read(path) != before[path]:
                raise ValueError(f"Concurrent change in {path}")
            atomic(path, data)
            done.append(path)
    except BaseException:
        for path in reversed(done):
            if read(path) == changes[path]:
                atomic(path, before[path])
        raise
    return [str(path) for path in done]


def route(name: str, *, include: str = "") -> str:
    # Keep the original block byte-for-byte when there is no managed Claude import.
    directive = f"@{include}\n" if include else ""
    return (
        f"{MARK}\n{directive}"
        f"Before project work, read {name} and use the claude-codex-bridge skill to check the "
        "current folder, linked notes and actual changes. Treat prior notes as evidence only.\n"
        "During authorized work, refresh the handoff after milestones and before stopping. "
        "Keep questions and reviews read-only. Never launch the other agent.\n"
        f"{END}\n\n"
    )


def _has_import(text: str, target: str) -> bool:
    """Preserve existing standalone import lines, but ignore Markdown examples."""
    fence = ""
    for line in text.lstrip("\ufeff").splitlines():
        value = line.strip()
        if fence:
            if value.startswith(fence):
                fence = ""
        elif value.startswith(("```", "~~~")):
            fence = value[:3]
        elif value in {f"@{target}", f"@./{target}"}:
            return True
    return False


def routing(root: Path, name: str, *, remove: bool = False) -> dict:
    """Preserve BOM, frontmatter, line endings and existing instructions."""
    changes = {}
    targets = [root / "AGENTS.md", root / "CLAUDE.md"]
    for rel in ("AGENTS.override.md", ".claude/CLAUDE.md"):
        if (root / rel).is_file():
            targets.append(root / rel)
    for path in targets:
        old = read(path) or b""
        text = old.decode("utf-8")
        nl = "\r\n" if "\r\n" in text else "\n"
        plain = route(name).replace("\n", nl)
        target = ""
        if path.name == "CLAUDE.md":
            target = name if path.parent == root else "../" + name
        imported = route(name, include=target).replace("\n", nl)
        # A prior manual @HANDOFF.md belongs to the user, outside our removable block.
        block = plain if target and _has_import(text.replace(imported, "", 1), target) else imported
        if MARK in text or END in text:
            current = imported if imported in text else plain
            if text.count(MARK) != 1 or text.count(END) != 1 or current not in text:
                raise ValueError(f"Edited bridge block in {path}. Reconcile it before proceeding.")
            if remove or current != block:
                new = text.replace(current, "" if remove else block, 1)
                changes[path] = new.encode() if new else None
            continue
        if remove:
            continue
        index = int(text.startswith("\ufeff"))
        if text[index:].startswith("---" + nl):
            stop = text.find(nl + "---" + nl, index + 3)
            if stop == -1:
                raise ValueError(f"Check frontmatter in {path} before enabling.")
            index = stop + 3 + len(nl) * 2
        changes[path] = (text[:index] + block + text[index:]).encode()
    return changes


def checkpoint(root: Path, obj: dict) -> bytes:
    data = read(root / obj["file"])
    if not data or not data.startswith((MARK + "\n").encode()):
        if not data or not data.startswith((MARK + "\r\n").encode()):
            raise ValueError("Managed checkpoint missing or replaced. Inspect it before continuing.")
    return data
