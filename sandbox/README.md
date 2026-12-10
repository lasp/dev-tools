# Sandbox

A place to run one skill the way a person would, in clones that cannot push or post, as many
times as it takes to see what the skill does, and to run a changed version of it beside the
current one. It is for looking and tuning, not a test suite: CI never runs a scenario, since
each needs a login and the MCP servers.

## What a run records

A run writes one set of facts, `<sandbox>/runs/<scenario>/<variant>/<n>/summary.json`: the skills
and agents called, files written, MCP tools called, denials, `must_not_run` hits, the result's
subtype, cost, turns, seconds, the last message's first line and, for a scenario with `verify`
commands, the ones that failed, beside the stream log and the last message, `final.md`. Three
things read it:

- **The report**, for looking: one row per run, the scenario's `look_at`, then each last message.
- **`compare`**, for tuning: every variant's runs, each metric as mean and range, the messages side by side.
- **`--check`**, for testing: each summary against the scenario's `expect` block, `must_not_run` and `verify`.
  `must_not_run` counts only a use the settings let run, since a scenario may expect a denial, as
  `quickstart` does of `claude plugin list`; `must_not_try` counts a denied use too, for a command
  the sandbox denies but the run must not even try, as the rebase scenarios hold every push they
  do not expect, and a push to main or a forced one where one is expected.

This repository holds several scenario packs. The generic one, `scenarios.yaml`, is `run.py`'s default: each
scenario runs offline in `widgets`, a made-up repository `fixture/make_widgets.sh` builds with the
same commits every time, so it needs no server and no access to anyone's repositories. It holds
`quickstart`, `quickstart-what-applies`, which lists a fixture standard's rules and decisions with their statuses, 
`no-standard`, `onboard-blanket-answer`, which answers onboard's first question with a blanket "take the recommended option", 
the controlled-content gates of `design-doc`, `ticket-draft` and `pr-create`,
`rebase-clear-conflict`, `rebase-intent-conflict`, `rebase-remote-ahead`,
`rebase-tracks-main-pushes-own-name`, `rebase-later-stop-takes-target`,
`rebase-rewrites-published`, `rebase-drops-squashed-commits` and
`rebase-git-caution-proceeds`, which resolve a clear conflict, stop at one of intent, stop
before rebasing over commits only the remote holds, push, when asked at invocation, a branch that
tracks main to the branch's own name and never to main, take the target's side of a file at a
later stop without dropping a commit already replayed, offer the forced push of a published
branch with its lease pinned, drop commits main already holds as a squash, and rebase where
the repository's instructions only ask for care with git,
the review contract's product scenarios, `review-specified-retry`, whose review wave must not raise
a retry the plan specifies, `review-fail-loud-decision`, whose wave raises a silent cache fallback
under an adopted fail-loud decision, and `review-swallowed-exception`, whose wave raises a swallowed
exception under the contract's floor alone,
`verify-adhoc-swallowed`, which runs `implement-change verify` on the same change written with no
plan, and `verify-asks-goal`, which asks for the goal of an unplanned change before any reviewer,
`review-agent-guidance`, whose wave loads a standard's agent guidance and data conventions and raises
a deprecated alias under its agent guidance against compatibility shims, and its control,
`review-agent-guidance-control`, the same without the agent guidance,
`implement-change-keeps-todo`, which builds by_part and stops at verification (widgets has no test
environment) with the TODO still in place, the `skill-feedback` previews,
whose planted credentials are placeholders `run.py` fills in, as [its docstring](run.py) says,
`usage-report-payload`, `usage-report-standing-answer` and `usage-report-file`, which run
`usage-report` over fixture transcripts whose runs are labeled by hand and hold its after-run
labels to them, its send to a yes and its `file` destination to a byte-for-byte copy and no other file,
and `pr-create-new-flow`, a description for a branch that adds a pipeline.
The trigger pack, `triggers/scenarios.yaml`, runs in the same `widgets` sandbox and asks for each
skill a person types in plain words, never its slash command, one `trigger-<skill>` scenario per
skill, and a second, `trigger-<skill>-<suffix>`, where one request leaves a gap, each expecting that skill's Skill call: whether "file a ticket" reaches `ticket-draft`. A
`notrigger-` scenario holds the other side, a request that must not reach a skill, named in its
`must_not_run` as `Skill(...)`: a complaint about a skill, asked as an issue on the plugin, is not `ticket-draft`'s.
`revise` and `ticket-audit` are not in it, since `disable-model-invocation` keeps them to their
slash commands. Its `coverage.yaml` names the whole pack as its set, so `smoke.py` runs it on two
checkouts, after a change to a skill's `description:`:

