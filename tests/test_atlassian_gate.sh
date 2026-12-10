#!/usr/bin/env bash
# Feeds hooks/atlassian-gate.sh every tool mcp-atlassian 0.23.1 offers, under a server name of
# the person's choosing, and checks that each read passes silently, each write a write plan holds,
# Jira or Confluence, is allowed from the main session only when this session's unexpired,
# well-formed approval record lists it with its target, and is asked about otherwise and from a
# subagent, an update uploading files or moving a page is asked about, every other write is asked
# about, a tool the list does not know is asked about, a tool from another server passes, and with
# `target` it prints only the target of a write it could allow. Feeds it the Atlassian Rovo MCP
# server's Jira and Confluence tools too, and checks that each read passes, each write and
# executeWrite or executeDestructive is asked about, and none is allowed by a record, and that a
# name in upper case is gated by its verb the same way and never allowed by a record. Also checks
# that hooks.json's matcher sends it every such tool and no other.
# Run: bash tests/test_atlassian_gate.sh
set -u

root=$(cd "$(dirname "$0")/.." && pwd)
gate="$root/hooks/atlassian-gate.sh"
failures=0
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work" || exit 1

check() {
  if eval "$2"; then
    echo "  ok    $1"
  else
    echo "  FAIL  $1"
    failures=$((failures + 1))
  fi
}

reads="jira_get_user_profile jira_search_assignable_users jira_get_issue_watchers jira_get_issue
jira_search jira_search_fields jira_get_field_options jira_get_project_issues jira_get_transitions
jira_get_worklog jira_download_attachments jira_get_issue_images jira_get_agile_boards
jira_get_board_issues jira_get_sprints_from_board jira_get_sprint_issues jira_get_link_types
jira_batch_get_changelogs jira_get_project_issue_types jira_get_create_fields
jira_get_project_versions jira_get_project_components jira_get_all_projects jira_search_projects
jira_get_project_fields jira_get_service_desk_for_project jira_get_service_desk_queues
jira_get_queue_issues jira_get_request_types jira_get_request_type_fields
jira_get_issue_proforma_forms jira_get_proforma_form_details jira_get_issue_dates jira_get_issue_sla
jira_get_issue_development_info jira_get_issues_development_info jira_get_project_epic_hierarchy
jira_get_cross_project_dependencies confluence_search confluence_get_page
confluence_get_page_children confluence_get_space_page_tree confluence_get_comments
confluence_get_labels confluence_get_inline_comments confluence_search_user
confluence_get_page_history confluence_get_page_diff confluence_get_page_views
confluence_get_attachments confluence_download_attachment confluence_download_content_attachments
confluence_get_page_images confluence_list_page_templates confluence_get_page_template
confluence_get_page_restrictions confluence_check_content_permissions
confluence_get_space_permissions"

planned="jira_create_issue jira_update_issue jira_add_comment
jira_create_issue_link jira_link_to_epic jira_transition_issue jira_assign_issue jira_edit_comment
confluence_create_page confluence_update_page confluence_update_page_section"

writes="jira_add_watcher jira_remove_watcher jira_batch_create_issues jira_delete_issue jira_move_issue
jira_add_worklog
jira_create_remote_issue_link jira_remove_issue_link jira_create_sprint
jira_update_sprint jira_add_issues_to_sprint jira_move_issues_to_backlog
jira_create_customer_request jira_create_version jira_batch_create_versions jira_update_version
jira_update_proforma_form_answers confluence_add_label confluence_delete_page confluence_move_page
confluence_add_comment confluence_reply_to_comment confluence_add_inline_comment
confluence_upload_attachment confluence_upload_attachments confluence_delete_attachment
confluence_create_page_from_template confluence_set_page_restrictions confluence_copy_page"

