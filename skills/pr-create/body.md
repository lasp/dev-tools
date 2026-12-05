<!-- A ticket in several pull requests: the template's own Ticket: line, never a second one,
becomes `Ticket: <key> · part k of n · base: <branch>`, a GitHub issue's key written `#<n>`, or `<owner/repo>#<n>` for a tracker in another repository, and the line after it
`Claims: AC-1, AC-3`, the Acceptance Criteria this part claims. A ticket in one pull request
keeps the line as standard-repo.md sets it and has no Claims: line. -->

Ticket: <key, as standard-repo.md sets it: the template's own line where it has one, never a second; no line in a repository without a standard>

<!-- The body runs from high level and short to detailed: Motivation, Change Summary and
Departures are what a reviewer reads; Details is reference for a closer look and for an agent.
A reader who stops at Departures can judge the change without opening the ticket. -->

## Motivation

<Past tense, active voice: the problem and what it cost first, in the repository's own words,
such as "Purchasing counted stock by hand each night and ordered a day late.";
then one plain sentence on what the ticket asked for. Drawn from the ticket's Motivation and a
design doc it or the plan names, linked; a reference to an AC-n supplements the sentence, never
replaces it.>

## Change Summary

<What is true once this merges, at the level of behavior, tied to the Motivation; not the
mechanics. What a reviewer must not miss stays here, one line each: a deploy prerequisite, a
behavior change another caller or service sees, a widened permission or exposure, a merge
order.>

Used by: <who calls it, naming each consumer that does from this repository's list, which
`<plugin root>/skills/downstream/SKILL.md`'s `check` step 2 gives, or "nothing outside this repository">

## Departures

- <each place the change differs from what the ticket or the design asked, at a high level, with
  its reason, the ticket's own Departures section and `Departed:` comments first: scope split or taken, a premise in the ticket that did not hold, a requirement
  dropped or added; a question the ticket left open that the plan gate settled, with its answer
  and who gave it>

<!-- When there is none: "None." and nothing else. -->

## Details

### Acceptance criteria

<!-- One row per Acceptance Criterion on the ticket, # its number there (the n of ticket/AC-n);
without a ticket, the plan's goals. Status is pass only when the build's test gate ran the test
at this head, else not run or by review. -->

| #   | Criterion | Test | Status |
| --- | --------- | ---- | ------ |
| 1   | <a few words naming it; the ticket holds its text> | <the test that guards it, or none> | <pass, not run or by review> |

### Design decisions

- <a Build: phrase other than passed, verbatim, first; each failure outcome.md lists as
  predating the change, with its evidence; on a bug fix, the root cause; every escalation, every design choice the plan left
  open with what was chosen and why, every provisional decision, marked `Provisional:`, with the answer it builds on, why it is
  not final, what it affects, what would make it final and where the diff applies it, every departure from the approved plan that is not one from the ticket, with its reason; the mechanics a reviewer might question>

<!-- When there is nothing: "Nothing outside the plan." and nothing else. -->

### What changed

- <each behavior or public-surface change the Change Summary did not already state, one line each; never a file tour>
- Public signatures: <added, altered or behavior, or "none">

### Testing

Run: `<the one command>`

- Downstream: <the run in the consuming repository and what to look for, or "none: no consumer
  is affected">

<details><summary>Already checked</summary>

Build: <the phrase from `.review/build/outcome.md`>
Depth: <light | standard | deep, from `.review/build/outcome.md`>
Gates: lint N · types N · tests N · reviewer rounds N · reviewers N · wall clock N min[ · patterns: <as the hook wrote it>]
Tokens since the build started: N in · N out · N cached, main session plus N subagents
Plan: <approved by login | none>
Rules checked: <key> fixed | <key> declined, ...
Declined: <key, bare, as standards/review-contract.md defines it> — <one-sentence reason, with no semicolon>; ...
Suggestions: <key, or file::symbol for an uncited finding> — <what was suggested, or why it was left>; ...
Escalated: <what, or "none">
Nominated: <a correction the person made at the plan or diff gate>; ...
Procedure: <a correction about how the skill or its agents worked>; ...
Reproduced: <test> failed before the fix, on a bug fix
Ripple: predicted <consumers or none> · verified <consumers or none> · breaks <consumers or none>, when `downstream check` ran
Reopened: <thread id, or session-<pr>-<n>> · <one clause>, when review reopened the design

</details>
