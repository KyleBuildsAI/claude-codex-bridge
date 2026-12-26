"""Temporary session logs only. The bridge must never alter either agent's history."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'claude-codex-bridge' / 'scripts'))
from session_evidence import recent_sessions, session_excerpt


class SessionEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / 'A Project'
        self.root.mkdir()
        self.claude = self.home / '.claude' / 'projects' / 'encoded-path'
        self.codex = self.home / '.codex' / 'sessions' / '2026' / '12' / '26'
        self.codex.mkdir(parents=True)
        self.claude.mkdir(parents=True)

    def write(self, path, *records, timestamp=100):
        data = ''.join(json.dumps(record) + '\n' for record in records)
        path.write_text(data, encoding='utf-8')
        os.utime(path, (timestamp, timestamp))

    def cc(self, sid, text, role='user', **extra):
        return {'type': role, 'sessionId': sid, 'cwd': str(self.root),
                'message': {'role': role, 'content': text}, **extra}

    def cx(self, sid, cwd=None, **extra):
        return {'type': 'session_meta', 'payload': {
            'id': sid, 'cwd': str(cwd or self.root), **extra}}

    def test_only_exact_worktree_newest_first_exclude_and_limit(self):
        self.write(self.codex / 'rollout-a.jsonl', self.cx('a'), timestamp=2)
        self.write(self.claude / 'b.jsonl', self.cc('b', 'private title'), timestamp=3)
        self.write(self.claude / 'c.jsonl', self.cc('c', 'foreign', cwd=str(self.root.parent)))
        self.write(self.codex / 'rollout-d.jsonl', self.cx('d', self.root / 'subdir'))
        self.write(self.codex / 'rollout-e.jsonl', self.cx('e', str(self.root) + '-other'))
        results = recent_sessions(self.root, home=self.home)
        self.assertEqual([(r['id'], r['agent']) for r in results], [('b', 'claude'), ('a', 'codex')])
        self.assertNotIn('private title', json.dumps(results))
        self.assertEqual(recent_sessions(self.root, home=self.home, limit=1), results[:1])
        self.assertEqual(recent_sessions(self.root, home=self.home, exclude_id='b'), results[1:])
        for sid in ('d', 'c', 'e', '../b', '', 'B'):
            with self.assertRaises(ValueError):
                session_excerpt(self.root, sid, home=self.home)

    def test_copied_transcripts_rank_by_latest_event_then_fallback_to_mtime(self):
        self.write(self.claude / 'copy.jsonl',
                   self.cc('copy', 'stale', timestamp='2026-12-01T15:00:00Z'),
                   self.cc('copy', 'bad stamp', timestamp='not a date'), timestamp=1900000000)
        self.write(self.codex / 'rollout-active.jsonl', self.cx('active'),
                   {'type': 'event_msg', 'timestamp': '2026-12-24T01:00:00+01:00',
                    'payload': {'timestamp': '2030-01-01T01:00:00Z'}},
                   {'type': 'event_msg', 'timestamp': '2026-11-01T11:00:00Z'}, timestamp=1)
        self.write(self.codex / 'rollout-legacy.jsonl',
                   self.cx('legacy', timestamp='2030-01-01T00:00:00Z'), timestamp=2)
        rows = recent_sessions(self.root, home=self.home)
        self.assertEqual([r['id'] for r in rows], ['active', 'copy', 'legacy'])
        self.assertEqual([r['updated_source'] for r in rows], ['event', 'event', 'mtime'])
        self.assertEqual(rows[0]['updated'], '2026-12-24T00:00:00+00:00')
        self.assertEqual(rows[2]['updated'], '1970-01-01T00:00:02+00:00')
        excerpt = session_excerpt(self.root, 'copy', home=self.home)
        self.assertEqual(excerpt['updated'], '2026-12-01T15:00:00+00:00')
        self.assertEqual(excerpt['updated_source'], 'event')

    def test_codex_duplicate_events_tool_output_and_truncated_end(self):
        path = self.codex / 'rollout-xyz.jsonl'
        self.write(path, self.cx('xyz', base_instructions='system instructions' * 8000),
                   {'type': 'response_item', 'payload': {'type': 'message', 'role': 'developer',
                    'content': [{'type': 'input_text', 'text': 'internal'}]}},
                   {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'fix this'}},
                   {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                    'content': [{'type': 'input_text', 'text': 'fix this'}]}},
                   {'type': 'event_msg', 'payload': {'type': 'agent_message', 'message': 'on it'}},
                   {'type': 'response_item', 'payload': {'type': 'function_call_output', 'output': 'bad'}},
                   {'type': 'event_msg', 'payload': {'type': 'user_message',
                    'message': '# AGENTS.md instructions\n<INSTRUCTIONS>hidden</INSTRUCTIONS>'}})
        with path.open('ab') as f:
            f.write(b'{"type":"response_item","payload":')
        before = path.read_bytes()
        self.assertEqual(session_excerpt(self.root, 'xyz', home=self.home)['messages'], [
            {'role': 'user', 'text': 'fix this'}, {'role': 'assistant', 'text': 'on it'}])
        self.assertEqual(path.read_bytes(), before)

    def test_claude_mixed_content_and_redaction(self):
        self.write(self.claude / 'ab.jsonl', {'type': 'file-history-snapshot'},
                   self.cc('ab', 'metadata', isMeta=True), self.cc('ab', 'start'),
                   self.cc('ab', [{'type': 'tool_result', 'content': 'bad'}]),
                   self.cc('ab', '<system-reminder>skip</system-reminder>'),
                   self.cc('ab', 'foreign project', cwd=str(self.root.parent)),
                   self.cc('ab', [{'type': 'text', 'text': 'check failed'},
                                  {'type': 'thinking', 'thinking': 'private'},
                                  {'type': 'tool_use', 'input': {'text': 'bad'}}], 'assistant'),
                   self.cc('ab', 'token=secret123\nAuthorization: Bearer ABCDEFGH\n'
                           'see sk-ant-api03-0123456789012345 or ghp_12345678901234567890'))
        msgs = session_excerpt(self.root, 'ab', home=self.home)['messages']
        self.assertEqual([m['text'] for m in msgs[:2]], ['start', 'check failed'])
        self.assertEqual(len(msgs), 3)
        for secret in ('secret123', 'ABCDEFGH', '0123456789012345', 'ghp_'):
            self.assertNotIn(secret, str(msgs))

    def test_ambiguous_id_rejected(self):
        self.write(self.claude / 'same.jsonl', self.cc('same', 'hi'))
        self.write(self.codex / 'rollout-same.jsonl', self.cx('same'))
        with self.assertRaises(ValueError):
            session_excerpt(self.root, 'same', home=self.home)

    def test_malformed_events_and_nested_sessions_are_ignored(self):
        self.write(self.claude / 'child.jsonl', self.cc('child', 'private', isSidechain=True))
        self.write(self.codex / 'rollout-child.jsonl', self.cx('child', source={'subagent': {}}))
        self.write(self.codex / 'rollout-valid.jsonl', self.cx('valid'),
                   {'type': 'event_msg', 'payload': {'type': [], 'message': 'skip'}},
                   {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                    'content': [{'type': 'input_text', 'text': 'actual request'}]}},
                   {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                    'content': [{'type': 'output_text', 'text': 'actual answer'}]}})
        self.assertEqual([m['id'] for m in recent_sessions(self.root, home=self.home)], ['valid'])
        self.assertEqual(session_excerpt(self.root, 'valid', home=self.home)['messages'], [
            {'role': 'user', 'text': 'actual request'}, {'role': 'assistant', 'text': 'actual answer'}])

    def test_recent_claude_index_prioritizes_this_project(self):
        project = self.claude.parent / re.sub('[^a-zA-Z0-9]', '-', str(self.root))
        project.mkdir()
        self.write(project / 'my-session.jsonl', self.cc('my-session', 'resume me'), timestamp=1)
        for i in range(130):
            self.write(self.claude / f'{i}.jsonl', self.cc(str(i), 'other', cwd=str(self.home)))
        self.assertEqual([m['id'] for m in recent_sessions(self.root, home=self.home)], ['my-session'])

    def test_tail_is_bounded(self):
        self.write(self.claude / 'long.jsonl', self.cc('long', 'first'),
                   *(self.cc('long', str(i) + 'x' * 4000) for i in range(250)),
                   self.cc('long', 'final question'))
        msgs = session_excerpt(self.root, 'long', home=self.home)['messages']
        self.assertEqual(msgs[-1]['text'], 'final question')
        self.assertLess(len(json.dumps(msgs)), 10000)

    def test_config_overrides_ignored_by_explicit_home(self):
        self.write(self.codex / 'rollout-abc.jsonl', self.cx('abc'))
        with patch.dict(os.environ, {'CODEX_HOME': str(self.home / 'other')}):
            self.assertEqual(recent_sessions(self.root, home=self.home)[0]['id'], 'abc')
        with patch.dict(os.environ, {'CODEX_HOME': str(self.home / '.codex'),
                                     'CLAUDE_CONFIG_DIR': str(self.home / '.claude')}):
            self.assertEqual(recent_sessions(self.root)[0]['id'], 'abc')

    @unittest.skipUnless(os.name == 'nt', 'Windows extended path prefix')
    def test_extended_windows_path(self):
        self.write(self.codex / 'rollout-abc.jsonl', self.cx('abc', '\\\\?\\' + str(self.root).upper()))
        self.assertEqual(recent_sessions(self.root, home=self.home)[0]['id'], 'abc')


if __name__ == '__main__':
    unittest.main()
