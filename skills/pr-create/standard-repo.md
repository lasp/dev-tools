# In a Repository With a Standard

`pr-create` reads this when the repository has `standards/review-rules.md`,
`standards/decisions.md` or a `standard:` pointer in `standards/profile.yaml`, as its "In a Repository With a Standard"
says.

Such a repository has adopted the standards workflow. Fill
`<plugin root>/skills/pr-create/body.md`, its `Ticket:` line being the one of the template the profile's `template`
names (`python3 "<plugin root>/scripts/profile.py" <owner/repo> --field template`, with
`<owner/repo>` the `origin` remote's), `<standard>/templates/<name>/PULL_REQUEST_TEMPLATE.md`, `<standard>` being what
`python3 "<plugin root>/scripts/profile.py" --standard` prints. When either exits 1 for a reason
other than the repository having no standard, the message ending "the repository has no
standard", show the person `profile.py`'s message and stop before writing the body. When the
repository has no standard, or the template reads `not yet recorded`, the repository's own
`.github/PULL_REQUEST_TEMPLATE.md` is the template, and with none, `body.md`'s headings alone. The headings follow `body.md`'s, high level to detail: Motivation, Change Summary,
Departures, then Details with Acceptance criteria, Design decisions, What changed and Testing, and
the Already checked block: Motivation, Change Summary, Departures and Details as `##` headings,
the rest as `###` under Details. Where the headings are `body.md`'s or the standard's
template's, none is added: an incidental change goes under Design decisions, and a known limit or a prerequisite goes in Change Summary when a reviewer must not miss it, and
under Design decisions otherwise; a heading the template has and `body.md` does not keeps its place
among the first three where it holds what a reviewer reads, and under Details otherwise.
`body.md`'s placeholders and comments say what each holds. The standard's template's Summary, where it has
one, is split: the problem as it stood goes to Motivation and what the change does to Change
Summary; its How to test becomes Testing. A repository's own `.github/PULL_REQUEST_TEMPLATE.md`,
used when the standard names none, is the repository's format and is kept: `body.md`'s sections
go under its headings, the why into its Summary. When the problem as it stood, how bad it was and
the goal cannot be stated there without losing the "because", **say so loudly** before showing
the description, in its own paragraph above it: name the template, the parts that could not hold
the why, and what was cut to fit. Mechanics, incidental changes, unverified prerequisites a reviewer need not act on and the
reasoning behind each go under Design decisions, one bullet of at most two sentences each; a
prerequisite or a widening of what can be committed, deployed or exposed stays in Change Summary.
After the `<details>` block, end the body with the generated-with line, carrying
the level as `pr-create`'s "The AI Assistance Level" says (D-013); add no other authorship line. Five parts are
not written from the diff:

- **The `Ticket:` line.** The body's first line, as `body.md` opens. It stays in every body, even where the title or
  Motivation names the ticket, since `scripts/record.py` finds the ticket only on it. The key the context page is filed under
  (`.review/context/<ticket>.md`), or without a context page the key from the branch name, after
  a `feature/`-style prefix if there is one, in any letter case, upper-cased unless the pattern matches it as written, and nothing after it
  but a multi-PR ticket's `· part k of n · base: <branch>`: Motivation, not the line, carries the
  problem. A template whose line holds a placeholder after the key, such as `— <what the ticket
  asked for>`, loses it, and what it asks for goes into Motivation. Motivation is drawn from the ticket's Motivation (Context on a ticket in the
  earlier format), from the context page when there is one, and otherwise from one
  `source-reader` running the task `ticket <key>`, asking the author for it, as the why-gate
  does, when the server cannot be reached, said as `<plugin root>/skills/work/servers.md` sets
  out with the ticket's Motivation as what is lost.
  Where the tracker is GitHub's (`python3 "<plugin root>/scripts/profile.py" --defaults --field
  issue_tracker.kind` prints `github`), the key is the issue's number and the line writes it
  `Ticket: #<n>`, or `Ticket: <owner/repo>#<n>` when `--field
  issue_tracker.location` prints a repository rather than `none`, so the link opens the tracker's
  issue and not this repository's `#<n>`; Motivation draws on the issue's Motivation, or its
  body without one. Never `Closes #<n>` or another
  closing keyword, since a ticket may take more than one pull request. Read a context page's first line
  on its own, then the whole page unless that line is a `Controlled:` line (`<plugin root>/skills/writing/references/short.md`, "Controlled content"). A context page that opens with a `Controlled:` line
  puts its key on the line and nothing in Motivation yet: name only the key, where it sits and the warning, quoted,
  describe nothing of it, not even where you stopped, and ask whether to read the page; on a yes,
  read the rest of it. A ticket the block lists as `Withheld:` puts its key on the line and nothing
  in Motivation: relay its question the same way, and on a yes run the task again with a `Cleared:
  <key>` line. Either way the cleared ticket's words go into Motivation only on a second yes, to
  those words in this pull request, naming the ticket and its warning, and never into a public
  repository's body without it. With no ticket at all,
  `Ticket: none — <why>`, the reason asked of the person. When the plan names more than one pull
  request, the line and the `Claims:` line after it take the form `body.md`'s first comment
  gives, from the `part=` and `base=` that `where.sh --fields` prints and the criteria the plan's
  Pull requests list gives this part. The body has one `Ticket:` line: `scripts/record.py`
  refuses a second.