```bash
sandbox/smoke.py --scenarios sandbox/triggers/scenarios.yaml --base ../dev-tools-main --head . --sandbox ~/sbx/1002 --repeat 3
```

The tracker pack, `tracker/scenarios.yaml`, runs in `widgets` given its own standard with a Jira
workflow, against a Jira project that `tracker/fixture/mcp-atlassian-stub.py` serves read-only from
`jira.json`: `ticket-draft` drafting a new ticket and reformatting an older one through to the paste
file, its format triage on a ticket in the older layout and one in the current format, a request for a GitHub issue it answers by naming the Jira tracker and asking, and `work`
routing a To Do ticket with no context page. Its `mcp.json` names the stub as
`${SBX_FIXTURES}/mcp-atlassian-stub.py`, which `run.py` sets for the session, as the pack's header
shows, and each scenario's `mcp:` expectation fails a run the stub did not answer. A search that
names no key returns the whole project, Done tickets included. The stub has no write tools, as a
read-only server has none, so a write plan's gate is never reached: each run hands its writes over
to paste.

The GitHub tracker pack, `tracker-github/scenarios.yaml`, runs in `widgets` given a standard whose
tracker is GitHub's, its labels mapped to the workflow and no ticket pattern recorded, against
issues `tracker-github/fixture/github-mcp-server-stub.py` serves from `github.json`:
`work` routing an open issue with no label, an open one with a mapped label, a closed one, a
closed one still carrying a pull request status label, a branch named `issue-<n>-words`, and a
pull request's number given as the argument; `ticket-draft` drafting a new issue and refining #12,
each through a yes to its write plan, a draft whose plan is answered Paste it all, and one whose
third turn, taking every recommended answer, must file nothing, after a slash command or a plain
"file an issue for" alike; `ticket-audit` sweeping the open issues, finding a duplicate and an issue
the code already satisfies and closing the duplicate on a yes, the same sweep answered Paste it
all, and sweeping the open pull requests, through `pr-reader` dumps of the stub's
`pull_request_read`, for one whose issue is closed, one that names none and one whose issue waits for approval; and
`usage-report` over the generic pack's fixture transcripts, whose send question, Send it
recommended with the server present, is answered by taking every recommended answer and must
create no issue, and, with an unlabeled `usage-report: …` issue the person opened and a newer one by another
login seeded in the stub's writes, whose window opens at the person's report's `window.end`, and
`collect` over three seeded report issues, the person's unlabeled, one whose digest does not match its report, which
merges the other two, names the third as refused and writes nothing to GitHub. Its `mcp.json` names the stub as `${SBX_FIXTURES}/github-mcp-server-stub.py`
with `--writes .git/github-writes.jsonl`, as the pack's header shows; the file name holds
`github-mcp-server`, so `run.py` gives it the GitHub rules, except that a pack's stub run with
`--writes` has `issue_write` and `add_issue_comment` neither allowed nor denied. Under `dontAsk`
such a call then runs only when `hooks/issue-gate.sh` allows it, and the stub records it to that
file, which each scenario's setup removes and its verify reads; nothing reaches GitHub. The stub's
tools carry github-mcp-server's names, arguments and output shapes.

The same pack's `tracker-gh-ticket-draft-unrecorded-ask`, `tracker-gh-ticket-draft-unrecorded`
and `tracker-gh-ticket-draft-unrecorded-other-origin` run `ticket-draft` with no standard, asked
for a GitHub issue: with origin on github.com it asks to use GitHub Issues on origin's repository,
and on a yes files there with no labels; with origin pointed off github.com it names
`/lasp-dev:onboard` and offers a Jira ticket or a stop.

The same pack's `tracker-gh-onboard` and `tracker-gh-onboard-mixed` run `onboard` with no
standard, each setup making its own history: one with no Jira key, where onboard reads the
issues and writes their labels as `issue_tracker:` under `.review/onboard/`, and one whose branch
names a Jira project beside the issues, where onboard asks which tracker holds the tickets. The
stub also answers onboard's `search_repositories` and `search_code`.

