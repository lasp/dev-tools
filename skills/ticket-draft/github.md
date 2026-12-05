# A GitHub tracker

Read by `ticket-draft` where `python3 "<plugin root>/scripts/profile.py" --defaults --field
issue_tracker.kind` prints `github`, and where it prints `not yet recorded` and the person said
yes to GitHub Issues on origin's repository. The issues' repository, `<owner/repo>` below, is the
one `--field issue_tracker.location` prints, or origin's, from `git remote get-url origin`, where
that prints `none` or the tracker is not yet recorded. Every `source-reader` task this run starts
is given `Tracker: github <owner/repo>`, `settle.md`'s and `reformat.md`'s `ticket` reads and the
stored read-back included. With no tracker recorded, no role has a
label: each step that needs one is skipped and said so in one line. The ticket is an issue, its
key the number: `12` in file names, `#12` wherever a person reads it. The issue's fields, the
plan's items, the record, the read-back and the paste file are
`<plugin root>/skills/using-github/issues.md`'s; read it before step 7. What differs from
SKILL.md's steps is below; the rest runs as written, `settle.md` and `reformat.md` included.

- **The source.** An issue's number, `#12` or `12`, is read with one `source-reader` running
  `ticket 12`, given `Tracker: github <owner/repo>`; a block that says `Not an issue: #12 is a pull
  request` makes it a pull request source (`sources.md`). GitHub stops the draft for an existing
  issue where SKILL.md says Atlassian does; Atlassian is needed only for the year plan, which is
  skipped without it and said once, as "Reads" says.
- **Step 1.** `<ticket>.original.txt` holds the issue's body verbatim. The opening block's heading
  is `## #12 · <title>` and its second line `Issue · <state> · <labels, or no labels>`, with
  `in work: <assignee, or no assignee>` added on an issue in work, as SKILL.md step 1 says.
- **Step 2.** The `search` reader is given `Tracker: github <owner/repo>` in place of `Jira:
  <project>`.
- **Steps 3 and 5.** An issue has no epic, component, due date or typed link. The year-plan month,
  when the plan was read, and a parent the `ticket` block's `Links:` line names, `parent: #<n>`,
  are said in Placement and go nowhere else: no item sets or changes a parent. A neighbor the text names
  stays in the body: under Related Out of Scope Tickets when it takes work out of scope, otherwise
  in The code today, each as `#<n>`. A piece of a split or a follow-up names the issues created
  before it by number and those after it by title. With no `References:`, the estimate says it has
  none to compare with, as step 5 says, and stays in `.review/`.
- **Step 7's plan** is the items `issues.md` gives. In the turn that shows the plan, before its
  gate: write `.review/github-plan.md`, run the command below with `--with "Looks right"`, which
  writes `.review/github-plan.json`, show the plan with the `.md` linked, ask the gate, and end the
  turn. The hook records the yes only for a plan file written before the person answers: run after
  the yes, the command records nothing and every write prompts. Every create, a follow-up's
  included, is followed by its `slug=` line. For a new issue and a follow-up:

  ```bash
  python3 "<plugin root>/scripts/approval.py" plan github --with "Looks right" <<'EOF'
  issue_write example/widgets Sum the counts of a part listed twice
  slug=sum-parts
  add_issue_comment example/widgets#new:sum-parts
  add_issue_comment example/widgets#new:sum-parts
  issue_write example/widgets Sum a part listed twice in by_part() too
  slug=by-part
  EOF
  ```

  The items:
  - For an existing issue: the `Comment to post` unless the block's `Original request comment:`
    is `yes`, then the body, and the title when step 7 proposes a new one, as one update, then the
    `Session comment`.
  - For a new issue: the create, with its title, the body and no labels unless the person names
    some the repository has, then the `Comment to post` and the `Session comment`.
  - A merge closes the issue not kept with `state_reason: duplicate` and `duplicate_of` the kept
    one, after its `Merged from` comment on the kept one.
  - A move into a role is a labels update, offered only when the person asks for it and only
    when `--defaults --field issue_tracker.roles.<role>` prints a label; `none` or `not yet
    recorded` skips it, said in one line. `jira.roles` is not read.
- **Step 8.** The paste file `<ticket>.issue.md` is written first, as `issues.md`'s "The paste
  file" lays it out. Then, on Write all, with no plan command run in this turn:
  1. Write each text to `.review/context/<ticket>.send/<item>.md`, and check the hook's message
     names the approved items, as `issues.md` says.
  2. Make each call in order. A create's number, the last part of its `url`, replaces
     `new:<slug>` in the items after it; the hook puts it in the record.
  3. Read each issue back as `issues.md`'s "Read it back" says, record each item's outcome in
     `<ticket>.writes.md`.
  4. A create's number replaces the slug: rename `.review/context/<slug>.md`, `<slug>.issue.md`,
     `<slug>.original.txt`, `<slug>.send/` and `<slug>.writes.md` to the number, and write the
     page's heading, and its `.review/context.md` copy's, as `# #12 · <title>`.

  Without the write tools, or on Paste it all, the paste file is the hand-off: say so in one
  line and give its path. The closing summary names each issue written as `#12` with the URL the
  create or the read-back gave. Unless the plan moved it, the last line says a ticket writer
  approves the issue next by adding the label `--defaults --field issue_tracker.roles.approved`
  prints, naming it, or, where that prints `none`, on the issue itself, and names
  `/lasp-dev:work 12`. On a tracker not yet recorded, the last line says the approval label is
  skipped since no tracker is recorded, and names `/lasp-dev:onboard`, which records one, in place
  of `/lasp-dev:work 12`.
