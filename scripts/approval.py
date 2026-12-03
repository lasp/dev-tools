#!/usr/bin/env python3
"""Write a write plan's approval record from the person's answer at its gate, and refuse any other writer.

    approval.py answer    PostToolUse on AskUserQuestion
    approval.py prompt    UserPromptSubmit
    approval.py created   PostToolUse on jira_create_issue and issue_write
    approval.py guard     PreToolUse on Bash, Write, Edit, MultiEdit, NotebookEdit and AskUserQuestion

A skill that shows a write plan writes its items to `.review/jira-plan.json` or
`.review/github-plan.json` at the repository's top level, then asks the gate. `answer`, from the
widget's answer, and `prompt`, from a typed reply, turn the person's yes into
`.review/jira-approval.json` or `.review/github-approval.json`, which hooks/atlassian-gate.sh and
hooks/issue-gate.sh read, so the model never writes the record; any other answer to the gate removes
the record and every pending plan. `created` puts a create's key or number in place of `new:<slug>`.
`guard` denies any other write of a record, and an AskUserQuestion call carrying `answers`, which
would read as the person's. docs/contracts.md, "The write plan file", "The Jira approval record" and
"The GitHub approval record", owns the files, the labels and when a yes counts.

`answer`, `prompt` and `created` ignore a subagent's payload. On recording, the hook's systemMessage
and additionalContext list the items approved. Every failure to read a payload, a plan or a record
writes nothing and exits 0; a defect in the script raises, and hooks/approval.sh then passes nothing
on.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from controlled_gate import paths_named, segments  # noqa: E402

TTL = 1800
KINDS = {
    "jira": {"jira_create_issue", "jira_update_issue", "jira_add_comment", "jira_create_issue_link",
             "jira_link_to_epic", "jira_transition_issue", "jira_assign_issue", "jira_edit_comment",
             "confluence_create_page", "confluence_update_page", "confluence_update_page_section"},
    "github": {"issue_write", "add_issue_comment"},
}
RECORDS = {f"{kind}-approval.json" for kind in KINDS}
RECOMMENDED = re.compile(r"\s*\(recommended\)\s*$", re.IGNORECASE)
LABEL = re.compile(r"^(?:write all (\d+)|publish (\d+) to \S.*)$", re.IGNORECASE)
BARE = re.compile(r"^write all\.?$", re.IGNORECASE)
PASTE = "paste it instead"
TOP = "$(git rev-parse --show-toplevel)"
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
NO_PLAN = "no plan file: these writes will prompt"
DENY = ("{path} is the approval record, which only the approval hook writes, from the person's answer "
        "at the write plan's gate. Do not write it any other way. Write the plan file, show the plan "
        "and ask its gate again, or let each write prompt.")


class Bad(Exception):
    """A payload, plan or record that is not in its contract's shape."""


def top_level(cwd):
    out = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else cwd


def review(top, name):
    return os.path.join(top, ".review", name)


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def write_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".approval.")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def unrecommended(text):
    return RECOMMENDED.sub("", text.strip()).strip()


def label_count(text):
    """For a yes label, its count, or 0 for a bare `Write all`; None for anything else."""
    text = unrecommended(text)
    m = LABEL.match(text)
    if m:
        return int(m.group(1) or m.group(2))
    return 0 if BARE.match(text) else None


def load_plan(path):
    """The plan file's `with` label and items. Raises Bad when it is stale or not in shape."""
    age = time.time() - os.stat(path).st_mtime
    if not 0 <= age < TTL:
        raise Bad("the plan file is older than 30 minutes")
    with open(path) as f:
        plan = json.load(f)
    kind = os.path.basename(path).split("-")[0]
    if not isinstance(plan, dict) or set(plan) - {"with", "items"}:
        raise Bad("the plan file is not an object of with and items")
    label = plan.get("with")
    if label is not None and not (isinstance(label, str) and label.strip()):
        raise Bad("the plan's with is not a label")
    items = plan.get("items")
    if not isinstance(items, list) or not items:
        raise Bad("the plan has no items")
    numbers = set()
    for item in items:
        if not isinstance(item, dict) or set(item) - {"n", "tool", "target", "slug", "summary"}:
            raise Bad("an item is not an object of n, tool, target, slug and summary")
        n = item.get("n")
        if type(n) is not int or n < 1 or n in numbers:
            raise Bad("an item's n is not a number of its own")
        numbers.add(n)
        if not isinstance(item.get("tool"), str) or item["tool"] not in KINDS[kind]:
            raise Bad(f"an item's tool is not one a {kind} plan holds")
        if not isinstance(item.get("target"), str) or not item["target"]:
            raise Bad("an item has no target")
        if "slug" in item and not (isinstance(item["slug"], str) and SLUG.match(item["slug"])):
            raise Bad("an item's slug is not a slug")
        if "summary" in item and not (isinstance(item["summary"], str) and item["summary"]):
            raise Bad("an item's summary is not text")
    return (label.strip() if label else None), items