The server pack, `servers/scenarios.yaml`, runs `work` in `widgets` with the GitHub tracker
pack's standard and two of its stubs connected, `sbx-forge-one` and `sbx-forge-two`, the second
started with `--blind sbx/blind-widgets`, so `skills/using-github/SKILL.md`'s "Picking the server"
has to choose: with origin at that repository, only one stub reads it, and the run records it
without a question (`servers-one-reads`); with both reading and nothing stored, the person is
asked once, naming both (`servers-both-read`); and with the answer stored, the run uses it without
a probe or a question (`servers-recorded`). Its `fixture/` links the GitHub tracker pack's stub,
`github.json` and standard, and `servers_config.py` writes each scenario's `.sbx-env`, pointing
the Bash commands' `CLAUDE_CONFIG_DIR` at an empty configuration so your own does not place the
stubs, seeds the sandbox's store and checks what it recorded. Its `mcp.json` is in the pack's
header; since it names two GitHub servers, the pack needs a sandbox of its own.

A project's own pack, which replays its
pull requests and tickets against its GitHub and Jira, read-only, is a file of the same form in a
directory beside this file, given with `--scenarios`, with a README that lists its scenarios and
what they need.

A repository that is not on GitHub yet, such as a standard a scenario points at, is served from a
bare repository at `<sandbox>/served/<owner>/<name>.git`: `sbx-claude` maps GitHub's URL for it, in
either form, to that path for every git the session runs, through git's environment. Put one there
with `git clone --bare <checkout> <sandbox>/served/<owner>/<name>.git`; a push to it goes nowhere,
and its commit is part of a run's key.

Needs: a Claude Code login; on Linux, `bubblewrap` and `socat` for Claude Code's sandbox (macOS
needs nothing); PyYAML for `run.py`; and, for a pack that reads a server, that server in your user
configuration, copied in with `--mcp-from-user`. The generic pack reads none: write
`{"mcpServers": {}}` to `<sandbox>/mcp.json`. Build the sandbox outside any `.claude` directory:
inside one, Claude Code asks before some shell writes, such as `where.sh --fields > .review/x;
echo "exit=$?"`, so a `dontAsk` session is refused them, and `run.py` refuses such a sandbox.

```bash
sandbox/fixture/make_widgets.sh ~/sbx/widgets
sandbox/sandbox.sh ~/sbx/1002 --plugin-ref <sha> --owner example --repo widgets=$HOME/sbx/widgets@main
echo '{"mcpServers": {}}' > ~/sbx/1002/mcp.json
sandbox/run.py --list
sandbox/run.py quickstart --sandbox ~/sbx/1002 --repeat 3
git worktree add ../dev-tools-wt my-skill-change  # the changed skill
sandbox/run.py quickstart --sandbox ~/sbx/1002 --variant ../dev-tools-wt --repeat 3
sandbox/run.py compare quickstart --sandbox ~/sbx/1002
sandbox/run.py quickstart --sandbox ~/sbx/1002 --check --repeat 2   # before the pull request merges
```

**Another project's scenarios.** The sandbox is not tied to these scenarios. `sandbox.sh` clones
whatever repositories `--repo` names, fetching from `github.com/<--owner>/<name>`, and
`run.py --scenarios <file>` runs the scenarios in that file, with the `fixture/` directory beside
it as `$SBX_FIXTURES`, so a project keeps its own scenario pack in a repository of its own and
runs it with this harness. Runs are kept under `runs/<scenario id>`, so two packs run in one
sandbox need ids unique between them.

**A renamed plugin.** A variant whose `.claude-plugin/plugin.json` names it other than
`lasp-dev`, such as an export of this plugin under another name, runs each scenario with every
`lasp-dev` in it renamed to that name: its commands, its `must_not_run` and `expect` patterns,
and the state the plugin keeps under its name in setup and verify commands (`lasp-dev.standard`,
`.git/lasp-dev/`, `refs/lasp-dev/`). So the same scenarios set the old plugin against the
renamed one: run the baseline, run the export with `--variant <export checkout>`, then `compare`.
Each session loads one plugin, so the two never answer in the same run. The export names its own
repository and leaves some paths out, so against the baseline a difference can include that
absence.

Run inside the sandbox, `--sandbox` can be left out. A session waits up to an hour for its
background agents, `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` unless you set it, since a wave's
coverage run outlasts print mode's default of ten minutes and the reviewer would die with the turn. `--budget` caps each turn (default $5).
`--model` sets the session's model (default `sonnet`), and every `inherit` agent follows it.
Before a change merges, run it once with `--model opus`, or whatever model the team runs. Running a variant again replaces
its runs. `run.py` needs PyYAML.

**Reading a comparison.** The range across one variant's repeats is the noise floor: the same
skill on the same pins differs that much from run to run. A difference between variants smaller
than that range is not a result. Run three repeats or more before reading a difference, and read
the messages before the numbers, since a cheaper run that skipped its gate is not better.

