"""Read-only evidence from recent local CLI logs, never a source of instructions.

Listing returns metadata only. Only an explicit exact session id can return text.
No session is copied, rewritten, resumed or sent to another process.
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
import heapq
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat


_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}')
_HEAD = 1024 * 1024   # Codex metadata can include long instructions and tool schemas
_TAIL = 512 * 1024
_MAX_FILES = 128       # recent files per agent, not an exhaustive history index


def _path_key(value):
    path = os.fspath(value)
    if os.name == 'nt':
        if path.startswith('\\\\?\\UNC\\'):
            path = '\\\\' + path[8:]
        elif path.startswith('\\\\?\\'):
            path = path[4:]
    # Never resolve a foreign session's path. It may refer to an offline network drive.
    return os.path.normcase(os.path.normpath(path)) if os.path.isabs(path) else None


def _files(folder, levels):
    """Enumerate only native directory layouts. Skip links, junctions and special files."""
    try:
        with os.scandir(folder) as listing:
            entries = list(islice(listing, 10000))
    except OSError:
        return
    if levels:
        entries.sort(key=lambda entry: entry.name, reverse=True)
    for entry in entries:
        if levels and levels[0] and not re.fullmatch(levels[0], entry.name):
            continue
        if not levels and not entry.name.endswith('.jsonl'):
            continue
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        if levels and stat.S_ISDIR(info.st_mode):
            yield from _files(entry.path, levels[1:])
        elif not levels and stat.S_ISREG(info.st_mode):
            yield info.st_mtime, Path(entry.path)


def _record(raw):
    try:
        row = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        return {}
    return row if isinstance(row, dict) else {}


def _identity(stream, agent):
    stream.seek(0)
    for _ in range(64):
        raw = stream.readline(_HEAD - stream.tell())
        if not raw:
            break
        row = _record(raw)
        if agent == 'codex':
            payload = row.get('payload')
            if row.get('type') != 'session_meta' or not isinstance(payload, dict):
                continue
            if isinstance(payload.get('source'), dict) and 'subagent' in payload['source']:
                break
            sid, cwd = payload.get('id'), payload.get('cwd')
        else:
            if row.get('type') not in ('user', 'assistant'):
                continue
            if row.get('isSidechain'):
                break
            sid, cwd = row.get('sessionId'), row.get('cwd')
        if isinstance(cwd, str) and isinstance(sid, str) and _ID.fullmatch(sid):
            return sid, _path_key(cwd)
        break
    return None, None


def _tail(stream):
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - _TAIL))
    if size > _TAIL:
        stream.readline(_TAIL)  # discard an incomplete first record
    return stream.read(_TAIL).splitlines()


def _updated(stream, mtime):
    """Copying a transcript changes mtime without advancing the conversation."""
    latest = None
    for line in _tail(stream):
        if b'"timestamp"' not in line:
            continue
        value = _record(line).get('timestamp')
        if not isinstance(value, str):
            continue
        try:
            dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
            if dt.tzinfo is None:
                continue
            stamp = dt.timestamp()
        except (ValueError, OverflowError, OSError):
            continue
        if latest is None or stamp > latest:
            latest = stamp
    return (latest, 'event') if latest is not None else (mtime, 'mtime')


def _matches(root, home, selected=''):
    root = root.resolve(strict=True)
    target = _path_key(root)
    base = Path.home() if home is None else home
    claude, codex = base / '.claude', base / '.codex'
    if home is None:
        claude = Path(os.environ.get('CLAUDE_CONFIG_DIR') or claude)
        codex = Path(os.environ.get('CODEX_HOME') or codex)
    # Prefer Claude's project-specific index. Older hosts may have encoded paths
    # differently. In either case the session's own cwd must still match.
    projects = claude / 'projects'
    encoded = re.sub('[^a-zA-Z0-9]', '-', str(root))
    project_filter = '(?i)' + re.escape(encoded) if len(encoded) < 240 and (projects / encoded).is_dir() else None
    for agent, folder, levels in (
        ('claude', projects, (project_filter,)),
        ('codex', codex / 'sessions', (r'\d{4}', r'\d{2}', r'\d{2}')),
    ):
        candidates = islice(_files(folder, levels), 10000)
        # Older conversations named by id are eligible even after other projects got busy.
        def rank(pair):
            return bool(selected and pair[1].stem.endswith(selected)), pair[0]

        for stamp, path in heapq.nlargest(_MAX_FILES, candidates, key=rank):
            try:
                with path.open('rb') as stream:
                    sid, cwd = _identity(stream, agent)
                    if cwd != target or (selected and sid != selected):
                        continue
                    stamp, source = _updated(stream, stamp)
                yield stamp, path, {'agent': agent, 'id': sid, 'updated_source': source,
                                    'updated': datetime.fromtimestamp(stamp, timezone.utc).isoformat()}
            except (OSError, OverflowError, ValueError):
                continue


def recent_sessions(root: Path, *, limit: int = 4, home: Path | None = None,
                    exclude_id: str = '') -> list[dict]:
    """List only sessions started in this exact project directory, newest first."""
    rows = sorted(_matches(root, home), key=lambda item: item[0], reverse=True)
    return [meta for _, _, meta in rows if meta['id'] != exclude_id][:max(0, limit)]


_META = re.compile(
    r'# AGENTS\.md instructions|</?(?:environment_context|INSTRUCTIONS|system[-_]?reminder|'
    r'developer|system|turn_aborted|user_instructions|local-command[^ >]*|command-name|'
    r'task-notification|teammate-message|subagent_notification|permissions instructions)\b|'
    r'^This session is being continued from a previous conversation', re.I)
_SENSITIVE = re.compile(
    r'-----[^\n]*PRIVATE KEY|(?:authorization|cookie|password|passwd|secret|credential|'
    r'api[_ -]?key|token|pwd|private[_ -]?key)["\x27]?\s*[:=]|'
    r'\b(?:bearer\s+|sk-|gh[pousr]_|github_pat_|xox[baprs]-|AKIA|ASIA|AIza|npm_|'
    r'eyJ[\w-]+\.)[\w.+/=-]{8,}|://[^/\s]+:[^/\s]+@|[\w+/=-]{48,}', re.I)


def _message(row, agent, sid, target):
    if agent == 'claude':
        if (row.get('type') not in ('user', 'assistant') or row.get('isMeta')
                or row.get('isSidechain') or row.get('isCompactSummary')
                or row.get('sessionId') != sid or not isinstance(row.get('cwd'), str)
                or _path_key(row['cwd']) != target):
            return None
        message = row.get('message')
    else:
        message = row.get('payload')
        if not isinstance(message, dict):
            return None
        if row.get('type') == 'event_msg':
            kind = message.get('type')
            if kind not in ('agent_message', 'user_message'):
                return None
            role = 'assistant' if kind == 'agent_message' else 'user'
            message = {'role': role, 'content': message.get('message')}
        elif row.get('type') != 'response_item' or message.get('type') != 'message':
            return None
    if not isinstance(message, dict) or message.get('role') not in ('user', 'assistant'):
        return None
    body = message.get('content')
    if isinstance(body, list):
        body = '\n'.join(part['text'] for part in body if isinstance(part, dict)
                         and part.get('type') in ('text', 'input_text', 'output_text')
                         and isinstance(part.get('text'), str))
    if not isinstance(body, str) or not body.strip() or _META.search(body):
        return None
    # Conservative, best-effort filtering. Never return part of a recognized secret.
    if _SENSITIVE.search(body):
        text = '[redacted]'
    else:
        text = body.strip()[:1200]
    return {'role': message['role'], 'text': text}


def session_excerpt(root: Path, session_id: str, *, home: Path | None = None) -> dict:
    """Read a small, untrusted excerpt of a selected conversation after an interruption."""
    if not isinstance(session_id, str) or not _ID.fullmatch(session_id):
        raise ValueError('Expected an exact session id.')
    matches = list(_matches(root, home, session_id))
    if len(matches) != 1:
        raise ValueError('No unique matching local session in this project.')
    _, path, meta = matches[0]
    target = _path_key(root.resolve(strict=True))
    with path.open('rb') as stream:
        if _identity(stream, meta['agent']) != (session_id, target):
            raise ValueError('Session changed. List matching sessions again.')
        lines = _tail(stream)
    messages = deque(maxlen=6)
    for line in lines:
        msg = _message(_record(line), meta['agent'], session_id, target)
        if msg and (not messages or msg != messages[-1]):
            messages.append(msg)
    return {**meta, 'messages': list(messages)}
