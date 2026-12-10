#!/usr/bin/env bash
# The write plan's approval record; the argument names the mode, as scripts/approval.py sets out.
# With no python3, or when the script fails, nothing is recorded and nothing is denied: a Jira or
# Confluence write the plan holds prompts, and a GitHub one falls to the person's own settings.
set -u
mode=${1:-}
command -v python3 >/dev/null 2>&1 || exit 0
out=$(python3 "$(dirname "$0")/../scripts/approval.py" "$mode" 2>/dev/null) || exit 0
[ -n "$out" ] && printf '%s\n' "$out"
exit 0
