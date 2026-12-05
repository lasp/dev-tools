#!/usr/bin/env python3
"""Write a write plan's approval record from the person's answer at its gate, and refuse any other writer.

    approval.py plan <jira|github> [--with LABEL]    the skill, with the plan's items on stdin
    approval.py answer    PostToolUse on AskUserQuestion
    approval.py prompt    UserPromptSubmit
    approval.py spend     PostToolUse on every write the gates allow from a record
    approval.py guard     PreToolUse on Bash, Write, Edit, MultiEdit, NotebookEdit and AskUserQuestion

A skill that shows a write plan runs `plan`, which checks the items' shape, the same check a plan
file is read with, and writes `.review/jira-plan.json` or `.review/github-plan.json` at the
repository's top level, or names each line out of shape, writes nothing and exits 1; the skill
then asks the gate. `answer`, from the
widget's answer, and `prompt`, from a typed reply, turn the person's yes into
`.review/jira-approval.json` or `.review/github-approval.json`, which hooks/atlassian-gate.sh and
hooks/issue-gate.sh read, so the model never writes the record; any other answer to the gate removes
the record and every pending plan. `spend`, after a call ran, removes the one item it used, the
first that matches its tool and the target its gate computes (hooks/atlassian-gate.sh or
hooks/issue-gate.sh, run with `target`), a Jira create preferring the item with its summary, and
removes the record with its last item; a create whose result gives its key or number also puts it in
place of `new:<slug>` in each target that is not a create's or a Confluence one. A call whose result
is not JSON, or is an object carrying `error`, spends nothing. Every change to a plan or record holds
an exclusive lock on `.review/`. `guard` denies any other write of a record that names `.review/`,
its removal included, any such write of a plan file but `plan`'s, naming the command, and an
AskUserQuestion call carrying `answers`, which would read as the person's.
docs/contracts.md, "The write plan file", "The Jira approval record" and "The GitHub approval
record", owns the files, the labels and when a yes counts.

`answer`, `prompt` and `spend` ignore a subagent's payload. On recording, the hook's systemMessage
and additionalContext list the items approved. Every failure to read a payload, a plan or a record
writes nothing and exits 0; a defect in the script raises, and hooks/approval.sh then passes nothing
on.
"""
import argparse
import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from controlled_gate import paths_named, segments  # noqa: E402
from secret_scan import prepare  # noqa: E402

TTL = 1800
HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")
GATES = {"jira": "atlassian-gate.sh", "github": "issue-gate.sh"}
KINDS = {
    "jira": {"jira_create_issue", "jira_update_issue", "jira_add_comment", "jira_create_issue_link",
             "jira_link_to_epic", "jira_transition_issue", "jira_assign_issue", "jira_edit_comment",
             "confluence_create_page", "confluence_update_page", "confluence_update_page_section"},
    "github": {"issue_write", "add_issue_comment"},
}
RECORDS = {f"{kind}-approval.json" for kind in KINDS}
PLANS = {f"{kind}-plan.json" for kind in KINDS}
INTERPRETER = re.compile(r"^(?:bash|sh|zsh|dash|ksh|python[\d.]*|node|perl|ruby)$")
RUNS_CODE = re.compile(r"\b(?:bash|sh|zsh|dash|ksh|python[\d.]*|node|perl|ruby|eval|source)\b|(?<!\S)\.(?!\S)")
READERS = {"cat", "head", "tail", "wc", "ls", "stat", "test", "[", "grep", "jq", "diff", "file"}
RECOMMENDED = re.compile(r"\s*\(recommended\)\s*$", re.IGNORECASE)
LABEL = re.compile(r"^(?:write all (\d+)|publish (\d+) to \S.*)$", re.IGNORECASE)
BARE = re.compile(r"^write all\.?$", re.IGNORECASE)
PASTE = "paste it instead"
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
NO_PLAN = "no plan file: these writes will prompt"
DENY = ("{path} is the approval record, which only the approval hook writes, from the person's answer "
        "at the write plan's gate. Do not write it any other way. Write the plan file, show the plan "
        "and ask its gate again, or let each write prompt.")
