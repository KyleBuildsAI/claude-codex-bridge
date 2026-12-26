"""Install or verify this skill for the current user. No package manager or agent calls."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

NAME = "claude-codex-bridge"
SOURCE = Path(__file__).resolve().parent / NAME
sys.dont_write_bytecode = True
sys.path.insert(0, str(SOURCE / "scripts"))
import records as db

FILES = ("SKILL.md", "NOTICES.md", "agents/openai.yaml",
         "scripts/bridge.py", "scripts/records.py", "scripts/workspace.py",
         "scripts/session_evidence.py", "scripts/discovery.py", "scripts/project_hooks.py")
STAMP = ".bridge-install.json"


def dests():
    for agent, var in (("codex", "CODEX_HOME"), ("claude", "CLAUDE_CONFIG_DIR")):
        base = Path(os.environ.get(var) or Path.home() / f".{agent}")
        yield base.expanduser().resolve() / "skills" / NAME


def digest(data):
    return hashlib.sha256(data).hexdigest()


def install(check=False, roots=()):
    source = {rel: (SOURCE / rel).read_bytes() for rel in FILES}
    signatures = {rel: digest(data) for rel, data in source.items()}
    changes = {}
    targets = list(dests())
    for dest in targets:
        if dest == SOURCE or dest.resolve() != dest:
            raise ValueError(f"Unexpected destination: {dest}")
        manifest = db.load(dest / STAMP)
        if dest.exists() and not manifest and any(dest.iterdir()):
            raise ValueError(f"Existing unrecognized skill, left intact: {dest}")
        for rel, data in source.items():
            path = dest / rel
            existing = db.read(path)
            if existing != data:
                if existing is not None and manifest.get(rel) != digest(existing):
                    raise ValueError(f"Locally edited file, refusing to overwrite: {path}")
                changes[path] = data
        if signatures != manifest:
            changes[dest / STAMP] = db.encode(signatures)
    if roots:
        path = db.home() / "config.json"
        config = db.load(path)
        config["roots"] = list(dict.fromkeys([*config.get("roots", []), *(str(db.folder(p)) for p in roots)]))
        if db.read(path) != db.encode(config):
            changes[path] = db.encode(config)
    if check and changes:
        raise ValueError("Missing or outdated files:\n" + "\n".join(map(str, changes)))
    if changes:
        db.apply(changes)
    for dest in targets:
        if any(db.read(dest / rel) != data for rel, data in source.items()):
            raise ValueError(f"Could not verify {dest}")
    return {"verified": [str(path) for path in targets], "updated": len(changes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify both copies without modifying them")
    parser.add_argument("--root", action="append", default=[], help="Add a local project search folder")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.check, args.root), indent=2))
    except (OSError, ValueError, TypeError) as err:
        sys.exit(str(err))
