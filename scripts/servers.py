#!/usr/bin/env python3
"""Which MCP server serves a role, the forge, the tracker or the wiki, for a repository.

    servers.py forge --found <name>... [--repo <host>/<owner>/<repo>]
    servers.py <tracker|wiki> --found <name>... [--host <host>]
    servers.py <forge|tracker|wiki> --record <name> [--repo <host>/<owner>/<repo>]

`--found` names the servers whose tools for the role a skill found; `--host` is the tracker's or
wiki's host, from the standard's `tracker.md` or `wiki.md`, or the remote's host for a GitHub
tracker. The repository is the current checkout's `origin` remote, or `--repo` for the forge on a
repository other than the checkout, such as the plugin's or the standard's; the forge's host is the
repository's. Prints one line:

    use <name>              the stored answer, when it is still among the found servers and the
                            configuration does not place it at another host; else the one found
                            server whose configuration serves the host, servers the configuration
                            cannot place then left out; else the one found server
    probe <name> <name>...  several found servers serve the host, or the configuration cannot
                            tell; those it places at another host are left out
    none                    nothing found, or the configuration places every found server at
                            another host

`--record` stores the answer a probe or the person settled for this repository and role. The store
is `${XDG_CONFIG_HOME:-~/.config}/lasp-dev/servers.json`, keyed by the repository, normalized
(`--repo` as `normalize_remote` normalizes a remote, the `origin` remote otherwise);
docs/contracts.md, "The server store", owns its form. An answer the configuration settles is not
stored. With `--repo`, no `origin` remote is read or needed. With no `origin` remote and no
`--repo`, the tracker and wiki resolve without the store and nothing is stored.

Exits 1, naming the cause: an unknown role or argument; `--host` for the forge; `--repo` for the
tracker or the wiki; the forge or `--record` with no `origin` remote and no `--repo`; a remote or a
`--repo` that is not `<host>/<owner>/<repo>`; a store that cannot be read or is not of its form.
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from secret_scan import server_config, url_host  # noqa: E402

ROLES = ("forge", "tracker", "wiki")
# The environment variable each kind of server reads its host from: github-mcp-server's, and
# mcp-atlassian's for Jira and Confluence, which it also takes as `--jira-url` and `--confluence-url`.
VARIABLES = {"github": "GITHUB_HOST", "jira": "JIRA_URL", "confluence": "CONFLUENCE_URL"}
FLAGS = {"jira": "--jira-url", "confluence": "--confluence-url"}
KINDS = {"forge": ("github",), "tracker": ("github", "jira"), "wiki": ("confluence",)}


class Refused(Exception):
    pass


def normalize_remote(url):
    """`<host>/<owner>/<repo>` for a remote URL, lowercased, without scheme, user, port or `.git`:
    `git@github.com:Org/Repo.git`, `ssh://git@github.com:22/org/repo` and
    `https://user@github.com/org/repo/` all give `github.com/org/repo`. An ssh host alias is kept
    as written. Raises Refused for a URL with no host or fewer than two path parts."""
    text = url.strip()
    if "://" in text:
        host, path = url_host(text), urllib.parse.urlparse(text).path
    else:
        match = re.fullmatch(r"(?:[^@/]+@)?([^:/]+):(.*)", text)
        host, path = (match.group(1), match.group(2)) if match else ("", "")
    path = re.sub(r"\.git$", "", path.strip("/")).strip("/")
    if not host or path.count("/") < 1 or "" in path.split("/"):
        raise Refused(f"the remote {url!r} is not <host>/<owner>/<repo>")
    return f"{host}/{path}".lower()


def origin(project):
    """The `origin` remote's URL for the checkout at `project`, or None when it has none."""
    run = subprocess.run(["git", "-C", project, "remote", "get-url", "origin"],
                         capture_output=True, text=True, check=False)
    if run.returncode != 0:
        return None
    return run.stdout.strip() or None


def repository_key(repo, project):
    """The store key: `repo`, a `<host>/<owner>/<repo>`, normalized as `normalize_remote` normalizes a
    remote, when given; else the `origin` remote's at `project`, None when it has none. Raises
    Refused for a `repo` of any other form, a URL included."""
    if repo is not None:
        if not re.fullmatch(r"[^/:@\s]+/[^/\s]+/[^/\s]+", repo):
            raise Refused(f"--repo {repo!r} is not <host>/<owner>/<repo>")
        return normalize_remote("https://" + repo)
    remote = origin(project)
    return normalize_remote(remote) if remote else None


def store_path():
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "lasp-dev", "servers.json")


def read_store():
    """The store, `{}` when the file does not exist. Raises Refused when it cannot be read or is not
    an object of objects mapping a role to a server name."""
    path = store_path()
    if not path.exists():
        return {}
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{path} cannot be read: {e}") from e
    if not (isinstance(store, dict) and all(
            isinstance(roles, dict) and all(r in ROLES and isinstance(s, str) and s for r, s in roles.items())
            for roles in store.values())):
        raise Refused(f"{path} is not of the form docs/contracts.md \"The server store\" sets")
    return store