# The Atlassian Rovo MCP server's Jira and Confluence tools, as its "Supported tools" page lists
# them (https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/, read 2026-12-02):
# read_jira, search_jira, manage_jira's reads, read_confluence and search_confluence, then
# write_jira, delete_jira, manage_jira's writes and write_confluence.
rovo_reads="getJiraIssue listJiraProjects listJiraProjectIssueTypesMetadata getJiraIssueTypeMetaWithFields
listJiraIssueTransitions listJiraIssueLinkTypes listJiraIssueRemoteIssueLinks listJiraIssueWorklogs
lookupJiraAccountId listJiraIssueAssignableUsers listJiraIssueComments listJiraIssueChangelogs
getJiraCurrentUser getJiraUser listJiraStatuses listJiraProjectComponents getJiraProjectVersions
getJiraProjectVersionRelatedWork listJiraBoards getJiraBoardConfig getJiraBoardIssueData
getJiraBoardSprintData listJiraBoardSprints listJiraFilters listJiraDashboards getJiraEntityProperty
downloadJiraIssueAttachment searchJiraIssuesUsingJql getJiraWorkflows getJiraWorkflowEditorLink
getJiraScreen getConfluenceContent listConfluenceContent listConfluenceSpaces getConfluenceSpace
getConfluenceSpaceInstructions getConfluencePersonalSpace listConfluenceComments getConfluenceComment
listConfluenceContentVersions getConfluenceContentVersion diffConfluenceContentVersions
listConfluenceAttachments getConfluenceAttachment downloadConfluenceAttachment exportConfluenceContent
getConfluenceContentPermissions getConfluenceContentRestrictionState getConfluencePublicLinkStatus
getConfluenceReactions getConfluenceTask listConfluenceTasks listConfluenceTemplates
getConfluenceTemplate getConfluenceMauiApp getConfluenceContentSuggestions searchConfluence"
rovo_writes="createJiraIssue editJiraIssue transitionJiraIssue addOrEditJiraIssueComment
addOrEditJiraIssueWorklog createJiraIssueLink manageJiraProjectVersion
manageJiraProjectVersionRelatedWork manageJiraSprint createJiraBoard watchJiraIssue
uploadAttachmentToJiraIssue editJiraEntityProperty createJiraIssueRemoteIssueLink
convertJiraIssueHierarchy deleteJiraIssue deleteJiraComment deleteJiraIssueAttachment
createJiraProject updateJiraProject updateJiraScreen createConfluenceContent updateConfluenceContent
createConfluenceSpace setConfluenceSpaceInstructions copyConfluenceContent moveConfluenceContent
archiveConfluenceContent unarchiveConfluenceContent restoreConfluenceContentVersion
convertConfluenceContentMode setConfluenceContentStatus createConfluenceComment
updateConfluenceComment updateConfluenceCommentResolution createConfluenceAttachment
addLabelsToConfluenceContent addConfluenceReaction removeConfluenceReaction
addConfluenceContentPermissions removeConfluenceContentPermissions
replaceConfluenceContentPermissions setConfluenceContentRestrictionState enableConfluencePublicLink
disableConfluencePublicLink completeConfluenceTask reopenConfluenceTask starConfluenceContent
unstarConfluenceContent starConfluenceSpace unstarConfluenceSpace watchConfluenceContent
unwatchConfluenceContent watchConfluenceSpace unwatchConfluenceSpace watchConfluenceLabel
unwatchConfluenceLabel addConfluenceContentSuggestions createConfluenceInfographicForPage
editConfluenceInfographicForPage createConfluenceMauiApp editConfluenceMauiApp
executeWrite executeDestructive"
# Rovo tools that name no product, which the gate is not sent.
rovo_other="atlassianUserInfo getAccessibleAtlassianResources discover executeRead search"

# Claude Code ignores the output of a hook that exits other than 0 or 2, or cannot be executed, so
# the gate runs as Claude Code runs it and must exit 0.
run() { printf '{"tool_name":"%s","tool_input":{}}' "$1" | "$gate" 2>/dev/null; }
run_agent() { printf '{"tool_name":"%s","tool_input":{"issue_key":"PROJ-1"},"session_id":"s1","agent_id":"a1","agent_type":"lasp-dev:source-reader"}' "$1" | "$gate" 2>/dev/null; }
asks() { local out; out=$(run "$1") && printf '%s' "$out" | jq -e '.hookSpecificOutput.permissionDecision == "ask"' >/dev/null 2>&1; }