- **"Used by" and Testing's Downstream line.** Name a consuming repository, and the run in it that shows the
  change, only when the context page's ripple names that consumer. With a context page and no
  ripple entry for a consumer, "Used by" says `nothing outside this repository` and the
  downstream bullet says none; without a context page, both say
  `not assessed: no ticket context page`. Never invent a consumer or a run.

- **The build line.** The branch's build is `.review/build/` when its `outcome.md` exists and
  `events.jsonl` records this branch as the build's, else `.review/build/done/<branch>/` when it
  holds an `outcome.md`: a build started on another branch since parked it there. Copy its
  `outcome.md`'s `Build:` line into "Already checked", as the block's first line, and its `Depth:`
  line as the second. A change not built through `implement-change` gets no block and no
  substitute line, and the skill asks nothing about it.
- **"Already checked".** After the build line, the `Gates:` and `Tokens since the build started:` lines from
  that build's `already-checked.md`, and the `Rules checked:`, `Declined:`, `Suggestions:`
  `Escalated:` and, when there are any, `Reopened:`, `Nominated:`, `Procedure:`, `Reproduced:` and `Ripple:` lines from
  `outcome.md`. Updating an open pull
  request's description keeps every `Reopened:` line its Already checked block already has and
  adds the outcome's, one per thread or `session-<pr>-<n>` id. Once a description carrying `Reopened:` lines is
  posted, opened or updated, delete the reopened file, `reopened_file=` in `where.sh --fields`: the body now holds the
  reopen, and `work` reads the file as a reopen not yet in it. Copy the lines as they are, `not recorded` and `?`
  included; never drop or estimate one: `scripts/record.py` reads `Build:`, `Plan:`, `Gates:`
  and `Tokens since the build started:` and refuses a block missing any, a labeled line with
  nothing after its label, and a `Rules checked:` or `Declined:` entry that does not open with a
  bare citation. With `outcome.md` and
  no `already-checked.md`, write `Gates: not recorded` and `Tokens since the build started: not
  recorded`. The plan line is `Plan: approved by <login>`, the
  login on the `Approved by:` line of the plan file the Base branch option reads, since the plan gate
  is the person's, `not recorded` copied as written, and `none` after the colon when the plan
  file or the line is absent.
- **The decisions in Change Summary and Design decisions.** When the context page the `Ticket:`
  line resolved, `.review/context/<ticket>.md`, has a "What changed from the original ticket"
  section, its decisions inform the Change Summary, and an alternative it names that a reviewer
  could have expected goes under Design decisions with why it lost, instead of composing them
  from the diff. That section records how the ticket was drafted, not where the change left it:
  Departures come from the ticket's Departures section, its `Departed:` comments and the build,
  as `body.md` says. Without the section, compose them from
  the diff and the ticket, and say so to the person when showing the description.
