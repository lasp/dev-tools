#!/usr/bin/env bash
# PreToolUse on Jira and Confluence tools, whatever the server is named, recognized by the tool's
# role rather than one server's names: a tool whose name mentions Jira or Confluence, as
# mcp-atlassian's jira_ and confluence_ tools and the Atlassian Rovo MCP server's camelCase tools
# (createJiraIssue, updateConfluenceContent) do, and Rovo's executeWrite and executeDestructive,
# which run any of its tools by name. A read passes. A write
# of a kind a write plan holds, made by the main session, is allowed only when
# .review/jira-approval.json at the repository's top level, from this session and under APPROVAL_TTL
# seconds old, lists that tool with that target: hooks/approval.sh writes it from the person's yes
# at the plan's gate (skills/using-jira/write-plan.md) and removes each item once its call has run,
# so asking again at each of a dozen calls adds no check. docs/contracts.md, "The Jira approval
# record", owns its shape and each tool's target. A record that does not allow the call leaves it
# asked about: an ask prompts in auto mode too, where passing silently would leave the call to the
# classifier. An ask or deny rule in the person's settings still applies over the allow. Every other
# call waits for a yes: a Jira write that deletes, removes or moves, an update that uploads local
# files, a confluence_update_page carrying a parent_id, which moves the page, a tool the plan does
# not use, and any write a subagent makes, which never writes.
#
# The name is matched in any case. A read is a tool whose name, after its jira_ or confluence_
# prefix when it has one, opens with get_, search, list_, check_, download_ or batch_get_ in any
# case, or with get, list, lookup, download, export or diff followed by a capital. Any other tool,
# one a later server version adds included, counts as a write outside the plan; only mcp-atlassian's
# lower-case tool names can be allowed by a plan, so every other server's write is asked about.
# Input it cannot read, or any call when jq is missing, is asked about too.
#
# With the argument `target`, it prints the target of a call it could allow as a JSON string, or
# nothing, and decides nothing: scripts/approval.py reads it to spend the item a call used, so the
# target has this one definition.
set -u
mode=${1:-}

APPROVAL_TTL=1800

decide() {
  [ "$mode" = target ] && return
  printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"%s","permissionDecisionReason":"%s"}}\n' "$1" "$2"
}
ask() { decide ask "$1"; }

command -v jq >/dev/null || { ask "jq is not installed, so the Atlassian gate cannot tell a read from a write. Allow it only if you know the call writes nothing."; exit 0; }
input=$(cat)
# The record sits at the repository's top level, found from the payload's cwd, so a session
# working in a subdirectory reads the same one.
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
cwd=${cwd:-$PWD}
top=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null) || top=$cwd
record="$top/.review/jira-approval.json"
tool=$(printf '%s' "$input" | jq -r '.tool_name // empty' 2>/dev/null)
agent=$(printf '%s' "$input" | jq -r '.agent_id // empty' 2>/dev/null)
op=${tool##*__}
lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
lop=$(lower "$op")
case "$lop" in
  "") ask "The Atlassian gate could not read the tool name. Allow it only if you know the call writes nothing."; exit 0 ;;
  jira_*|confluence_*) verb=${op#*_} ;;
  *jira*|*confluence*) verb=$op ;;
  *) [ "$op" = executeWrite ] || [ "$op" = executeDestructive ] || exit 0; verb=$op ;;
esac
case "$(lower "$verb")" in
  get_*|search*|list_*|check_*|download_*|batch_get_*) exit 0 ;;
esac
case "$verb" in
  get[[:upper:]]*|list[[:upper:]]*|lookup[[:upper:]]*|download[[:upper:]]*|export[[:upper:]]*|diff[[:upper:]]*) exit 0 ;;
esac
[ -n "$agent" ] && { ask "$op writes to Jira or Confluence from a subagent, and a subagent never writes. Deny it unless you asked for this call yourself."; exit 0; }
attached=$(printf '%s' "$input" | jq -r '.tool_input.attachments // empty | tostring' 2>/dev/null)
case "$attached" in
  ""|"[]") ;;
  *) ask "$op uploads local files to Jira, which no write plan does. Allow it only if you asked for exactly this."; exit 0 ;;
esac
if [ "$op" = confluence_update_page ] \
  && [ "$(printf '%s' "$input" | jq -r '.tool_input | objects | .parent_id != null' 2>/dev/null)" = true ]; then
  ask "confluence_update_page carries a parent_id, which moves the page, and no write plan moves a page. Allow it only if you asked for exactly this."
  exit 0