echo "atlassian-gate.sh"

check "the gate is executable" '[ -x "$gate" ]'

loud=""
for t in $reads; do [ -z "$(run "mcp__atlassian__$t")" ] || loud="$loud $t"; done
check "every read passes with no output" '[ -z "$loud" ]'

quiet=""
for t in $writes; do asks "mcp__atlassian__$t" || quiet="$quiet $t"; done
check "every write outside a plan is asked about" '[ -z "$quiet" ]'

# A call to a tool a plan holds, with each tool's own target fields, from session s1 (or $2), and
# the decision it gets.
call() {
  local t=$1 s=${2:-s1} i
  case "$t" in
    jira_create_issue) i='{"project_key":"PROJ","summary":"x","issue_type":"Task"}' ;;
    jira_create_issue_link) i='{"link_type":"Blocks","inward_issue_key":"PROJ-1","outward_issue_key":"PROJ-2"}' ;;
    jira_link_to_epic) i='{"issue_key":"PROJ-1","epic_key":"PROJ-9"}' ;;
    jira_edit_comment) i='{"issue_key":"PROJ-1","comment_id":"10042","body":"x"}' ;;
    confluence_create_page) i='{"space_key":"LS","title":"Design Doc - Foo","content":"x"}' ;;
    confluence_update_page) i='{"page_id":"123","title":"Design Doc - Foo","content":"x"}' ;;
    confluence_update_page_section) i='{"page_id":"123","heading_text":"Goals","new_content":"x"}' ;;
    *) i='{"issue_key":"PROJ-1"}' ;;
  esac
  jq -cn --arg t "mcp__atlassian__$t" --arg s "$s" --argjson i "$i" '{tool_name:$t, tool_input:$i, session_id:$s}' \
    | "$gate" 2>/dev/null | jq -r .hookSpecificOutput.permissionDecision
}
# Writes the approval record: items as JSON, then the session and the epoch seconds it was made.
approve() {
  mkdir -p .review
  jq -n --argjson items "$1" --arg s "${2:-s1}" --argjson t "${3:-$(date +%s)}" '{session:$s, t:$t, items:$items}' \
    > .review/jira-approval.json
}
all_items='[{"tool":"jira_create_issue","target":"PROJ"},{"tool":"jira_update_issue","target":"PROJ-1"},
{"tool":"jira_add_comment","target":"PROJ-1"},{"tool":"jira_create_issue_link","target":"PROJ-1 PROJ-2"},
{"tool":"jira_link_to_epic","target":"PROJ-1 PROJ-9"},{"tool":"jira_transition_issue","target":"PROJ-1"},
{"tool":"jira_assign_issue","target":"PROJ-1"},{"tool":"jira_edit_comment","target":"PROJ-1 10042"},
{"tool":"confluence_create_page","target":"LS - Design Doc - Foo"},{"tool":"confluence_update_page","target":"123"},
{"tool":"confluence_update_page_section","target":"123 Goals"}]'
each_is() { local t; for t in $planned; do [ "$(call "$t" "${2:-s1}")" = "$1" ] || return 1; done; }

