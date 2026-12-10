---
name: using-github
description: >
  How the plugin reaches GitHub: which server serves each role for a repository, the `gh`
  alternative, an unreachable server and the push stop. Applies whenever a skill or agent uses
  GitHub, Jira or Confluence.
user-invocable: false
metadata:
  author: lasp-dev
  version: 1.5.0
---

## Resolving the tools

Resolve the GitHub tools with `ToolSearch` by what a tool does (`pull request read`, `get me`),
never by a server prefix: the server can be registered under any name. Resolve the write tools
the skill will post with (a review, a reply, creating or updating a pull request) at the same
time, so a server without them is known before any work. Call `get_me` to confirm the server
answers and to record the login, which goes in every attribution line. A skill resolves the
tools at the first step that reads GitHub, not before work that needs none, and takes only the
tools of the server "Picking the server" gives.

## Picking the server

Three roles each have one server per repository: the forge, GitHub; the tracker, Jira or GitHub
Issues; and the wiki, Confluence. `using-jira` and `using-confluence` pick theirs as this section
sets out, at the first step that needs the role.

1. **Find the servers.** `ToolSearch` for the role's probe tool by its exact name, with
   `max_results` 20: `list_commits` for the forge and a GitHub tracker, `jira_search` for Jira,
   `confluence_get_page_children` for the wiki. Each tool's `mcp__<server>__` prefix names a
   server; a broader search can return one server's tools and hide another's.
2. **Ask the script, before any probe or question.** In the repository's checkout, run
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/servers.py" <forge|tracker|wiki> --found <server>...`
   with `--host` or `--repo` where the note after these steps says, and do only what it prints:
   `use <server>`, `probe <server>...` or `none`. It reads the answer
   recorded for this repository first, so a server it says to use is used even when several are
   found; probe or ask only after it prints `probe`. An exit 1 is a refusal: show its message and
   stop the step.
3. **`use`**: use that server, and say nothing about it.
4. **`probe`**: read once with each candidate: `list_commits` on the repository, `perPage` 1, for
   the forge, or on the tracker's repository (`issue_tracker.location`, or this one) for a GitHub
   tracker; `jira_search` on `project = <ticket.project>`, limit 1; `confluence_get_page_children`
   on a parent page `wiki.md` names, limit 1. A candidate reads when the call returns a result that
   is neither an error nor empty; a 403, a 404, or an answer that the repository, project or page
   does not exist, means it does not.
   - One reads: record it with `servers.py <role> --record <server>`, use it, and say nothing.
   - Several read: ask the person once which serves this repository, naming them, and record the
     answer. An agent returns `<role>: undecided: <a>, <b>` instead, as
     `${CLAUDE_PLUGIN_ROOT}/skills/work/servers.md`'s "Agents" sets out.
   - None reads: "No server serves it" in `servers.md`; when every candidate failed with another
     error, such as a 401, "Connected, but the call failed".
5. **`none`**: "Not connected" in `servers.md` when nothing was found, and "No server serves it"
   when the configuration places every server found at another host.

For the tracker or wiki, add `--host <host>`: the host of the browse URL in `tracker.md`, of the
Confluence URL in `wiki.md`, or the `origin` remote's host for a GitHub tracker; with no standard,
leave it out. A skill reading a repository other than the checkout, such as the plugin's or the
standard's, adds `--repo <host>/<owner>/<repo>` for the forge, and probes and records with it too.
Where `ToolSearch` is not available, as in Copilot, every server offering the role's tools is a
candidate to probe.

A recorded answer holds for every clone of the repository and every later session, and is used
while the server is still found; an answer the configuration settles is not recorded, so it
follows the configuration. With no `origin` remote, as outside a repository, the tracker and wiki
are picked the same way and nothing is recorded, so a question is asked again each session; the
forge needs the remote, or `--repo`. To undo a recorded answer, delete the repository's entry
for the role from `${XDG_CONFIG_HOME:-~/.config}/lasp-dev/servers.json`. A 404 or 403 from the server picked, on a
repository that exists, is reported with the servers' names, never retried on another server by
guess.

## Default and alternative

The MCP server by default. `gh` once the person has said so in this session; agents still only
read, and every write still waits for the person's yes. A post goes through the same server, or
`gh`, as the reads.

`gh` cannot build the thread table: `pr-reader` reads the MCP server's output, and told
`GitHub: gh` it returns one refusal line (`ROADMAP.md`, the `gh api` adapter). A step that needs
the table stops there on `gh`; each skill says which of its steps that is.

## When the server cannot be reached

A server stops a skill only at the step that reads from it; elsewhere the skill goes on and names
what it skipped. Say so as `${CLAUDE_PLUGIN_ROOT}/skills/work/servers.md` sets out: which case it is, what is lost, whether the run goes on, and the fix,
with `/lasp-dev:quickstart`, the README's "MCP servers" and Claude Code's MCP guide. At the
step that needs the server, stop and offer the `gh` CLI; then wait. If `gh` is chosen and is
missing or unauthenticated, say so in one line, name `gh auth login`, and stop. An agent returns
the message to its caller and ends, without troubleshooting or reviewing from local state; the
caller asks the person.

## Passing it down

Tell every agent a skill spawns `GitHub: <server name>` or `GitHub: gh`. The agent reads with
that and nothing else.

## Issues as the tracker

Where the standard's tracker is GitHub Issues, read `${CLAUDE_SKILL_DIR}/issues.md` before drafting,
filing or changing an issue as a ticket: the issue's fields, a write plan's items, the read-back
and the paste file. The plugin root is `${CLAUDE_PLUGIN_ROOT}`: a path written `<plugin root>/…`
there starts at it.

## Pushing

A push waits for a yes that names it; it may share an option with the action that needs it, as
the gates in `skills/work/decision-points.md` allow. Where the repository's loaded instructions
(`CLAUDE.md` and what it imports, `AGENTS.md`) forbid an agent to push: print the exact command,
wait until the person says it is pushed, check that the remote has the commits, and go on.
