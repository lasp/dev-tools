# GitHub issues as the tracker

How a skill writes a ticket where the standard's tracker is GitHub Issues
(`python3 "<plugin root>/scripts/profile.py" --defaults --field issue_tracker.kind` prints
`github`), or where it prints `not yet recorded` and the skill confirmed GitHub Issues on a
repository with the person for the run: the issue's fields, the items a write plan may hold, the
read-back and the paste file. The ticket is an issue in that confirmed repository, or at `--field
issue_tracker.location`, or this repository's own issues when that prints `none`; its key is the
number, `12` in file names and arguments, `#12` wherever a person reads it. Showing the plan, its
gate, the order, running it and failures are `<plugin root>/skills/using-jira/write-plan.md`'s,
read with the differences below; the server is picked as `<plugin root>/skills/using-github/SKILL.md`'s
"Picking the server" sets out for role `tracker`, before the first call.

## The issue

- **Title**: one line, starting with a verb, at most twelve words.
- **Body**: the description in `<plugin root>/standards/ticket-format.md`'s format, in Markdown as
  that file shows it, each section under its `#` or `##` heading, never a bold line in its place.
  GitHub stores the body as it is sent, so nothing is converted.
- **Labels**: only labels the repository already has; a label is never created. The server has no
  tool that lists a repository's labels, only `get_label` for one name, so check each label a plan
  would send with `get_label`, and offer only those the profile maps or the repository's issues
  carry (`list_issues`, `issue_read` `get_labels`): a label no issue carries yet is missed unless
  the person names it. One `get_label` cannot find is left out and said so. A role's label is `--defaults --field issue_tracker.roles.<role>`, `none` for a
  role with no label, and `not yet recorded`, on a tracker not yet recorded, read as `none`.
- **State**: `open`, or `closed` with a `state_reason`: `completed` for the `finished` role,
  `not_planned` for `abandoned`, and `duplicate`, with `duplicate_of`, for a ticket merged into
  another.

There is no issue type, component, epic, parent, due date, estimate, Projects field or sub-issue:
a plan never holds one, and the hook gives no decision on a call that sends one. Neighbors have
no typed links: a ticket names them as `#<n>` in the body's sections, Related Out of Scope Tickets
for work taken out of its scope, and The code today for one it builds on. A pull request names its
issue on the `Ticket:` line `pr-create` writes, never with a closing keyword.

## What an item is

| Item | Tool | Target | Shown as |
| --- | --- | --- | --- |
| Create | `issue_write`, `method: create`: `owner`, `repo`, `title`, `body`, `labels` | `<owner>/<repo> <title>` | The title, the labels and the body in full. Until it exists the issue is `new:<slug>` in every other item |
| Update | `issue_write`, `method: update`, `owner`, `repo`, `issue_number`, with what changes: the `title`, the `body`, the `labels` as one list, or the `state` with its `state_reason` and, for a duplicate, `duplicate_of` | `<owner>/<repo>#<n>` | Each field now and after; the body in full; labels as the whole list now and after, since the call replaces it |
| Comment | `add_issue_comment`: `owner`, `repo`, `issue_number`, `body` | `<owner>/<repo>#<n>` | The comment in full. An `Original request` or a session comment opens with the plain first line `using-jira`'s "Copy-paste output" gives, no Markdown before its first word, since the revision finds the baseline by it |

Moving a ticket into a role is a labels update: the role's label added and any other mapped
label removed, since an issue carries at most one. A move into a role whose label is `none` or
`not yet recorded` is skipped and said so: an open issue with no mapped label is already `filed`,
and `approved` and `implementation` have nothing to move to. The move from `filed` to `approved` is
the ticket writer's approval, proposed only when the person asks for it. Closing is a state
update, last.

The order is `write-plan.md`'s, with these steps empty: links, and assignees, which no plan holds
here.

## Showing it

As `write-plan.md`'s "Showing it" says, written to `.review/github-plan.md` and
`.review/github-plan.json` in place of `.review/jira-plan.md` and `.review/jira-plan.json`. Write
both in the turn that shows the plan, before its gate, every time it is shown, then ask the gate and
end the turn; a plan file written after the person answers records nothing. The `.md` is written
with the Write tool, named as a link at the gate, since the texts sent are copied from it and a plan
shown without it cannot be run; the `.json` with `write-plan.md`'s command, `plan github` in place
of `plan jira`. Each line's target is as the table gives it, its owner, repository and title copied
exactly as the call will send them, since the hook compares them case and all (`docs/contracts.md`,
"The GitHub approval record"); an item on an issue not yet created names it
`<owner>/<repo>#new:<slug>`, and every create, a follow-up's included, is followed by `slug=<slug>`:

```bash
python3 "<plugin root>/scripts/approval.py" plan github <<'EOF'
issue_write example/widgets Sum the counts of a part listed twice
slug=sum-parts
add_issue_comment example/widgets#new:sum-parts
add_issue_comment example/widgets#12
issue_write example/widgets Sum a part listed twice in by_part() too
slug=by-part
EOF
```

A posted comment can be edited or deleted on GitHub, but its first text reaches whoever
watches the repository, so say so.

## Running it

- **No conversion.** Each text is written to `<dir>/<item>.md`, copied verbatim from
  `.review/github-plan.md`, and sent as it is.
- **Find the tools** with `ToolSearch` by what they do (`issue write`, `add issue comment`), as
  `using-github` says. With neither, hand everything over to paste and say why in one line, a
  server not connected or failing as `<plugin root>/skills/work/servers.md` sets out.
- **The hook records the yes**, as `write-plan.md` says, writing `.review/github-approval.json`,
  which `hooks/issue-gate.sh` reads, from `.review/github-plan.json`, and putting the number a
  create's `url` ends in for its `new:<slug>`. A call sends only the arguments the table names; the
  hook gives a call with any other, such as `assignees`, no decision. It allows only a call the
  record lists, from this session, for 30 minutes, and gives no decision on any other, so the
  person's own permissions decide it. It spends each item once its call lands, as `write-plan.md`
  says of the Jira record.
- **A failure** is handled as `write-plan.md` says; a no at a permission prompt is one. A failed
  call keeps its item, and a create that timed out may have landed, so a create sent again can file
  a second issue: before a create that failed or timed out goes again, search the repository's
  open issues for its exact title (`search_issues` or `list_issues`), and when one is there, take
  its number as the create's and go on.

## Read it back

For each issue the plan touched, one `issue_read` `get`, and `get_comments` when the plan posted a
comment, and say for each item whether it landed: the title, the labels and the state as sent, the
body equal to the text sent once line endings are made `\n`, and each comment present. A body that
differs is a failed item, named with the first line that differs.

## The paste file

`.review/context/<ticket>.issue.md`, for a person to file by hand what the plan did not write:

```
Title:  <the title>
Labels: <the labels, comma-separated, or none>

<the body, in Markdown>

----
Comment to post
<the Original request comment, as using-jira's "Copy-paste output" words it, in Markdown>

----
Session comment
<the session comment, as using-jira's "Copy-paste output" words it>
```

A block with nothing to post is left out. The person creates the issue with the title, labels and
body, then posts `Comment to post` and `Session comment` as comments, in that order.