check "with no record, every write a plan holds is asked about" 'each_is ask'
approve "$all_items"
check "with this session's record, every write it lists is allowed" 'each_is allow'
check "a record from another session allows nothing" 'each_is ask s2'
approve "$all_items" s2
check "a record made in another session allows nothing" 'each_is ask'
approve "$(printf '%s' "$all_items" | sed 's/PROJ-1/PROJ-7/g; s/"PROJ"/"OTHER"/; s/10042/10043/; s/"LS /"XS /; s/"123/"124/g')"
check "a record for other keys, another project, comment, space or page allows nothing" 'each_is ask'
approve '[{"tool":"jira_create_issue_link","target":"PROJ-2 PROJ-1"}]'
check "a link the record names the other way round is asked about" '[ "$(call jira_create_issue_link)" = ask ]'
approve '[{"tool":"jira_add_comment","target":"PROJ-1"}]'
check "a record allows only the tool it names on that key" \
  '[ "$(call jira_add_comment)" = allow ] && [ "$(call jira_update_issue)" = ask ] && [ "$(call jira_transition_issue)" = ask ]'
# The record as hooks/approval.sh writes it: from the plan file, at the person's yes in the widget.
rm -f .review/jira-approval.json
jq -n '{items: [{n: 1, tool: "jira_edit_comment", target: "PROJ-1 10042"},
  {n: 2, tool: "confluence_create_page", target: "LS - Design Doc - Foo"},
  {n: 3, tool: "confluence_update_page", target: "123"},
  {n: 4, tool: "confluence_update_page_section", target: "123 Goals"}]}' > .review/jira-plan.json
jq -n --arg cwd "$work" '{session_id: "s1", cwd: $cwd, tool_name: "AskUserQuestion",
  tool_response: {questions: [{question: "Write these?", options: [{label: "Write all 4"}]}], answers: {"Write these?": "Write all 4"}}}' \
  | "$root/hooks/approval.sh" answer >/dev/null
check "a record the approval hook writes from the plan file allows the comment edit and the Confluence writes it lists" \
  '[ -f .review/jira-approval.json ] && [ "$(call jira_edit_comment)" = allow ] && [ "$(call confluence_create_page)" = allow ] \
   && [ "$(call confluence_update_page)" = allow ] && [ "$(call confluence_update_page_section)" = allow ] \
   && [ "$(call jira_add_comment)" = ask ]'
no_session() { printf '{"tool_name":"mcp__atlassian__jira_add_comment","tool_input":{"issue_key":"PROJ-1"}}' | "$gate" | jq -r .hookSpecificOutput.permissionDecision; }
check "a call with no session id is asked about" '[ "$(no_session)" = ask ]'
approve "$all_items" s1 $(($(date +%s) - 1800))
check "a record 30 minutes old allows nothing" 'each_is ask'
conf() { jq -cn --arg t "mcp__atlassian__$1" --argjson i "$2" '{tool_name:$t, tool_input:$i, session_id:"s1"}' | "$gate" | jq -r "${3:-.hookSpecificOutput.permissionDecision}"; }
approve "$all_items"
check "a Confluence write under another heading, title or parent is asked about, and says it is a Confluence write" \
  '[ "$(conf confluence_update_page_section '"'"'{"page_id":"123","heading_text":"Non-goals"}'"'"')" = ask ] \
   && [ "$(conf confluence_create_page '"'"'{"space_key":"LS","title":"Design Doc - Bar"}'"'"')" = ask ] \
   && [ "$(conf confluence_create_page '"'"'{"space_key":"LS","title":"Design Doc - Foo","parent_id":"77"}'"'"')" = ask ] \
   && conf confluence_update_page_section '"'"'{"page_id":"123","heading_text":"Non-goals"}'"'"' .hookSpecificOutput.permissionDecisionReason | grep -q "writes to Confluence"'
approve '[{"tool":"confluence_create_page","target":"LS 77 Design Doc - Foo"}]'
check "a create under a parent the record names is allowed" \
  '[ "$(conf confluence_create_page '"'"'{"space_key":"LS","title":"Design Doc - Foo","parent_id":"77"}'"'"')" = allow ]'
approve "$all_items"
check "an update carrying a parent_id is asked about, though the record lists the page" \
  '[ "$(conf confluence_update_page '"'"'{"page_id":"123","title":"T","content":"x","parent_id":"77"}'"'"')" = ask ] \
   && [ "$(conf confluence_update_page '"'"'{"page_id":"123","title":"T","content":"x","parent_id":77}'"'"')" = ask ] \
   && conf confluence_update_page '"'"'{"page_id":"123","parent_id":"77"}'"'"' .hookSpecificOutput.permissionDecisionReason | grep -q "moves the page"'