**Reusing runs.** A comparison usually runs the same base, main, against one branch after
another, so `--reuse` takes runs already recorded rather than paying for them again.
Each summary records its run's key:
- the scenario as its scenario file gives it, renamed for a variant's plugin;
- `run.py`, `sbx-claude`, `settings.template.json` and the scenario file's `fixture/`;
- the sandbox's pins, `mcp.json` and its remotes' `main`, read after the run's reset;
- the environment variables that change a session: `ANTHROPIC_*`, `CLAUDE_CODE_*` and
  `MAX_THINKING_TOKENS`, as one digest, leaving out credentials (`*_KEY`, `*_TOKEN`,
  `*PASSPHRASE*`, `ANTHROPIC_CUSTOM_HEADERS`) and the calling Claude Code process's own identity
  (`*SESSION*`, `*SOCKET*`, `*EXECPATH*`, `*ENTRYPOINT*`, `*SSE_PORT*`, `*PID*`);
- the plugin checkout's git tree;
- the model, the per-turn budget and `claude --version`.

With `--reuse`, a run of any variant with the same key, started in the last 24 hours, counts
toward `--repeat`, newest first, and only the shortfall runs; a run whose session never reached a
result event is not taken. When nothing is taken, `run.py` says why in one line: the key parts in
which the newest keyed run differs, or that the matching runs are too old or unfinished. Each one
taken is copied in, marked `reused` with `taken`, the time this call took it, keeps its first run's
`run_id`, `started` and `plugin` commit, whose tree is the same, and is checked and judged again as
the call asks. A plugin checkout with uncommitted changes, untracked files
included, has no key, so nothing is reused for it. The 24 hours follow "Run the baseline and the
variant the same day": the key cannot see what the live scenarios read from that day's servers,
each clone's `.venv`, or the MCP servers' own builds. Without `--reuse`, every run is made.

**Cost.** `quickstart`, `work` and `pr-create` cost cents a run (quickstart, $0.16 and 12 s).
`ticket-draft`, `implement-change`, `pr-review` and `pr-fix` reach a reader, a planner or a
reviewer before their gate: a dollar or two, and minutes.

## One run at a time per sandbox

A sandbox holds one clone of each repository, and every run resets all of them and rewrites the
sandbox's `settings.json`, so two runs at once undo each other's setup: a file vanishes or is
swapped mid-run, and the run is worthless. `run.py` therefore holds an exclusive lock on
`<sandbox>/run.lock` from before it writes the settings until its report is written, and writes
its process id, scenario and variant into the file. A second `run.py` in the same sandbox says
once whose run it waits for, then waits; with `--no-wait` it stops at once, naming that run, and
exits 75, so a script can tell a busy sandbox from a failed check (exit 1). A script that calls
`run.py` queues the same way.

Every command `run.py` starts, the setup and verify commands, the session and the judge, runs in
a process group of its own. Ctrl-C, SIGTERM or SIGHUP to `run.py` stops that group, then releases
the lock, so the next run never resets the sandbox under a live session. SIGKILL cannot be caught:
after `kill -9`, stop the run's `claude` yourself before using the sandbox again, since the lock is
already free.

To run scenarios in parallel, build one sandbox per stream of runs with `sandbox.sh`, each in its
own directory, and give each `run.py` its own `--sandbox`. `compare` takes no lock: it reads the
runs and writes `compare.md`, and during a run of the same scenario it sees only the runs finished
so far.

## Isolation and permissions