INPUT = ("one item per line on stdin, `<tool> <target>`, the tool without its server prefix and the target "
         "as the call will send it; after a create, a line `slug=<slug>`, and after a Jira create also "
         "`summary=<its summary>`")
PLAN_DENY = ("{path} is the write plan file, which only its command writes, checking its shape: "
             'python3 "' + os.path.abspath(__file__) + '" plan {kind} [--with "<label>"], with ' + INPUT +
             ". Reading the file is allowed.")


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


KEY = r"(?:[A-Z][A-Z0-9_]*-\d+|new:[A-Za-z0-9][A-Za-z0-9._-]*)"
REPO = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
ISSUE = rf"{REPO}#(?:\d+|new:[A-Za-z0-9][A-Za-z0-9._-]*)"
FORMS = {
    "jira_create_issue": (r"[A-Z][A-Z0-9_]*", "<project_key>"),
    "jira_update_issue": (KEY, "<issue_key>"),
    "jira_add_comment": (KEY, "<issue_key>"),
    "jira_transition_issue": (KEY, "<issue_key>"),
    "jira_assign_issue": (KEY, "<issue_key>"),
    "jira_create_issue_link": (rf"{KEY} {KEY}", "<inward_issue_key> <outward_issue_key>"),
    "jira_link_to_epic": (rf"{KEY} {KEY}", "<issue_key> <epic_key>"),
    "jira_edit_comment": (rf"{KEY} \d+", "<issue_key> <comment_id>"),
    "confluence_create_page": (r"\S+ (?:\d+|-) \S.*", "<space_key> <parent_id> <title>, - for no parent_id"),
    "confluence_update_page": (r"\d+", "<page_id>"),
    "confluence_update_page_section": (r"\d+ \S.*", "<page_id> <heading_text>"),
    "issue_write": (rf"{REPO} \S.*|{ISSUE}", "<owner>/<repo> <title> for a create, <owner>/<repo>#<n> for an update"),
    "add_issue_comment": (ISSUE, "<owner>/<repo>#<n>"),
}
REFERENCE = re.compile(r"(?<![^\s#])new:([A-Za-z0-9][A-Za-z0-9._-]*)(?!\S)")


def creates(item):
    """Whether an item creates a ticket or issue that other items may name as `new:<slug>`."""
    return item["tool"] == "jira_create_issue" or (item["tool"] == "issue_write" and not re.fullmatch(ISSUE, item["target"]))


def problems(kind, plan, where=None):
    """Each way a plan is not in its contract's shape, the i-th item named `where[i - 1]`, or `item <i>`."""
    if not isinstance(plan, dict) or set(plan) - {"with", "items"}:
        return ["the plan file is not an object of with and items"]
    found = []
    label = plan.get("with")
    if label is not None and not (isinstance(label, str) and label.strip()):
        found.append("the plan's with is not a label")
    items = plan.get("items")
    if not isinstance(items, list) or not items:
        return found + ["the plan has no items"]
    numbers, slugs = set(), {}
    for i, item in enumerate(items, 1):
        name = where[i - 1] if where else f"item {i}"
        if not isinstance(item, dict) or set(item) - {"n", "tool", "target", "slug", "summary"}:
            found.append(f"{name}: an item is an object of n, tool, target, slug and summary only")
            continue
        n, tool, target = item.get("n"), item.get("tool"), item.get("target")
        if type(n) is not int or n < 1 or n in numbers:
            found.append(f"{name}: its n is not a number of its own from 1")
        numbers.add(n)
        if not isinstance(tool, str) or tool not in KINDS[kind]:
            found.append(f"{name}: {tool!r} is not a tool a {kind} plan holds: {', '.join(sorted(KINDS[kind]))}")
            continue
        form, says = FORMS[tool]
        if not isinstance(target, str) or not re.fullmatch(form, target):
            found.append(f"{name}: {tool}'s target is {says}, not {target!r}")
            continue
        create = creates(item)
        for ref in [] if create or tool.startswith("confluence_") else REFERENCE.findall(target):
            if ref not in slugs:
                found.append(f"{name}: new:{ref} names no create before it in the plan")
        if "slug" in item:
            if not create:
                found.append(f"{name}: only a create carries a slug")
            elif not (isinstance(item["slug"], str) and SLUG.match(item["slug"])):
                found.append(f"{name}: its slug is letters, digits, ., _ and - only")
            elif item["slug"] in slugs:
                found.append(f"{name}: slug {item['slug']} is another create's")
            else:
                slugs[item["slug"]] = n
        elif create:
            found.append(f"{name}: a create carries a slug")
        if "summary" in item and tool != "jira_create_issue":
            found.append(f"{name}: only a Jira create carries a summary")
        elif tool == "jira_create_issue" and not (isinstance(item.get("summary"), str) and item["summary"]):
            found.append(f"{name}: a Jira create carries its summary")
    return found