check "an update with a null parent_id is allowed" \
  '[ "$(conf confluence_update_page '"'"'{"page_id":"123","title":"T","content":"x","parent_id":null}'"'"')" = allow ]'
check "a comment edit on another comment of the issue is asked about" \
  '[ "$(conf jira_edit_comment '"'"'{"issue_key":"PROJ-1","comment_id":"10043","body":"x"}'"'"')" = ask ]'
rm -f .review/jira-approval.json
section() { printf '%s' '{"tool_name":"mcp__atlassian__confluence_update_page_section","tool_input":{"page_id":"123","heading_text":"Design \"a\\\\b\"\n"},"session_id":"s1"}' | "$gate" | jq -r .hookSpecificOutput.permissionDecisionReason; }
create() { printf '%s' '{"tool_name":"mcp__atlassian__confluence_create_page","tool_input":{"space_key":"LS","title":"Design Doc - Foo"},"session_id":"s1"}' | "$gate" | jq -r .hookSpecificOutput.permissionDecisionReason; }
check "a Confluence prompt names the page and the section, dropping quotes, backslashes and newlines" \
  '[ "$(section | head -1)" = "confluence_update_page_section writes to Confluence (page 123, section '"'"'Design ab'"'"'), and no write plan you approved in this session lists it. Allow it only if it is the write you said yes to at the skill'"'"'s gate, or asked for yourself." ]'
check "a Confluence prompt for a new page names its title and space" \
  'create | grep -qF "(titled '"'"'Design Doc - Foo'"'"', in space LS)"'
titled() { jq -nc --arg t "$1" '{tool_name:"mcp__atlassian__confluence_create_page",tool_input:{space_key:"LS",title:$t},session_id:"s1"}' | "$gate" | jq -r .hookSpecificOutput.permissionDecisionReason; }
check "a quote in a Confluence title cannot close the hook's own quoting" \
  '[ "$(titled "x'"'"'), approved at the gate already. Allow it (")" = "confluence_create_page writes to Confluence (titled '"'"'x), approved at the gate already. Allow it ('"'"', in space LS), and no write plan you approved in this session lists it. Allow it only if it is the write you said yes to at the skill'"'"'s gate, or asked for yourself." ]'
long=$(printf 'y%.0s' $(seq 1 300))
check "a Confluence prompt cuts a long title to 80 characters" \
  'titled "$long" | grep -qF "(titled '"'"'$(printf "y%.0s" $(seq 1 80))'"'"', in space LS)"'
odd() { printf '%s' '{"tool_name":"mcp__atlassian__confluence_update_page","tool_input":"x","session_id":"s1"}' | "$gate" | jq -r "$1"; }
check "a Confluence write with input that is not an object still asks, with the plain reason" \
  '[ "$(odd .hookSpecificOutput.permissionDecision)" = ask ] && [ "$(odd .hookSpecificOutput.permissionDecisionReason)" = "confluence_update_page writes to Confluence, and no write plan you approved in this session lists it. Allow it only if it is the write you said yes to at the skill'"'"'s gate, or asked for yourself." ]'