def write_store(store):
    """Write the store whole, through a temporary file in its directory, so a reader never sees half."""
    path = store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".servers.", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(store, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def host_of(value):
    """The host a URL or bare host names, lowercased; "" for a value holding `${`, which Claude Code
    expands from an environment this script cannot see."""
    if "${" in value or not value.strip():
        return ""
    value = value.strip()
    return (url_host(value) if "://" in value else value.split("/", 1)[0].split(":", 1)[0]).lower()


def server_hosts(server, role):
    """The hosts `server`, a configuration as `server_config` returns it, serves for `role`, read
    from what the configuration says: `api.githubcopilot.com` serves `github.com` and
    `copilot-api.<x>.ghe.com` serves `<x>.ghe.com`; for a local server, `GITHUB_HOST`,
    `JIRA_URL` or `CONFLUENCE_URL` in `env` or as a `-e`/`--env` `NAME=value` argument, and
    `--jira-url` or `--confluence-url` as an argument. Empty when the configuration cannot tell: no
    configuration, as for a claude.ai connector; a host it does not name; a bare `-e NAME`; a value
    holding `${`; Atlassian's hosted `mcp.atlassian.com`."""
    if server is None:
        return set()
    kinds = KINDS[role]
    words = [str(server.get("command") or ""), *server.get("args", [])]
    hosts = set()
    if "github" in kinds:
        for url in [str(server.get("url") or ""), *(w for w in words if re.match(r"https?://", w, re.I))]:
            h = url_host(url).lower()
            if h == "api.githubcopilot.com":
                hosts.add("github.com")
            elif h.startswith("copilot-api.") and h.endswith(".ghe.com"):
                hosts.add(h[len("copilot-api."):])
    env = server.get("env") if isinstance(server.get("env"), dict) else {}
    for kind in kinds:
        variable = VARIABLES[kind]
        values = [env.get(variable)] if isinstance(env.get(variable), str) else []
        for i, w in enumerate(words):
            nxt = words[i + 1] if i + 1 < len(words) else ""
            if w in ("-e", "--env") and nxt.startswith(variable + "="):
                values.append(nxt.split("=", 1)[1])
            elif w.startswith(f"--env={variable}="):
                values.append(w.split("=", 2)[2])
            elif kind in FLAGS and w == FLAGS[kind]:
                values.append(nxt)
            elif kind in FLAGS and w.startswith(FLAGS[kind] + "="):
                values.append(w.split("=", 1)[1])
        hosts.update(h for h in map(host_of, values) if h)
    return hosts


def resolve(role, found, host, project, repo=None):
    """`("use", [name])`, `("probe", names)` or `("none", [])`, as the module's docstring sets out,
    for `repo` or the checkout at `project`, where each server's configuration is looked up."""
    key = repository_key(repo, project)
    if role == "forge":
        if host is not None:
            raise Refused("--host is for the tracker and the wiki; the forge's host is the repository's")
        if key is None:
            raise Refused("the forge has no origin remote and no --repo to resolve against")
        host = key.split("/", 1)[0]
    placed, candidates = [], []
    for name in dict.fromkeys(found):
        hosts = server_hosts(server_config(name, project), role)
        if host is not None and hosts and host.lower() not in hosts:
            continue
        candidates.append(name)
        if host is not None and hosts:
            placed.append(name)
    if not candidates:
        return "none", []
    stored = read_store().get(key, {}).get(role) if key else None
    if stored in candidates:
        return "use", [stored]
    if len(placed) == 1:
        return "use", placed
    if len(placed) > 1:
        return "probe", placed
    return ("use", candidates) if len(candidates) == 1 else ("probe", candidates)


def record(role, name, project, repo=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise Refused(f"{name!r} is not a server name as its tools are named, mcp__<name>__")
    key = repository_key(repo, project)
    if key is None:
        raise Refused("no origin remote and no --repo: an answer is stored by the repository it applies to")
    store = read_store()
    store.setdefault(key, {})[role] = name
    write_store(store)


def main(argv):
    usage = ("usage: servers.py <forge|tracker|wiki> --found <name>... [--host <host>] | --record <name>"
             " [--repo <host>/<owner>/<repo>]")
    if not argv or argv[0] not in ROLES:
        raise Refused(f"unknown role {argv[0] if argv else ''!r}: one of {', '.join(ROLES)}\n{usage}")
    if len(argv) < 2:
        raise Refused(usage)
    role, rest = argv[0], argv[1:]
    options = {}
    for option in ("--host", "--repo"):
        if option in rest:
            i = rest.index(option)
            if i + 2 != len(rest):
                raise Refused(usage)
            options[option], rest = rest[i + 1], rest[:i]
    host, repo = options.get("--host"), options.get("--repo")
    if repo is not None and role != "forge":
        raise Refused("--repo is for the forge; the tracker and the wiki take --host")
    if rest and rest[0] == "--record":
        if len(rest) != 2 or host is not None:
            raise Refused(usage)
        record(role, rest[1], os.getcwd(), repo)
        print(f"recorded {role}: {rest[1]}")
        return
    if not rest or rest[0] != "--found":
        raise Refused(usage)
    found = rest[1:]
    if any(n.startswith("--") for n in found):
        raise Refused(usage)
    verdict, names = resolve(role, found, host, os.getcwd(), repo)
    print(" ".join([verdict, *names]))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Refused as e:
        print(f"servers.py: {e}", file=sys.stderr)
        sys.exit(1)