def load_plan(path):
    """The plan file's `with` label and items. Raises Bad when it is stale or not in shape."""
    age = time.time() - os.stat(path).st_mtime
    if not 0 <= age < TTL:
        raise Bad("the plan file is older than 30 minutes")
    with open(path) as f:
        plan = json.load(f)
    found = problems(os.path.basename(path).split("-")[0], plan)
    if found:
        raise Bad(found[0])
    label = plan.get("with")
    return (label.strip() if label else None), plan["items"]


def pending(top):
    """The plan files present at the repository's top level."""
    return [p for p in (review(top, f"{kind}-plan.json") for kind in KINDS) if os.path.isfile(p)]


@contextlib.contextmanager
def locked(top):
    """Hold the exclusive lock on the repository's `.review/` that every change to a plan or record takes."""
    fd = os.open(os.path.join(top, ".review"), os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def clear(top, plans):
    if not plans:
        return
    with locked(top):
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
        with locked(top):
            write_json(plan.replace("-plan.json", "-approval.json"), {"session": session, "t": int(time.time()), "items": kept})
            remove(plan)
    except (Bad, OSError) as e:
        clear(top, [plan])
        return notice(event, f"not recorded: {e}; these writes will prompt")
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


def result_of(response):
    """The value a call that ran returned, from any shape a PostToolUse `tool_response` takes for an MCP tool:
    a list of one text block, JSON text or an object, each of which may wrap the value as mcp-atlassian does,
    `{"result": "<JSON text>"}`. Raises Bad for a call that failed: text that is not JSON, or an object
    carrying `error`, outside the wrapper or inside it."""
    if isinstance(response, list):
        if not (len(response) == 1 and isinstance(response[0], dict) and response[0].get("type") == "text"):
            raise Bad("the result is not one text block")
        response = response[0].get("text")
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except ValueError:
            raise Bad("the call failed") from None
    if not isinstance(response, (dict, list)):
        raise Bad("the result is not JSON")
    if isinstance(response, dict) and "result" in response and "error" not in response:
        response = response["result"]
        if isinstance(response, str):
            with contextlib.suppress(ValueError):
                response = json.loads(response)
    if isinstance(response, dict) and "error" in response:
        raise Bad("the call failed")
    return response


def gate_target(kind, data):
    """The call's target as its gate computes it, or None for a call the gate never allows."""
    out = subprocess.run(["bash", os.path.join(HOOKS, GATES[kind]), "target"], input=json.dumps(data),
                         capture_output=True, text=True)
    target = json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None
    if target is not None and not isinstance(target, str):
        raise Bad("the gate's target is not text")
    return target


def created_key(op, inp, result):
    """The key or number a create's result gives, checked against its input; None for any other call, and for
    a create whose result does not give one."""
    if op == "jira_create_issue":
        issue = result.get("issue") if isinstance(result, dict) else None
        key = issue.get("key") if isinstance(issue, dict) else None
        project = inp.get("project_key")
        ok = isinstance(key, str) and isinstance(project, str) and re.fullmatch(re.escape(project) + r"-\d+", key)
        return key if ok else None
    if op == "issue_write" and inp.get("method") == "create":
        issue = result.get("issue", result) if isinstance(result, dict) else None
        url = issue.get("url") if isinstance(issue, dict) else None
        m = re.search(r"/issues/(\d+)$", url) if isinstance(url, str) else None
        return m.group(1) if m else None
    return None


def spend(data, cwd):
    """Remove from the record the item a call that ran used, and put a create's key in place of its slug."""
    op = str(data.get("tool_name") or "").rsplit("__", 1)[-1]
    kind = next((k for k, tools in KINDS.items() if op in tools), None)
    inp, session = data.get("tool_input"), data.get("session_id")
    if kind is None:
        return
    if not isinstance(inp, dict) or not isinstance(session, str) or not session:
        raise Bad("the input or session cannot be read")
    key = created_key(op, inp, result_of(data.get("tool_response")))
    target = gate_target(kind, data)
    if target is None:
        return
    top = top_level(cwd)
    path = review(top, f"{kind}-approval.json")
    with locked(top):
        with open(path) as f:
            rec = json.load(f)
        if not (isinstance(rec, dict) and rec.get("session") == session
                and type(rec.get("t")) in (int, float) and 0 <= time.time() - rec["t"] < TTL
                and isinstance(rec.get("items"), list) and all(isinstance(i, dict) for i in rec["items"])):
            raise Bad("the record is not this session's")
        hits = [i for i, item in enumerate(rec["items"]) if item.get("tool") == op and item.get("target") == target]
        named = [i for i in hits if rec["items"][i].get("summary") == inp.get("summary")] \
            if op == "jira_create_issue" else hits
        if not hits:
            return
        item = rec["items"].pop((named or hits)[0])
        if key and len(named) == 1 and isinstance(item.get("slug"), str):
            token = re.compile(r"(?<![^\s#])new:" + re.escape(item["slug"]) + r"(?!\S)")
            for other in rec["items"]:
                if (isinstance(other.get("target"), str) and isinstance(other.get("tool"), str)
                        and not creates(other) and not other["tool"].startswith("confluence_")):
                    other["target"] = token.sub(key, other["target"])
        if rec["items"]:
            write_json(path, rec)
        else:
            os.remove(path)


def is_named(path, names):
    for p in (path, os.path.realpath(path)):
        parts = [part.lower() for part in os.path.normpath(p).split(os.sep)]
        if len(parts) >= 2 and parts[-2] == ".review" and parts[-1] in names:
            return True
    return False


def in_review(path):
    """Whether a path is `.review/` or lies inside it."""
    return any(".review" in [part.lower() for part in os.path.normpath(p).split(os.sep)]
               for p in (path, os.path.realpath(path)))


def runs_code(command, parts, cwd):
    """Whether a heredoc body may run as code: the command line outside the bodies names a shell, an
    interpreter, `eval`, `source` or `.` anywhere, unless it is one interpreter whose first argument,
    with no option before it, is a script that exists, as the plan command is."""
    if not RUNS_CODE.search(command):
        return False
    if len(parts) != 1:
        return True
    words, redirects, _ = parts[0]
    script = words[1] if len(words) > 1 and not words[1].startswith("-") else None
    return not (INTERPRETER.match(os.path.basename(words[0])) and script
                and os.path.isfile(os.path.join(cwd, os.path.expanduser(script)))
                and not any(RUNS_CODE.search(w) for w in words[2:])
                and not any(RUNS_CODE.search(t) for _, t in redirects))


def unsplit(text, cwd):
    return [p for p in paths_named(text, cwd) if is_named(p, RECORDS | PLANS)]


def guarded(command, cwd):
    """The paths a command names whose basename is a record's or a plan file's, in a simple command
    that also names `.review/` or runs in it after `cd` or `pushd`, other than to read them: an
    argument to a command in READERS that is not in a pipeline into `xargs`, or a `<` redirect.
    Heredoc bodies are dropped as text, unless the command line may run them as code (`runs_code`):
    then each body is checked as a command and for the records and plan files it names in
    `.review/`, since a body an interpreter runs may not split as shell. A command that cannot be
    split is matched on the records and plan files it names in `.review/`, its heredoc bodies
    included when it names a shell, an interpreter, `eval`, `source` or `.`."""
    bodies = []
    command = prepare(command, bodies=bodies)
    parts = segments(command)
    if parts is None:
        return unsplit("\n".join([command] + bodies) if RUNS_CODE.search(command) else command, cwd)
    found = [p for body in bodies for p in unsplit(body, cwd) + guarded(body, cwd)] if runs_code(command, parts, cwd) else []
    for words, redirects, xargs in parts:
        reader = words[:1] and words[0] in READERS and not xargs
        named = [(p, reader) for w in words for p in paths_named(w, cwd)]
        named += [(p, op == "<") for op, t in redirects for p in paths_named(t, cwd)]
        if in_review(cwd) or any(in_review(p) for p, _ in named):
            found += [p for p, read in named if not read and os.path.basename(p).lower() in RECORDS | PLANS]
        if words[:1] in (["cd"], ["pushd"]) and len(words) == 2 and "$" not in words[1]:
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
        if not isinstance(command, str):
            return
        if "\x00" in command:
            return deny("A command holding a NUL byte cannot be checked; run it without one.")
        hits = guarded(command, cwd)
    else:
        target = inp.get("file_path") or inp.get("notebook_path")
        path = os.path.join(cwd, target) if isinstance(target, str) and target else None
        hits = [path] if path and is_named(path, RECORDS | PLANS) else []
    if hits:
        name = os.path.basename(hits[0]).lower()
        if name in PLANS:
            return deny(PLAN_DENY.format(path=os.path.join(".review", name), kind=name.split("-")[0]))
        deny(DENY.format(path=os.path.join(".review", name)))


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def parse_items(text):
    """`plan`'s input as items, each item's line, and each line out of form."""
    items, where, found = [], [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        key, eq, value = line.partition("=")
        if eq and key in ("slug", "summary"):
            if not items:
                found.append(f"line {number}: {key}= goes on the line after the create it belongs to")
            elif key in items[-1]:
                found.append(f"line {number}: the item on {where[-1]} already has a {key}")
            else:
                items[-1][key] = value.strip()
            continue
        tool, _, target = line.partition(" ")
        items.append({"n": len(items) + 1, "tool": tool, "target": target.strip()})
        where.append(f"line {number}")
    return items, where, found


def plan(argv):
    """Write the plan file from `<tool> <target>` lines on stdin, or name each line out of shape and write nothing."""
    parser = argparse.ArgumentParser(prog="approval.py plan", description="Write the write plan file: " + INPUT + ".")
    parser.add_argument("kind", choices=sorted(KINDS))
    parser.add_argument("--with", dest="label", metavar="LABEL",
                        help="an option label the yes counts only beside, such as \"Looks right\"")
    args = parser.parse_args(argv)
    items, where, found = parse_items(sys.stdin.read())
    data = {"items": items} if args.label is None else {"with": args.label, "items": items}
    found += problems(args.kind, data, where)
    if found:
        print("The plan file was not written:\n" + "\n".join(found) + f"\nThe input is {INPUT}. "
              "Correct those lines and run the command again.", file=sys.stderr)
        return 1
    top = top_level(os.getcwd())
    path = review(top, f"{args.kind}-plan.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with locked(top):
        write_json(path, data)
    n = len(items)
    yes = f"Publish {n} to <page title>" if all(i["tool"].startswith("confluence_") for i in items) else f"Write all {n}"
    beside = f", counted only beside {args.label.strip()} answered in the same widget or opening the reply" \
        if args.label else ""
    print(f"Wrote {path}, {n} item{'s' if n > 1 else ''}:")
    print("\n".join(f"{i['n']}. {i['tool']} {i['target']}" for i in items))
    print(f"The yes is {yes}, worded exactly so{beside}.")
    print("Show this plan now, ask its gate with that yes among the options, and end the turn: write nothing "
          "until the person answers the gate. A standing answer, such as taking every recommended answer, "
          "is not this yes.")
    return 0


MODES = {"answer": answer, "prompt": prompt, "spend": spend, "guard": guard}


def main(argv):
    if argv[1:2] == ["plan"]:
        return plan(argv[2:])
    if len(argv) != 2 or argv[1] not in MODES:
        print("usage: approval.py plan <jira|github> [--with LABEL] | " + "|".join(MODES), file=sys.stderr)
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