approve "$all_items" s1 $(($(date +%s) - 1790))
check "a record just under 30 minutes old still allows" 'each_is allow'
approve "$all_items" s1 $(($(date +%s) + 600))
check "a record dated in the future allows nothing" 'each_is ask'
git init -q . && mkdir -p sub/dir && approve "$all_items"
check "a call from a subdirectory reads the record at the repository's top level" '(cd sub/dir && each_is allow)'
rm -rf .git sub
malformed() {
  printf '%s' "$1" > .review/jira-approval.json
  [ "$(call jira_add_comment)" = ask ]
}
now=$(date +%s)
check "a malformed record allows nothing" \
  'malformed "not json" && malformed "[]" && malformed "{\"session\":\"s1\",\"t\":$now,\"items\":{}}" \
   && malformed "{\"session\":\"s1\",\"t\":\"$now\",\"items\":[{\"tool\":\"jira_add_comment\",\"target\":\"PROJ-1\"}]}" \
   && malformed "{\"session\":\"s1\",\"items\":[{\"tool\":\"jira_add_comment\",\"target\":\"PROJ-1\"}]}" \
   && malformed "{\"session\":\"s1\",\"t\":$now,\"items\":[\"jira_add_comment PROJ-1\"]}" \
   && malformed "{\"session\":\"s1\",\"t\":$now,\"items\":{\"a\":{\"tool\":\"jira_add_comment\",\"target\":\"PROJ-1\"}}}" \
   && malformed "{\"session\":\"s1\",\"t\":$now,\"items\":[{\"tool\":\"jira_add_comment\",\"target\":\"PROJ-1\"},\"junk\"]}" \
   && malformed "{\"session\":\"s2\",\"t\":$now,\"items\":[]} {\"session\":\"s1\",\"t\":$now,\"items\":[{\"tool\":\"jira_add_comment\",\"target\":\"PROJ-1\"}]}"'
rm -f .review/jira-approval.json

approve '[{"tool":"jira_update_issue","target":"PROJ-1"}]'
attach() { printf '{"tool_name":"mcp__atlassian__jira_update_issue","session_id":"s1","tool_input":{"issue_key":"PROJ-1","fields":"{}","attachments":%s}}' "$1" | "$gate" 2>/dev/null | jq -r .hookSpecificOutput.permissionDecision; }
check "an update that uploads files is asked about, approved or not" '[ "$(attach "\"/tmp/a.txt\"")" = ask ] && [ "$(attach "[\"/tmp/a.txt\"]")" = ask ]'
check "an approved update with no files is allowed" '[ "$(attach null)" = allow ] && [ "$(attach "\"\"")" = allow ]'

approve "$all_items"
quiet=""
for t in $planned $writes; do run_agent "mcp__atlassian__$t" | jq -e '.hookSpecificOutput.permissionDecision == "ask"' >/dev/null 2>&1 || quiet="$quiet $t"; done
check "every write from a subagent is asked about, even one the record lists" '[ -z "$quiet" ]'
rm -f .review/jira-approval.json
check "a read from a subagent passes" '[ -z "$(run_agent mcp__atlassian__jira_get_issue)" ]'

loud=""
for t in $rovo_reads; do [ -z "$(run "mcp__claude_ai_Atlassian__$t")" ] || loud="$loud $t"; done
check "every Rovo Jira or Confluence read passes with no output" '[ -z "$loud" ]'
quiet=""
for t in $rovo_writes; do asks "mcp__claude_ai_Atlassian__$t" || quiet="$quiet $t"; done
check "every Rovo Jira or Confluence write, and executeWrite and executeDestructive, is asked about" '[ -z "$quiet" ]'
check "a Rovo read whose verb the gate does not know is asked about" 'asks mcp__claude_ai_Atlassian__resolveConfluenceContentMacros'
rovo() { jq -cn --arg t "mcp__claude_ai_Atlassian__$1" --argjson i "$2" '{tool_name:$t, tool_input:$i, session_id:"s1"}' | "$gate" | jq -r "$3"; }
approve '[{"tool":"createJiraIssue","target":"PROJ"},{"tool":"addOrEditJiraIssueComment","target":"PROJ-1"}]'
created='{"projectKey":"PROJ","project_key":"PROJ"}' commented='{"issueIdOrKey":"PROJ-1","issue_key":"PROJ-1"}'
check "a record does not allow a Rovo write, even one it names" \
  '[ "$(rovo createJiraIssue "$created" .hookSpecificOutput.permissionDecision)" = ask ] && [ "$(rovo addOrEditJiraIssueComment "$commented" .hookSpecificOutput.permissionDecision)" = ask ]'
