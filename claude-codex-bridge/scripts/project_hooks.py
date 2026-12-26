"""Plan local hooks for explicitly enabled projects. This module never writes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import stat
import sys

from records import encode, read

_EVENTS = ("SessionStart", "Stop", "PreCompact")
_HOSTS = {
    "claude": (".claude/settings.local.json", _EVENTS + ("StopFailure",)),
    "codex": (".codex/hooks.json", _EVENTS),
}
_LABEL = "Claude Codex Bridge"


def _windows(python: Path, script: Path) -> str:
    """Use a command accepted by cmd /C and PowerShell -Command."""
    exe, target = str(python), str(script)
    tail = " hook --agent codex"
    plain_exe = r"[A-Za-z]:[\\/A-Za-z0-9_.-]+"
    if re.fullmatch(plain_exe, exe) and not re.search(r'[$`%!"\r\n“”„‟]', target):
        return f'{exe} -I -B "{target}"{tail}'

    # A quoted executable needs & in PowerShell, which cmd interprets differently.
    # Call a fixed PowerShell program with one double-quoted, literal command.
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if not re.fullmatch(plain_exe, str(shell)):
        raise ValueError("Unexpected Windows system folder for hook command.")

    def literal(path):
        # Keep both the outer shell and the inner PowerShell from expanding paths.
        chunks = re.split(r'([\x00-\x1f$`%!"\'‘’‚‛“”„‟])', path)
        parts = [f"[char]{ord(t)}" if i % 2 else f"'{t}'" for i, t in enumerate(chunks)]
        return "(" + " + ".join(parts) + ")"

    return (f'{shell} -NoProfile -NonInteractive -Command '
            f'"& {literal(exe)} -I -B {literal(target)}{tail}"')


def _handler(agent, script):
    python = Path(sys.executable).absolute()
    args = ["-I", "-B", str(script), "hook", "--agent", agent]
    entry = {"type": "command", "statusMessage": _LABEL, "timeout": 15}
    if agent == "claude":
        # Claude Code supports exec form, so no shell quoting is needed.
        entry.update(command=str(python), args=args)
    else:
        entry["command"] = shlex.join([python.as_posix(), *args])
        if os.name == "nt":
            entry["commandWindows"] = _windows(python, script)
    return entry


def _owned(handler, agent):
    if handler.get("statusMessage") != _LABEL or handler.get("type") != "command":
        return False
    if agent == "claude":
        args = handler.get("args")
        return (isinstance(args, list) and len(args) == 6 and args[:2] == ["-I", "-B"]
                and args[3:] == ["hook", "--agent", "claude"])
    cmd = handler.get("command")
    return isinstance(cmd, str) and " -I -B " in cmd and cmd.endswith(" hook --agent codex")


def _unique(pairs):
    data = dict(pairs)
    if len(pairs) != len(data):
        raise ValueError("Duplicate JSON keys in hook configuration.")
    return data


def _invalid_number(value):
    raise ValueError(f"Invalid JSON number in hook configuration: {value}")


def _configuration(path: Path):
    for component in (path.parent, path):
        try:
            meta = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(meta.st_mode) or (
            getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError(f"Refusing redirected hook path: {component}")
    raw = read(path)
    if raw is None:
        return {}
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique,
                      parse_constant=_invalid_number)
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        raise ValueError(f"Expected a hook configuration object in {path}")
    return data


def hook_changes(root: Path, script: Path, *, remove: bool = False) -> dict[Path, bytes | None]:
    """Return planned replacements. None removes a now-empty, bridge-only file."""
    changes = {}
    root = root.resolve(strict=True)
    script = script.resolve(strict=not remove)
    if not remove and not script.is_file():
        raise ValueError(f"Expected the installed bridge script at {script}")
    for agent, (relative, events) in _HOSTS.items():
        path = root / relative
        data = _configuration(path)
        hooks = data.setdefault("hooks", {})
        changed = False
        for event in events:
            groups = hooks.get(event, [])
            if not isinstance(groups, list):
                raise ValueError(f"Invalid {event} list in {path}")
            result = []
            for group in groups:
                if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                    raise ValueError(f"Invalid {event} group in {path}")
                handlers = group["hooks"]
                if any(not isinstance(item, dict) for item in handlers):
                    raise ValueError(f"Invalid {event} hook in {path}")
                kept = [item for item in handlers if not _owned(item, agent)]
                if kept == handlers:
                    result.append(group)
                elif kept:
                    result.append({**group, "hooks": kept})
            if not remove:
                result.append({"hooks": [_handler(agent, script)]})
            if result != groups:
                changed = True
                if result:
                    hooks[event] = result
                else:
                    del hooks[event]
        if changed:
            if not hooks:
                del data["hooks"]
            changes[path] = encode(data) if data else None
    return changes