fi
case "$op" in
  jira_create_issue|jira_update_issue|jira_add_comment|jira_create_issue_link|jira_link_to_epic|jira_transition_issue|jira_assign_issue|jira_edit_comment|confluence_create_page|confluence_update_page|confluence_update_page_section)
    target=$(printf '%s' "$input" | jq -r --arg op "$op" '.tool_input as $i
      | if $op == "jira_create_issue" then [$i.project_key]
        elif $op == "jira_create_issue_link" then [$i.inward_issue_key, $i.outward_issue_key]
        elif $op == "jira_link_to_epic" then [$i.issue_key, $i.epic_key]
        elif $op == "jira_edit_comment" then [$i.issue_key, $i.comment_id]
        elif $op == "confluence_create_page" then [$i.space_key, ($i.parent_id // "-"), $i.title]
        elif $op == "confluence_update_page" then [$i.page_id]
        elif $op == "confluence_update_page_section" then [$i.page_id, $i.heading_text]
        else [$i.issue_key] end
      | if all(type == "string" and length > 0) then join(" ") else empty end' 2>/dev/null)
    if [ "$mode" = target ]; then
      [ -n "$target" ] && jq -n --arg t "$target" '$t'
      exit 0
    fi
    session=$(printf '%s' "$input" | jq -r '.session_id | strings' 2>/dev/null)
    if [ -n "$target" ] && [ -n "$session" ] && [ -f "$record" ] \
      && jq -e -s --arg s "$session" --arg op "$op" --arg target "$target" \
        --argjson now "$(date +%s)" --argjson ttl "$APPROVAL_TTL" \
        'length == 1 and (.[0] | .session == $s and (.t | type) == "number"
         and $now - .t >= 0 and $now - .t < $ttl and (.items | type) == "array"
         and all(.items[]; type == "object" and (.tool | type) == "string" and (.target | type) == "string")
         and any(.items[]; .tool == $op and .target == $target))' "$record" >/dev/null 2>&1; then
      decide allow "$op is an item of the write plan you approved."
      exit 0
    fi
    case "$op" in
      jira_*) ask "$op is not an item of a write plan you approved in this session: $record does not list it with this target. Allow it only if you asked for exactly this."; exit 0 ;;
    esac ;;
esac
server=""
case "$op" in
  executeWrite|executeDestructive)
    ask "$op runs a write through its server, which may be to Jira or Confluence and which no write plan holds. Allow it only if you asked for exactly this."
    exit 0 ;;
  jira_*|confluence_*) ;;
  *) server=" through a server whose tools no write plan can allow" ;;
esac
case "$lop" in
  *confluence*)
    # What the call writes, as the person saw it at the skill's gate: the page and, for a section
    # write, its heading. Each value is cut to 80 characters and loses its quotes, backslashes and
    # control characters, since the reason is printed inside a JSON string and a value the model
    # chose must not read as the hook's own words.
    what=$(printf '%s' "$input" | jq -r 'def v: tostring | gsub("[\"'\''\\\\[:cntrl:]]"; "") | .[0:80];
      .tool_input as $i | ($i | type) as $t
      | if $t != "object" then empty else
        [ (if $i.page_id then "page \($i.page_id | v)" else empty end),
          (if $i.title then "titled '\''\($i.title | v)'\''" else empty end),
          (if $i.heading_text then "section '\''\($i.heading_text | v)'\''" else empty end),
          (if $i.space_key and ($i.page_id | not) then "in space \($i.space_key | v)" else empty end) ]
        | join(", ") end' 2>/dev/null)
    if [ -n "$server" ]; then
      ask "$op writes to Confluence${what:+ ($what)}$server. Allow it only if it is the write you said yes to at the skill's gate, or asked for yourself."
    else
      ask "$op writes to Confluence${what:+ ($what)}, and no write plan you approved in this session lists it. Allow it only if it is the write you said yes to at the skill's gate, or asked for yourself."
    fi ;;
  *)
    if [ -n "$server" ]; then
      ask "$op writes to Jira$server. Allow it only if it is the write you said yes to, or asked for yourself."
    else
      ask "$op writes to Jira outside a write plan. Allow it only if you asked for exactly this."
    fi ;;
esac