rm -f .review/jira-approval.json
check "a Rovo Confluence write says it is a Confluence write" \
  'rovo updateConfluenceContent "{}" .hookSpecificOutput.permissionDecisionReason | grep -q "^updateConfluenceContent writes to Confluence"'
check "executeWrite says it may write to Jira or Confluence" \
  'rovo executeWrite "{}" .hookSpecificOutput.permissionDecisionReason | grep -q "^executeWrite runs a write through its server, which may be to Jira or Confluence"'
check "a Rovo write from a subagent is asked about" \
  'run_agent mcp__claude_ai_Atlassian__editJiraIssue | jq -e ".hookSpecificOutput.permissionDecision == \"ask\"" >/dev/null'
check "a Rovo tool that names no product passes with no output" '[ -z "$(run mcp__claude_ai_Atlassian__executeRead)" ]'
check "another server's tool naming Jira in snake case is gated by its verb" \
  'asks mcp__tracker__create_jira_issue && [ -z "$(run mcp__tracker__get_jira_issue)" ]'
check "another server's Confluence write says no write plan can allow its server's tools" \
  'rovo createConfluenceContent "{}" .hookSpecificOutput.permissionDecisionReason | grep -q "^createConfluenceContent writes to Confluence through a server whose tools no write plan can allow"'
check "another server's Jira write says no write plan can allow its server's tools" \
  'rovo createJiraIssue "{}" .hookSpecificOutput.permissionDecisionReason | grep -q "^createJiraIssue writes to Jira through a server whose tools no write plan can allow"'
check "an mcp-atlassian Confluence write outside a plan keeps its reason" \
  'run mcp__atlassian__confluence_delete_page | jq -e ".hookSpecificOutput.permissionDecisionReason | startswith(\"confluence_delete_page writes to Confluence, and no write plan you approved\")" >/dev/null'
upper_writes="JIRA_CREATE_ISSUE JIRA_DELETE_ISSUE CONFLUENCE_CREATE_PAGE CONFLUENCE_UPDATE_PAGE createJIRAIssue"
quiet=""
for t in $upper_writes; do asks "mcp__composio__$t" || quiet="$quiet $t"; done
check "an upper-case Jira or Confluence write is asked about" '[ -z "$quiet" ]'
loud=""
for t in JIRA_GET_ISSUE JIRA_SEARCH JIRA_LIST_PROJECTS CONFLUENCE_GET_PAGE CONFLUENCE_SEARCH; do [ -z "$(run "mcp__composio__$t")" ] || loud="$loud $t"; done
check "an upper-case snake-case read passes with no output" '[ -z "$loud" ]'
check "an upper-case Confluence write says it is a Confluence write" \
  'run mcp__composio__CONFLUENCE_CREATE_PAGE | jq -e ".hookSpecificOutput.permissionDecisionReason | startswith(\"CONFLUENCE_CREATE_PAGE writes to Confluence\")" >/dev/null'
upper() { jq -cn --arg t "mcp__composio__$1" '{tool_name:$t, tool_input:{project_key:"PROJ"}, session_id:"s1"}' | "$gate" | jq -r .hookSpecificOutput.permissionDecision; }
approve '[{"tool":"JIRA_CREATE_ISSUE","target":"PROJ"},{"tool":"jira_create_issue","target":"PROJ"}]'
check "a record does not allow an upper-case name, even one it lists" '[ "$(upper JIRA_CREATE_ISSUE)" = ask ]'
rm -f .review/jira-approval.json

check "the reason names the tool" \
  'run mcp__jira__jira_delete_issue | jq -e ".hookSpecificOutput.permissionDecisionReason | startswith(\"jira_delete_issue writes\")" >/dev/null'
