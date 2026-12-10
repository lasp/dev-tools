"""Tests for scripts/servers.py, which resolves the MCP server serving a role for a repository. Run with `python3 -m unittest discover -s tests`."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "servers.py"
_spec = importlib.util.spec_from_file_location("servers", SCRIPT)
servers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(servers)

COPILOT = {"type": "http", "url": "https://api.githubcopilot.com/mcp/"}


def atlassian(**env):
    return {"command": "uvx", "args": ["mcp-atlassian"], "env": env}


class Remote(unittest.TestCase):
    def test_every_form_of_a_remote_gives_one_key(self):
        for url in ("https://github.com/Org/Repo.git", "https://user@github.com/org/repo/",
                    "git@github.com:org/repo.git", "ssh://git@GitHub.com:22/org/repo",
                    "https://github.com:443/org/repo"):
            with self.subTest(url=url):
                self.assertEqual(servers.normalize_remote(url), "github.com/org/repo")

    def test_an_ssh_alias_is_its_own_key(self):
        self.assertEqual(servers.normalize_remote("git@gh-work:org/repo.git"), "gh-work/org/repo")

    def test_a_remote_without_owner_and_repository_is_refused(self):
        for url in ("/srv/repo.git", "https://github.com/repo", "git@github.com:repo.git", ""):
            with self.subTest(url=url), self.assertRaises(servers.Refused):
                servers.normalize_remote(url)


class Hosts(unittest.TestCase):
    def test_what_a_configuration_says_of_its_host(self):
        cases = [
            (COPILOT, "forge", {"github.com"}),
            ({"type": "http", "url": "https://copilot-api.corp.ghe.com/mcp/"}, "forge", {"corp.ghe.com"}),
            ({"command": "npx", "args": ["-y", "mcp-remote", "https://api.githubcopilot.com/mcp/"]}, "forge",
             {"github.com"}),
            ({"command": "github-mcp-server", "args": ["stdio"], "env": {"GITHUB_HOST": "https://ghe.example.org"}},
             "forge", {"ghe.example.org"}),
            ({"command": "docker", "args": ["run", "-i", "-e", "GITHUB_HOST=ghe.example.org",
                                            "ghcr.io/github/github-mcp-server"]}, "forge", {"ghe.example.org"}),
            ({"command": "docker", "args": ["run", "-i", "--env=GITHUB_HOST=https://ghe.example.org/",
                                            "ghcr.io/github/github-mcp-server"]}, "forge", {"ghe.example.org"}),
            (atlassian(JIRA_URL="https://jira.example.org", CONFLUENCE_URL="https://wiki.example.org/wiki"),
             "tracker", {"jira.example.org"}),
            (atlassian(JIRA_URL="https://jira.example.org", CONFLUENCE_URL="https://wiki.example.org/wiki"),
             "wiki", {"wiki.example.org"}),
            ({"command": "uvx", "args": ["mcp-atlassian", "--jira-url", "https://jira.example.org"]}, "tracker",
             {"jira.example.org"}),
            ({"command": "uvx", "args": ["mcp-atlassian", "--confluence-url=https://wiki.example.org"]}, "wiki",
             {"wiki.example.org"}),
            ({"command": "docker", "args": ["run", "-i", "-e", "JIRA_URL=https://jira.example.org",
                                            "ghcr.io/sooperset/mcp-atlassian"]}, "tracker", {"jira.example.org"}),
            (COPILOT, "tracker", {"github.com"}),
        ]
        for server, role, hosts in cases:
            with self.subTest(server=server, role=role):
                self.assertEqual(servers.server_hosts(server, role), hosts)

    def test_a_configuration_that_cannot_tell_gives_no_host(self):
        cases = [
            (None, "forge"),
            ({"command": "github-mcp-server", "args": ["stdio"]}, "forge"),
            ({"command": "docker", "args": ["run", "-i", "-e", "GITHUB_HOST", "ghcr.io/github/github-mcp-server"]},
             "forge"),
            ({"command": "github-mcp-server", "env": {"GITHUB_HOST": "${GH_HOST}"}}, "forge"),
            ({"type": "http", "url": "https://mcp.atlassian.com/v1/sse"}, "tracker"),
            ({"command": "uvx", "args": ["mcp-atlassian", "--env-file", "/home/me/.env"]}, "wiki"),
            (atlassian(JIRA_URL="https://jira.example.org"), "wiki"),
            (atlassian(CONFLUENCE_URL="https://wiki.example.org"), "forge"),
        ]
        for server, role in cases:
            with self.subTest(server=server, role=role):
                self.assertEqual(servers.server_hosts(server, role), set())


class Resolve(unittest.TestCase):
    """The CLI in a checkout of the test's own, with its own configuration and store directories."""

    def setUp(self):
        self.project = Path(tempfile.mkdtemp()).resolve()
        self.config = Path(tempfile.mkdtemp())
        self.xdg = Path(tempfile.mkdtemp())
        for d in (self.project, self.config, self.xdg):
            self.addCleanup(shutil.rmtree, d)
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.remote("https://github.com/Org/Repo.git")
        self.servers({})

    def remote(self, url):
        subprocess.run(["git", "-C", str(self.project), "remote", "remove", "origin"], capture_output=True, check=False)
        if url:
            subprocess.run(["git", "-C", str(self.project), "remote", "add", "origin", url], check=True)

    def servers(self, configured):
        (self.project / ".mcp.json").write_text(json.dumps({"mcpServers": configured}))

    @property
    def store(self):
        return self.xdg / "lasp-dev" / "servers.json"

    def run_servers(self, *args):
        env = {**os.environ, "XDG_CONFIG_HOME": str(self.xdg), "CLAUDE_CONFIG_DIR": str(self.config)}
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.project, env=env,
                              capture_output=True, text=True, check=False)

    def resolved(self, *args):
        r = self.run_servers(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def refused(self, *args):
        r = self.run_servers(*args)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(r.stdout, "")
        return r.stderr

    def test_one_found_server_is_used_whatever_its_configuration(self):
        self.assertEqual(self.resolved("forge", "--found", "anything"), "use anything")

    def test_nothing_found_is_none(self):
        self.assertEqual(self.resolved("tracker", "--found"), "none")

    def test_servers_the_configuration_cannot_tell_apart_are_probed(self):
        self.servers({"a": COPILOT, "b": COPILOT, "c": COPILOT})
        self.assertEqual(self.resolved("forge", "--found", "a", "b", "c"), "probe a b c")

    def test_the_server_at_the_host_is_used(self):
        self.servers({"jira-one": atlassian(JIRA_URL="https://one.example.org"),
                      "jira-two": atlassian(JIRA_URL="https://two.example.org")})
        self.assertEqual(self.resolved("tracker", "--found", "jira-one", "jira-two", "--host", "two.example.org"),
                         "use jira-two")

    def test_a_server_placed_at_another_host_is_dropped(self):
        self.servers({"ghe": {"type": "http", "url": "https://copilot-api.corp.ghe.com/mcp/"},
                      "local": {"command": "github-mcp-server"}})
        self.assertEqual(self.resolved("forge", "--found", "ghe", "local"), "use local")
        self.assertEqual(self.resolved("forge", "--found", "ghe"), "none")

    def test_one_placed_server_wins_over_a_connector_the_configuration_cannot_place(self):
        self.servers({"github": COPILOT})
        self.assertEqual(self.resolved("forge", "--found", "claude_ai_GitHub", "github"), "use github")

    def test_a_connector_alongside_an_unplaced_server_is_probed(self):
        self.servers({"local": {"command": "github-mcp-server"}})
        self.assertEqual(self.resolved("forge", "--found", "claude_ai_GitHub", "local"),
                         "probe claude_ai_GitHub local")

    def test_without_a_host_every_found_server_is_a_candidate(self):
        self.servers({"jira-one": atlassian(JIRA_URL="https://one.example.org"),
                      "jira-two": atlassian(JIRA_URL="https://two.example.org")})
        self.assertEqual(self.resolved("tracker", "--found", "jira-one", "jira-two"), "probe jira-one jira-two")

    def test_a_recorded_answer_is_used_in_any_clone_of_the_repository(self):
        self.servers({"a": COPILOT, "b": COPILOT})
        self.assertEqual(self.resolved("forge", "--record", "b"), "recorded forge: b")
        self.assertEqual(self.resolved("forge", "--found", "a", "b"), "use b")
        self.remote("git@github.com:org/repo.git")
        self.assertEqual(self.resolved("forge", "--found", "a", "b"), "use b")

    def test_a_recorded_answer_not_found_or_placed_elsewhere_is_ignored(self):
        self.servers({"a": COPILOT, "b": COPILOT, "c": {"type": "http", "url": "https://copilot-api.x.ghe.com/mcp/"}})
        self.store.parent.mkdir(parents=True)
        self.store.write_text(json.dumps({"github.com/org/repo": {"forge": "c"}}))
        self.assertEqual(self.resolved("forge", "--found", "a", "b", "c"), "probe a b")
        self.store.write_text(json.dumps({"github.com/org/repo": {"forge": "gone"}}))
        self.assertEqual(self.resolved("forge", "--found", "a", "b"), "probe a b")

    def test_recording_keeps_the_other_entries_and_writes_whole(self):
        self.store.parent.mkdir(parents=True)
        self.store.write_text(json.dumps({"github.com/other/repo": {"forge": "x"},
                                          "github.com/org/repo": {"wiki": "w"}}))
        self.resolved("tracker", "--record", "t")
        self.assertEqual(json.loads(self.store.read_text()),
                         {"github.com/other/repo": {"forge": "x"}, "github.com/org/repo": {"wiki": "w", "tracker": "t"}})
        self.assertEqual(sorted(p.name for p in self.store.parent.iterdir()), ["servers.json"])

    def test_without_origin_the_tracker_resolves_and_nothing_is_stored(self):
        self.remote(None)
        self.servers({"jira-one": atlassian(JIRA_URL="https://one.example.org")})
        self.assertEqual(self.resolved("tracker", "--found", "jira-one", "other", "--host", "one.example.org"),
                         "use jira-one")
        self.assertEqual(self.resolved("wiki", "--found", "p", "q"), "probe p q")
        self.assertIn("no origin remote", self.refused("forge", "--found", "a"))
        self.assertIn("no origin remote", self.refused("wiki", "--record", "p"))
        self.assertFalse(self.store.exists())

    def test_a_named_repository_is_resolved_and_recorded_without_origin(self):
        self.remote(None)
        self.servers({"a": COPILOT, "b": COPILOT, "ghe": {"type": "http", "url": "https://copilot-api.corp.ghe.com/mcp/"}})
        self.assertEqual(self.resolved("forge", "--found", "a", "b", "ghe", "--repo", "github.com/Other/Tool"),
                         "probe a b")
        self.assertEqual(self.resolved("forge", "--record", "b", "--repo", "github.com/Other/Tool.git"),
                         "recorded forge: b")
        self.assertEqual(json.loads(self.store.read_text()), {"github.com/other/tool": {"forge": "b"}})
        self.assertEqual(self.resolved("forge", "--found", "a", "b", "--repo", "github.com/other/tool"), "use b")
        self.assertEqual(self.resolved("forge", "--found", "a", "ghe", "--repo", "corp.ghe.com/team/tool"), "use ghe")

    def test_a_named_repository_is_keyed_on_itself_not_origin(self):
        self.servers({"a": COPILOT, "b": COPILOT})
        self.resolved("forge", "--record", "a")
        self.assertEqual(self.resolved("forge", "--found", "a", "b", "--repo", "github.com/other/tool"), "probe a b")
        self.resolved("forge", "--record", "b", "--repo", "github.com/other/tool")
        self.assertEqual(self.resolved("forge", "--found", "a", "b"), "use a")
        self.assertEqual(json.loads(self.store.read_text()),
                         {"github.com/org/repo": {"forge": "a"}, "github.com/other/tool": {"forge": "b"}})

    def test_a_named_repository_is_refused_off_the_forge_or_out_of_form(self):
        for role in ("tracker", "wiki"):
            with self.subTest(role=role):
                self.assertIn("--repo is for the forge", self.refused(role, "--found", "a", "--repo", "github.com/o/r"))
                self.assertIn("--repo is for the forge", self.refused(role, "--record", "a", "--repo", "github.com/o/r"))
        for value in ("o/r", "github.com/o/r/x", "https://github.com/o/r", "git@github.com:o/r", "github.com//r", ""):
            with self.subTest(value=value):
                self.assertIn("is not <host>/<owner>/<repo>", self.refused("forge", "--found", "a", "--repo", value))
                self.assertIn("is not <host>/<owner>/<repo>", self.refused("forge", "--record", "a", "--repo", value))
        self.assertIn("usage", self.refused("forge", "--found", "a", "--repo"))
        self.assertIn("usage", self.refused("forge", "--repo", "github.com/o/r"))
        self.assertFalse(self.store.exists())

    def test_a_store_not_of_its_form_is_refused(self):
        self.store.parent.mkdir(parents=True)
        for text in ("{", "[]", '{"github.com/org/repo": {"forge": 1}}', '{"github.com/org/repo": {"ci": "x"}}'):
            with self.subTest(text=text):
                self.store.write_text(text)
                self.assertIn(str(self.store), self.refused("forge", "--found", "a", "b"))
                self.assertIn(str(self.store), self.refused("forge", "--record", "a"))

    def test_bad_arguments_are_refused(self):
        self.assertIn("unknown role", self.refused("ci", "--found", "a"))
        self.assertIn("unknown role", self.refused())
        self.assertIn("--host is for the tracker", self.refused("forge", "--found", "a", "--host", "github.com"))
        self.assertIn("usage", self.refused("forge", "--record"))
        self.assertIn("usage", self.refused("forge", "--found", "a", "--host"))
        self.assertIn("not a server name", self.refused("forge", "--record", "mcp__a__b c"))
        self.assertIn("usage", self.refused("forge"))
        self.assertIn("usage", self.refused("forge", "--list", "a"))
        self.assertIn("usage", self.refused("forge", "--found", "a", "--other"))

    def test_a_remote_that_is_not_owner_and_repository_is_refused(self):
        self.remote("/srv/repo.git")
        self.assertIn("is not <host>/<owner>/<repo>", self.refused("forge", "--found", "a"))


if __name__ == "__main__":
    unittest.main()