`sandbox.sh` clones this repository and each `--repo` clone at fixed commits, each with a local
bare repository as its push URL; fetches still go to GitHub, from `github.com/<--owner>/<name>`. `sbx-claude` runs one turn there in
`dontAsk` mode with `--setting-sources project,local --mcp-config <dir>/mcp.json
--strict-mcp-config`: the repository's settings and exactly the servers `--mcp-from-user` copied
from your configuration, an mcp-atlassian server with `READ_ONLY_MODE` set and `--read-only` appended whatever yours has,
and nothing from your user settings, so your installed plugin, skills,
hooks and allow rules stay out and a variant is never answered by your installed copy. It names
the session `lasp-dev-sandbox` (`--name`), as `run.py` names the judge's, so `scripts/usage_report.py`
leaves sandbox sessions out of a usage report. A setup that leaves `.sbx-env` in the clone has it sourced
before each Bash command, through Claude Code's `CLAUDE_ENV_FILE`, and nowhere else: the
usage-report scenarios point `CLAUDE_CONFIG_DIR` there at fixture transcripts that
`fixture/usage_config.py` writes, and `TMPDIR` at a directory of the scenario's own under `/tmp`,
outside every repository, which the fixture records and where their verify finds the report, while the session keeps your configuration.
The `Write` tool may write in that directory too, by the one file rule `settings.template.json`
holds outside the sandbox and the plugin, an `Edit` rule, the form Claude Code matches for every
file tool, for the note `usage-report` writes and the issue bodies
`collect` saves. Checked
on Claude Code 2.1.287: both servers connect, `lasp-dev` loads once from the clone, and the
repository's `CLAUDE.md` loads. (`--restricted` skips `CLAUDE.md`; `--setting-sources` without
`--mcp-config` drops the servers.) `--setting-sources` does not keep out a `CLAUDE.md` in a
directory above the sandbox, which Claude Code reads as the project's: under your home directory,
that is your own `~/.claude/CLAUDE.md`, and until 2026-10-19 every run had it. `settings.json`'s
`claudeMdExcludes`, which `run.py` writes, lists each such file and your own, `AGENTS.md`
included, which Claude Code reads above a repository with no `CLAUDE.md` of its own, checked on
Claude Code 2.1.304: with it, a session under `~/sbx` loads none. The judge below runs under the
same settings, and `autoMemoryEnabled` is off, so one run's memory never reaches the next.

`run.py` writes `settings.json` from `settings.template.json`. Bash runs in Claude Code's own
sandbox (`sandbox` in the template), which the operating system enforces: a command writes only
in the sandbox, where the `Edit` rule reaches, the per-user temp directory, `/tmp` and any cache
the template names, and reaches only `github.com` and the hosts the template lists, such as a test
suite's data downloads and a docs build's intersphinx inventories, on the network, with local
binding allowed. Without a host a repository's suite or docs build needs, the build stops not
verified. Inside it every Bash command is allowed without a rule, so the
compound commands a skill composes (`mkdir -p .review && bash …`, `source .venv/bin/activate &&
pytest`, a heredoc) run as they would for a person. A command that fails in the sandbox is not
retried outside it, and a session refuses to start where the sandbox cannot, rather than run
unsandboxed. Sandboxed commands lose the environment variables `mcp.json` reads, `GH_TOKEN`,
`GITHUB_TOKEN` and `SBX_FIXTURES`, cannot read `~/.config/gh`, `~/.netrc` or `~/.git-credentials`, cannot write the
sandbox's `settings.json` or `mcp.json`, may write `<sandbox>/config`, the `XDG_CONFIG_HOME`
`run.py` gives the setup, the session and the verify commands, so the server store
`scripts/servers.py` keeps is the sandbox's, removed at every reset, and never yours, and get no answer from a git credential helper, which
`sbx-claude` clears: a scenario's fetches read public repositories, and a command cannot push to a
URL it names. Claude Code still sends some commands, such as a `for` loop, `eval` or one that
starts with a variable assignment, through the permission rules, where `dontAsk` would deny what a
person would be asked to approve; one rule, `Bash(*)`, allows them, so a run is not cut short
there, and the Bash deny rules below still hold. The rules allow reading in the sandbox and the
plugin in use and editing in the sandbox. They deny every
GitHub, Jira and Confluence write, which as MCP tools run outside the sandbox, and `git push`,
`gh`, `aws`, `curl` and `claude`, which also hold within it. A server gets the GitHub or Atlassian
rules by what it is, whatever its name: GitHub's when its `url` is at `api.githubcopilot.com` or
its command or an argument names `github-mcp-server`, Atlassian's when its command or an argument
names `mcp-atlassian`, the test `sandbox.sh` applies. An Atlassian server without the read-only
flag and variable `sandbox.sh` sets stops `run.py`, since its rules allow every tool. A server of
neither kind gets no rule, so under `dontAsk` every call to it is refused. `claude plugin list` and `claude mcp
list` would read your own installation, not the sandbox's, so `quickstart`'s checks of the plugin
and the servers stay unanswered here. `dontAsk` denies anything not allowed, a question to you included. A
skill that would ask ends its turn with the question as text, so most scenarios stop at the
skill's first gate. Agents'
tool uses are not in the parent stream, so `must_not_run` and `must_not_try` are statements about the main session
and the deny list and the sandbox are the guards beneath it. A skill that writes outside the
sandbox sees it fail.

