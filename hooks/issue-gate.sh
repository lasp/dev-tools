#!/usr/bin/env bash
# PreToolUse on a GitHub server's issue_write and add_issue_comment, whatever the server is named.
# It only ever allows: a call the main session makes is allowed when .review/github-approval.json at
# the repository's top level lists that tool with that target, so a write plan's calls do not
# prompt one by one. hooks/approval.sh writes the record from the person's yes at the plan's gate,
# and removes each item once its call has run. The record is
#   {"session": "<session_id>", "t": <epoch seconds>, "items": [{"tool": "<tool>", "target": "<target>"}]}
# the target being "<owner>/<repo> <title>" for an issue_write create, so an entry matches one
# create, and "<owner>/<repo>#<n>" for an issue_write update and for add_issue_comment. A call may
# carry only the arguments a plan sends: a create method, owner, repo, title, body and labels; an
# update those and issue_number, state, state_reason and duplicate_of; a comment owner, repo,
# issue_number and body. Every other call gets no decision, and the person's own permissions apply
# as they would without the hook: a record from another session, older than APPROVAL_TTL seconds,
# dated in the future, not in that shape, or not listing the call; a call from a subagent; a call
# carrying any other argument, such as assignees, a parent, issue fields or a reaction; input it
# cannot read; and any call when jq is missing. So a call outside a plan, such as skill-feedback's
# own create, prompts exactly as it did before the hook.
#
# With the argument `target`, it prints the call's target as a JSON string, or nothing for a call
# it would never allow, and decides nothing: scripts/approval.py reads it to spend the item a call
# used, so the target has this one definition.
set -u

APPROVAL_TTL=1800

command -v jq >/dev/null || exit 0
input=$(cat)
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
op=${tool##*__}
case "$op" in
  issue_write|add_issue_comment) ;;
  *) exit 0 ;;
esac
[ -n "$(printf '%s' "$input" | jq -r '.agent_id // empty' 2>/dev/null)" ] && exit 0
# The record sits at the repository's top level, found from the payload's cwd, so a session
# working in a subdirectory reads the same one.
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
cwd=${cwd:-$PWD}
top=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || top=$cwd
record="$top/.review/github-approval.json"
# The target is passed between jq calls as JSON, so a title's bytes reach the comparison as they
# are, trailing newlines included.
target=$(printf '%s' "$input" | jq -c --arg op "$op" '.tool_input as $i
  | def repo: if ($i.owner | type) == "string" and ($i.repo | type) == "string" and ($i.owner | length) > 0 and ($i.repo | length) > 0
      then "\($i.owner)/\($i.repo)" else empty end;
    def number: if ($i.issue_number | type) == "number" and $i.issue_number >= 1 and ($i.issue_number | floor) == $i.issue_number
      then $i.issue_number | tostring else empty end;
    def only($allowed): ($i | keys) - $allowed == [];
    def create: ["method", "owner", "repo", "title", "body", "labels"];
    def target:
      if ($i | type) != "object" then empty
      elif $op == "add_issue_comment" then (if only(["owner", "repo", "issue_number", "body"]) then "\(repo)#\(number)" else empty end)
      elif $i.method == "create" then
        (if only(create) and ($i.title | type) == "string" and ($i.title | length) > 0 then "\(repo) \($i.title)" else empty end)
      elif $i.method == "update" then
        (if only(create + ["issue_number", "state", "state_reason", "duplicate_of"]) then "\(repo)#\(number)" else empty end)
      else empty end;
  [target] | if length == 1 then .[0] else empty end' 2>/dev/null)
[ -n "$target" ] || exit 0
if [ "${1:-}" = target ]; then
  printf '%s\n' "$target"
  exit 0
fi
[ -f "$record" ] && printf '%s' "$input" | jq -e --arg op "$op" --argjson t "$target" --slurpfile r "$record" \
  --argjson now "$(date +%s)" --argjson ttl "$APPROVAL_TTL" '(.session_id | strings) as $s
  | ($s | length) > 0 and ($r | length) == 1
  and ($r[0] | .session == $s and (.t | type) == "number"
    and $now - .t >= 0 and $now - .t < $ttl and (.items | type) == "array"
    and all(.items[]; type == "object" and (.tool | type) == "string" and (.target | type) == "string")
    and any(.items[]; .tool == $op and .target == $t))' >/dev/null 2>&1 \
  && printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"%s is an item of the write plan you approved."}}\n' "$op"
exit 0