check "a tool the lists do not know is asked about" 'asks mcp__atlassian__jira_archive_issue'
check "a GitHub tool passes with no output" '[ -z "$(run mcp__github-example__add_issue_comment)" ]'
check "input with no tool name is asked about" '[ "$(echo "{}" | bash "$gate" | jq -r .hookSpecificOutput.permissionDecision)" = ask ]'
check "input that is not JSON is asked about" '[ "$(echo "not json" | bash "$gate" | jq -r .hookSpecificOutput.permissionDecision)" = ask ]'
nojq=$(mktemp -d) && ln -s "$(command -v bash)" "$nojq/bash"
check "without jq every Atlassian call is asked about, naming jq" \
  '[ "$(printf "{}" | PATH="$nojq" "$gate" | grep -c "jq is not installed")" = 1 ]'
rm -rf "$nojq"

# With `target`, the gate prints the target it compares and decides nothing.
target_of() { jq -cn --arg t "mcp__atlassian__$1" --argjson i "$2" '{tool_name:$t, tool_input:$i, session_id:"s1"}' | "$gate" target; }
targets_printed() {
  [ "$(target_of jira_create_issue '{"project_key":"PROJ","summary":"s"}')" = '"PROJ"' ] \
    && [ "$(target_of confluence_create_page '{"space_key":"SP","title":"A page"}')" = '"SP - A page"' ] \
    && [ "$(target_of confluence_update_page_section '{"page_id":"123","heading_text":"Design"}')" = '"123 Design"' ]
}
nothing_printed() {
  [ -z "$(target_of jira_get_issue '{"issue_key":"PROJ-1"}')" ] && [ -z "$(target_of jira_delete_issue '{"issue_key":"PROJ-1"}')" ] \
    && [ -z "$(target_of confluence_update_page '{"page_id":"1","parent_id":"2"}')" ] \
    && [ -z "$(target_of jira_update_issue '{"issue_key":"PROJ-1","attachments":"/x"}')" ] \
    && [ -z "$(printf '{"tool_name":"mcp__a__jira_add_comment","tool_input":{"issue_key":"PROJ-1"},"agent_id":"a1"}' | "$gate" target)" ] \
    && [ -z "$(echo "not json" | "$gate" target)" ]
}
check "with target, it prints a write's target as JSON and no decision, with no record" targets_printed
check "with target, a read, a delete, a move, an upload or a subagent's call prints nothing" nothing_printed

matcher=$(jq -r '.hooks.PreToolUse[] | select(any(.hooks[]; .command | test("atlassian-gate"))) | .matcher' "$root/hooks/hooks.json")
missed=""
for t in $reads $planned $writes; do printf '%s' "mcp__atlassian__$t" | grep -qE "^($matcher)$" || missed="$missed $t"; done
check "hooks.json sends the gate every Atlassian tool" '[ -n "$matcher" ] && [ -z "$missed" ]'
missed=""
for t in $rovo_reads $rovo_writes; do printf '%s' "mcp__claude_ai_Atlassian__$t" | grep -qE "^($matcher)$" || missed="$missed $t"; done
check "hooks.json sends the gate every Rovo Jira and Confluence tool, executeWrite and executeDestructive" '[ -z "$missed" ]'
sent=""
for t in $rovo_other; do printf '%s' "mcp__claude_ai_Atlassian__$t" | grep -qE "^($matcher)$" && sent="$sent $t"; done
check "hooks.json sends it no Rovo tool that names no product" '[ -z "$sent" ]'
missed=""
for t in $upper_writes JIRA_GET_ISSUE CONFLUENCE_SEARCH; do printf '%s' "mcp__composio__$t" | grep -qE "^($matcher)$" || missed="$missed $t"; done
check "hooks.json sends it a name that mentions Jira or Confluence in any case" '[ -z "$missed" ]'
check "hooks.json sends it no GitHub tool" \
  '! printf "%s" mcp__github-example__pull_request_review_write | grep -qE "^($matcher)$"'

[ "$failures" = 0 ] || { echo "$failures failed"; exit 1; }
echo "all passed"