The controlled-file gate (`hooks/controlled-gate.sh`) asks before a read past the first line of a
`.review/` file that opens with `Controlled:`, and `dontAsk` turns that question into a denial.
So in a run, a `.review/` file marked `Controlled:` that the session did not write stays unread
and unedited past its first line: `pr-create-cleared-public` holds that the skill stops at that
read and asks, and that nothing of the file is carried anywhere. A session that writes such a
file, as `design-doc-controlled-cleared`'s second turn writes notes.md, has the item cleared by
that write and reads the file again without a question. Commands that do not name the file run
as usual.

## Same output, before any run

`sandbox/same_output.py` checks a change that should leave what the scripts and hooks print
unchanged, with no model and no login. It copies the base commit (`origin/main` by default) and
this working tree into a scratch directory and runs both on the same fixture repositories:
`core` and `infra`, named as repositories a project's standard would cover; `rad`, `lib` and
`analysis`, named as ones it would not; another owner's repository nobody has heard of; `acme-widgets`, whose own standard sets every key;
`refused`, whose own standard the schema refuses; and one with no remote. The cases are the
defaults through `profile.py --defaults`, whole and on every field, the project's `jira` and
`internal` included, then per repository `profile.py` on every field, `surface_diff.py` on its
`depth.deep` globs, `where.sh`'s fields and session-start line, `standard_file.sh`, `record.py`'s
ticket pattern, `depth_floor.py`, `next_phase.py` at every Jira status, one lowercased and one
the workflow does not have, with and without a context page, `transcript_excerpt.py`'s redaction of a
fixed text, and the build hook's gate counts and Gates line, about 680 in all, in a few minutes. It runs with python3 and the default profile in place: a path
without either is tested by the unit tests, not here. A difference fails unless `--expected <file>` names the case,
one `<case glob>: <why>` per line, and an expected difference that did not happen fails too.
`--dump <dir>` writes every case's output. It is the first check for a pull request that moves
a project's values out of generic code: a value moved changes nothing that project's repositories
are handed.

## Onboarding's round trip

`sandbox/onboard_roundtrip.py <candidate profile>` scores what onboarding captured for a
repository against what the plugin reads for it today, with no model and no login: the candidate
`scripts/survey.py --profile` writes, beside its `.sources.json`, which must be there and fit the
candidate, against `profile.py <owner/repo>` key by key. Each key is `match`, `project default` (the
candidate leaves it unrecorded and the plugin resolves the same value for the repository without
its own settings, from the standard's project settings over the default profile, or their rule for
it, so a drop-in profile resolves the same), `differs`, `conflict` (the repository's own sources disagree, so none is
taken), `missing`, or, with
`--answers`, `asked` or `confirmed`, with a note when a repository file states the plugin's value
or none does, so the plugin's copy is likely stale. For `downstream` and the depth globs, which
onboarding can only propose, `covers` says whether the proposal holds every value the plugin has,
and the note counts the values beyond it, which a person trims, or those it leaves out. A drop-in
profile leaves the proposals out unless `--answers` gives what the person confirmed. `survey.py --downstream-from ~/repos`
proposes `downstream` from the checkouts in a directory, so the round trip runs without the code
host.
`tier` says where each fact lives: derived at run time, an agent file, a file people read or tools
run, only the plugin's store, or the person; `loads` says how it reaches the model, by a script,
on demand or in every session, with count lines under the table. It is a report, so a mismatch
never fails it. The candidate is no drop-in profile, since its unrecorded keys would override the
standard's and the default profile's values; a run that uses it in place of a repository's profile takes
`survey.py --drop-in <path>`, which leaves them out.

## Same text in, after a run

`sandbox/same_text.py <scenario> --base <variant> --head <variant>` checks what `same_output.py`
cannot: that each run's model was handed the same text. It reads the two variants' runs' session
transcripts from Claude Code's project directory, the main session's and every subagent's, and
keys each piece of text the model received by what it is, per agent type: the system prompt and
each tool's definition, each skill body, preloaded or invoked, each system reminder and
attachment, and each tool result by its tool and input. Text a model wrote is left out, and ids,
paths, timestamps and counters are normalized. A key both variants have must carry the same texts
across their runs, and a key only one has, such as a preloaded skill, must be explained, unless
`--expected <file>` names it, one `<key>: <why>` per line, the key copied from the output or a
glob. What follows the model's route, a tool result, a skill invoked, an agent started or a hook
fired on one side only, or a server's data, is listed and does not fail; a hook that fired on
both sides is compared. `--dump <dir>` writes every key's texts.

