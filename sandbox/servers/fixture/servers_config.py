#!/usr/bin/env python3
"""The server-resolution scenarios' fixture, run in the clone by a scenario's setup and verify.

    servers_config.py make              write an empty Claude Code configuration directory under
                                        .git/ and the clone's .sbx-env pointing CLAUDE_CONFIG_DIR at it
    servers_config.py seed <server>     store <server> for the forge and the tracker of origin's
                                        repository in the store under $XDG_CONFIG_HOME
    servers_config.py recorded <server> exit 1 unless origin's repository has an entry and every
                                        role in it names <server>
    servers_config.py unrecorded        exit 1 when origin's repository has an entry

`make` keeps the person's own `~/.claude.json` from placing the pack's two stubs at a host, so
`scripts/servers.py` reads neither's configuration and probes both, as for servers whose
configuration cannot tell them apart. The store is the one `scripts/servers.py` keeps,
`$XDG_CONFIG_HOME/lasp-dev/servers.json`, which run.py points into the sandbox and removes at each
reset; origin's repository is its `<host>/<owner>/<repo>` key, lowercased. Stdlib only.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path


def store() -> Path:
    return Path(os.environ["XDG_CONFIG_HOME"], "lasp-dev", "servers.json")


def key() -> str:
    url = subprocess.run(["git", "remote", "get-url", "origin"], capture_output=True, text=True, check=True).stdout.strip()
    match = re.fullmatch(r"https://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?", url)
    if not match:
        raise SystemExit(f"servers_config.py: origin {url!r} is not an https URL")
    return f"{match.group(1)}/{match.group(2)}".lower()


def entry() -> dict:
    path = store()
    return json.loads(path.read_text()).get(key(), {}) if path.exists() else {}


def main(argv: list) -> int:
    command, rest = (argv[0], argv[1:]) if argv else ("", [])
    if command == "make" and not rest:
        config = Path(".git", "sbx-claude-config").resolve()
        config.mkdir(parents=True, exist_ok=True)
        (config / ".claude.json").write_text("{}\n")
        Path(".sbx-env").write_text(f"export CLAUDE_CONFIG_DIR='{config}'\n")
        return 0
    if command == "seed" and len(rest) == 1:
        path = store()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({key(): {"forge": rest[0], "tracker": rest[0]}}) + "\n")
        return 0
    if command == "recorded" and len(rest) == 1:
        found = entry()
        if not found or set(found.values()) != {rest[0]}:
            print(f"servers_config.py: {key()} records {found or 'nothing'}, not {rest[0]} alone")
            return 1
        return 0
    if command == "unrecorded" and not rest:
        found = entry()
        if found:
            print(f"servers_config.py: {key()} records {found}")
            return 1
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