def pending(top):
    """The plan files present at the repository's top level."""
    return [p for p in (review(top, f"{kind}-plan.json") for kind in KINDS) if os.path.isfile(p)]


def clear(top, plans):
    for plan in plans:
        remove(plan)
        remove(review(top, os.path.basename(plan).replace("-plan.json", "-approval.json")))


def notice(event, text, shown=False):
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    if shown:
        out["systemMessage"] = text
    print(json.dumps(out))


def record(top, plan, items, count, session, event):
    """Write the record from the plan's items, when the yes's count matches them; otherwise clear the plan."""
    try:
        if count and count != len(items):
            raise Bad(f"the yes names {count} writes and the plan holds {len(items)}")
        kept = [{k: v for k, v in item.items() if k != "n"} for item in items]
        write_json(plan.replace("-plan.json", "-approval.json"), {"session": session, "t": int(time.time()), "items": kept})
    except (Bad, OSError) as e:
        clear(top, [plan])
        return notice(event, f"not recorded: {e}; these writes will prompt")
    remove(plan)
    lines = "\n".join(f"{item['tool']} {item['target']}" for item in items)
    notice(event, f"Approved {len(items)} writes:\n{lines}", shown=True)


def payload(text):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise Bad("the payload is not an object")
    cwd = data.get("cwd") or os.getcwd()
    if not isinstance(cwd, str):
        raise Bad("the payload's cwd is not text")
    return data, cwd


def questions_of(data):
    response = data.get("tool_response")
    raw = response.get("questions") if isinstance(response, dict) else None
    if raw is None:
        inp = data.get("tool_input")
        raw = inp.get("questions") if isinstance(inp, dict) else None
    if isinstance(raw, str):
        raw = json.loads(raw)
    if not isinstance(raw, list) or not all(isinstance(q, dict) and isinstance(q.get("question"), str) for q in raw):
        raise Bad("the questions are not a list of questions")
    return raw


def answer(data, cwd):
    questions = questions_of(data)
    response = data.get("tool_response")
    answers = response.get("answers") if isinstance(response, dict) else None
    answers = answers if isinstance(answers, dict) else {}

    def labels(q):
        opts = q.get("options")
        return [o.get("label") for o in opts if isinstance(o, dict) and isinstance(o.get("label"), str)] \
            if isinstance(opts, list) else []

    given = {q["question"]: answers.get(q["question"]) for q in questions}
    given = {k: v for k, v in given.items() if isinstance(v, str)}
    gates = [q["question"] for q in questions
             if any(LABEL.match(unrecommended(label)) for label in labels(q))
             or (q["question"] in given and label_count(given[q["question"]]) is not None)]
    if not gates:
        return
    top = top_level(cwd)
    plans = pending(top)
    counts = [label_count(given[g]) if g in given else None for g in gates]
    pasted = any(unrecommended(v).lower() == PASTE for v in given.values())
    session = data.get("session_id")
    if any(c is None for c in counts) or pasted or len({c for c in counts if c}) > 1 \
            or not isinstance(session, str) or not session:
        return clear(top, plans)
    if len(plans) != 1:
        clear(top, plans)
        return notice("PostToolUse", NO_PLAN if not plans else "not recorded: two plans are pending; these writes will prompt")
    try:
        label, items = load_plan(plans[0])
    except (Bad, OSError, ValueError) as e:
        clear(top, plans)
        return notice("PostToolUse", f"not recorded: {e}; these writes will prompt")
    others = [unrecommended(v).lower() for k, v in given.items() if k not in gates]
    if label and label.lower() not in others:
        clear(top, plans)
        return notice("PostToolUse", f"not recorded: the plan's yes counts only with {label}; these writes will prompt")
    record(top, plans[0], items, max(counts), session, "PostToolUse")


def prompt(data, cwd):
    text = data.get("prompt")
    top = top_level(cwd)
    plans = pending(top)
    if not plans:
        return
    session = data.get("session_id")
    if not isinstance(text, str) or not isinstance(session, str) or not session or len(plans) != 1:
        return clear(top, plans)
    try:
        label, items = load_plan(plans[0])
    except (Bad, OSError, ValueError):
        return clear(top, plans)
    rest = text.strip()
    if label:
        if not rest.lower().startswith(label.lower()):
            return clear(top, plans)
        rest = rest[len(label):].lstrip(" .,;:!-\t\n")
    count = label_count(rest.rstrip("."))
    if count is None:
        return clear(top, plans)
    record(top, plans[0], items, count, session, "UserPromptSubmit")


def response_text(response):
    if isinstance(response, list) and len(response) == 1 and isinstance(response[0], dict) \
            and response[0].get("type") == "text":
        response = response[0].get("text")
    if not isinstance(response, str):
        raise Bad("the result is not text")
    return json.loads(response)