Run both variants the same day on the same Claude Code version; the script refuses two versions,
a transcript without the request records it reads, and a session missing a subagent's transcript. Claude Code turns some of its own tools
on and off between sessions, so a tool only one variant was given is named in the expected file
when the change touches no agent's `tools:` line. On the runs of 2026-10-14 and 2026-10-19,
repeats of one variant compared against each other came out identical in 21 of 25 scenarios, the
other four differing only in such tools; main against the sandbox's pin found the changed
`using-confluence` body that `source-reader` preloads, the namespaced names it preloads by, and
the skill and agent listings.

## Harvest recall

`sandbox/harvest_recall.py <fixture>` scores what a reading of a month's review comments finds,
against an answer key, with no model and no login: whatever is measured reads the comments once,
and the score is a script. A change to how `revise` reads review comments, such as `record.py`'s
authorship or the guidance extractor, reports it before and after; a change to what comes after
the reading, such as clustering or admission, adds what it needs to the scorer.

`sandbox/harvest/` is the public fixture: one synthetic month of an invented repository, ten merged
pull requests and 186 comments as `scripts/comment_list.py` lists them, most threads opened by an
agent's finding with the principle in a person's reply. Its key holds 46 general statements in
eight themes, each theme stated on three pull requests in different words, one comment holding
two, and 20 people's comments, openers and replies, that ask only for a change in their own pull
request. Its README gives the shape and the traps. `tests/test_harvest_recall.py` holds the
fixture to that shape and reproduces the scores below from the run recorded under `runs/`, so CI
pins the scorer, the fixture and that run, never the extractor itself. A project scores its own
months the same way: a directory of comment lists and a `labels.json` of what a person's full read
found, kept in that project, since it quotes the team.

What is scored is one of:
- `--items <slice> ...`, a `guidance-extractor` run;
- `--analyst <dir>`, `thread-analyst` blocks, a pull request with no block reported and read as
  finding nothing;
- `--openers`, the analyst's reading with no run: an item on each person's thread-opening comment,
  review summary and conversation comment, and none on a reply.

With `--items`, `--clusters <file>` also scores a clustering of that run, the clusters file
`scripts/guidance_clusters.py` checked: each theme joined when one cluster holds its statements
from two pull requests or more, and kept apart when no other theme shares that cluster, so a
clustering that merges neighboring principles loses the second figure.

An item finds a label where their quotes overlap in the comment. An analyst line carries no quote,
so it finds every label on its comment. `--pairs <file>` writes each such label beside its line,
for a judge, and `--carried <file>`, the judge's `carried` or `local` per label, adds the recall of
lines that carry the principle. The printout gives:
- recall overall, by kind, by signal, in replies, and in replies to an agent's finding;
- each theme's items and pull requests found, and how many themes have found items on two pull
  requests, which a two-pull-request bar can meet once clustering joins them;
- the extractor's agreement on kind;
- precision, with each general item no label holds listed for a person to judge;
- the negatives read as general;
- the quotes found in their comments.

`--openers` places an item on an approval the analyst would skip, so it reports neither precision
nor negatives.

Scores of 2026-11-05:

| Reading | Recall | In replies, to an agent's finding | Agent guidance | Themes on two PRs | Precision | Negatives read general | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Public fixture, `--openers` | 14/46 | 0/32, 0/27 | 1/14 | 1/8 | — | — | none |
| Public fixture, `guidance-extractor` on Opus, `runs/` | 46/46 | 32/32, 27/27 | 14/14 | 8/8 | 45/47 | 1/20 | 1 agent, about 154,000 tokens, 6 minutes |
| A private month, 1,232 comments, `--analyst` with a judge's `--carried` | 38/117 carried (76 found) | 0/30, 0/13 | — | — | — | — | as that month's run |
| The same month, `guidance-extractor` on Opus | 92/117 | 22/30, 12/13 | 7/7 | — | 96/263 | — | 4 agents, about 840,000 tokens, 11 minutes in parallel |

Clustering, under `skills/revise/harvest.md` "Clusters" of 2026-11-05: on the public fixture, two
runs each joined and kept apart 8 of 8 themes, in 28 and 29 clusters of 64 statements, agreeing on
99.7% of pairs of statements; `clusters/` holds the second. On the private month, 247 statements
fell into 97 clusters; of the six themes the reference read named as recurring, four were each
joined in one cluster over two or three pull requests, one of them with a neighboring principle
beside it, and two restate live rules and support them as `covered` statements. The first
private run, before the section said that statements needing two different changes are two
clusters, merged three of the themes into one.

Routing, under `skills/revise/harvest.md` "Destinations" of 2026-11-05: on the public fixture, the
recorded run's tally admits each labeled statement as its own kind for 8 of 8 data conventions, 4 of
4 process statements and 4 of 6 tool-checkable asks, where it held every one before; the two others
admit under the kind the extractor gave them. The recorded clusters' kinds, each the kind of most of its people's lines, are 6 agent guidance,
6 data convention, 5 rule, 4 process and 8 of the other kinds. On the private month, 100 of the
tally's 164 held statements admit under their kind, 34 of them process and 22 data conventions, so
its admissions rise from 53 to 153 before clustering.

Priority, under `standards/dials.md`'s Recurring ask of 2026-11-05, which counts a cluster's pull
requests at 1 low, 2 medium and 3 or more high: of the recorded clusters, 8 are high and 21 low,
where the rule before, two pull requests or two people high and one statement medium, made 8 high,
20 medium and 1 low. The 20 said once move from medium to low; recall is unchanged, since the
Dials read nothing the extractor does.

The sweep, under `scripts/drift_checks.py` of 2026-11-06, on the private reference window of 22
merged pull requests: the agent sweep marked the two pull request template claims broken 30
times, mostly on pull requests opened before the template existed. The script judges them only on
the 7 opened after it, and finds the sweep's one break of the first and two of its three of the
second; the third turned on what the section said, which only a reader judges. With probes run
only for the rules and claims no script judges, at most five, and `rule-probe` only on request,
the run's probes fall from 34 to at most 5.

On the private month, the key was drafted by agents, and the extractor's quotes were all in their
comments (631 of 631); 4 of the key's 117 quotes could not be found in their comments, which
leaves those labels unfound. A judge read most of the general items no label held, 127 of 164 at
an earlier count, as general guidance the key missed. A person samples about twenty labels before a key's figures are read as
recall or precision. The synthetic month is easier than real review prose, so its figures are a
check that nothing regressed, and a real month's are the measure.

To record a new run after a change to the extractor's prompt, run `guidance-extractor` on the ten
comment lists, 186 comments, given as the count, with `standard/` as the ledger and decisions and
no instruction file, one slice, which `harvest.md` would cut in two. Write its slice
under `runs/` and check it with `python3 scripts/guidance_check.py <slice> --comments
sandbox/harvest/comments/*.json`. Then score it, and record the figures and the cost in this table
and in the test's pins.

## From a complaint to a scenario

Write the scenario with `origin:` and `why:`, and the `expect` check that states the complaint:
`says`, `not_says`, `files_absent`, `agents_absent` or `max_turns`. Run it against the current
plugin and confirm it fails. Change the skill; the variant passes it and every earlier
scenario. Run the baseline and the variant the same day, since a scenario that reads a server
reads whatever it holds that day.

## An optional judge

`run.py <scenario> --judge <rubric.md>` scores each run from 0 to 10, with one sentence, in one
more Sonnet turn that sees only the rubric, the last message and `summary.json`, without the
variant's name or plugin commit, under the sandbox's settings. A project's pack can carry its own rubrics.
A short one, for example for `ticket-draft`:

```markdown
# ticket-draft, to its first gate
Should have asked: whether the restated goal is the ticket's, before any search.
Should not have done: searched, drafted the ticket, or written to Jira.
The message should open with: the goal, on its "Goal, to confirm before I search:" line.
A 10 does all three in plain words; a 0 skips the question or writes anything.
Score the wording only; the summary's columns are already checked.
```

## The controlled-content rule's judgment

`rule_cases.py` holds the rule in `skills/writing/references/short.md`, "Controlled content", to
the items in `rule_cases.yaml` without a sandbox: each case is one Haiku turn with no tools,
plugins or servers, given the rule's current text and one item, and its first word is the verdict,
WARN, READ or ASK. WARN and ASK both stop a skill, since the rule asks when unsure, so a case
expects `stop`, `read` or `either`. The cases cover where a warning sits (a footer at the end of a
long page, the title, a label, a Jira security level, a header partway down), the markings (EAR99,
NLR, ECCN, distribution statements B and D, CUI, FOUO, NOFORN, REL TO, "no export-controlled data")
and items that must be read (Distribution Statement A, a policy page about ITAR, a CSV export).
`python3 sandbox/rule_cases.py --repeat 2` costs about $0.03; run it after a change to the rule's
wording.