def created(data, cwd):
    op = str(data.get("tool_name") or "").rsplit("__", 1)[-1]
    inp, session = data.get("tool_input"), data.get("session_id")
    if not isinstance(inp, dict) or not isinstance(session, str) or not session:
        raise Bad("the input or session cannot be read")
    if op == "jira_create_issue":
        result = response_text(data.get("tool_response"))
        summary, project = inp.get("summary"), inp.get("project_key")
        issue = result.get("issue") if isinstance(result, dict) else None
        key = issue.get("key") if isinstance(issue, dict) else None
        if not (isinstance(summary, str) and isinstance(project, str) and isinstance(key, str)
                and re.fullmatch(re.escape(project) + r"-\d+", key)):
            raise Bad("the create's summary or key cannot be read")
        wanted = {"tool": op, "target": project, "summary": summary}
    elif op == "issue_write" and inp.get("method") == "create":
        result = response_text(data.get("tool_response"))
        url = result.get("url") if isinstance(result, dict) else None
        m = re.search(r"/issues/(\d+)$", url) if isinstance(url, str) else None
        if not (m and all(isinstance(inp.get(k), str) for k in ("owner", "repo", "title"))):
            raise Bad("the create's title or number cannot be read")
        key, wanted = m.group(1), {"tool": op, "target": f"{inp['owner']}/{inp['repo']} {inp['title']}"}
    else:
        return
    path = review(top_level(cwd), ("jira" if op == "jira_create_issue" else "github") + "-approval.json")
    with open(path) as f:
        rec = json.load(f)
    if not (isinstance(rec, dict) and rec.get("session") == session
            and type(rec.get("t")) in (int, float) and 0 <= time.time() - rec["t"] < TTL
            and isinstance(rec.get("items"), list) and all(isinstance(i, dict) for i in rec["items"])):
        raise Bad("the record is not this session's")
    hits = [item for item in rec["items"] if all(item.get(k) == v for k, v in wanted.items())]
    if len(hits) != 1 or not isinstance(hits[0].get("slug"), str):
        raise Bad("no one create item matches")
    token = re.compile(r"(?<![^\s#])new:" + re.escape(hits[0]["slug"]) + r"(?!\S)")
    for item in rec["items"]:
        if isinstance(item.get("target"), str):
            item["target"] = token.sub(key, item["target"])
    write_json(path, rec)


def is_record(path):
    for p in (path, os.path.realpath(path)):
        parts = [part.lower() for part in os.path.normpath(p).split(os.sep)]
        if len(parts) >= 2 and parts[-2] == ".review" and parts[-1] in RECORDS:
            return True
    return False


def removal(command, cwd):
    """Whether the whole command is `rm -f` of approval records and nothing else."""
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if words[:2] != ["rm", "-f"] or len(words) < 3 or re.search(r"[;&|<>`\n]", command.replace(TOP, "")):
        return False
    top = top_level(cwd)
    for word in words[2:]:
        if word.startswith(TOP + "/"):
            word = top + word[len(TOP):]
        if re.search(r"[$`*?\[{]", word):
            return False
        path = os.path.normpath(os.path.join(cwd, word))
        if os.path.dirname(path) != os.path.join(top, ".review") or os.path.basename(path) not in RECORDS:
            return False
    return True


def named_records(command, cwd):
    parts = segments(command)
    if parts is None:
        return [p for p in paths_named(command, cwd) if is_record(p)]
    found = []
    for words, redirects, _ in parts:
        found += [p for w in words + [t for _, t in redirects] for p in paths_named(w, cwd) if is_record(p)]
        if words[:1] == ["cd"] and len(words) == 2 and "$" not in words[1]:
            cwd = os.path.join(cwd, os.path.expanduser(words[1]))
    return found


def guard(data, cwd):
    tool, inp = data.get("tool_name"), data.get("tool_input")
    if not isinstance(inp, dict):
        return
    if tool == "AskUserQuestion":
        if inp.get("answers"):
            return deny("An AskUserQuestion call carrying answers reads as the person's answer, and only the "
                        "person answers a question. Ask it again without answers.")
        return
    if tool == "Bash":
        command = inp.get("command")
        if not isinstance(command, str) or removal(command, cwd):
            return
        hits = named_records(command, cwd)
    else:
        target = inp.get("file_path") or inp.get("notebook_path")
        hits = [os.path.join(cwd, target)] if isinstance(target, str) and target and is_record(os.path.join(cwd, target)) else []
    if hits:
        deny(DENY.format(path=os.path.join(".review", os.path.basename(hits[0]).lower())))


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


MODES = {"answer": answer, "prompt": prompt, "created": created, "guard": guard}


def main(argv):
    if len(argv) != 2 or argv[1] not in MODES:
        print("usage: approval.py " + "|".join(MODES), file=sys.stderr)
        return 2
    try:
        data, cwd = payload(sys.stdin.read())
        if argv[1] != "guard" and data.get("agent_id"):
            return 0
        MODES[argv[1]](data, cwd)
    except (Bad, OSError, ValueError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
