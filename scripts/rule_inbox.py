#!/usr/bin/env python3
"""Carry a reviewer's comment from a review thread to the standard's inbox, with no model calls.

The rule spotter (`agents/rule-spotter.md`) reads one review thread, or one review's summary, as it
is posted and names the statements in it a team could keep as a rule, in the reviewer's own words.
This script does everything around that judgment, so it can run in a GitHub Action on review
events (`standards/templates/rule-spotter.yml`) and be tested without one. The forms it reads and
writes are `docs/contracts.md`'s "The spotter's candidates", "The spotter comment" and "The
standards inbox". Subcommands:

- `event --event <file> --threads <file> --out <file>`: from a GitHub event payload
  (`pull_request_review_comment` or `pull_request_review`) and the pull request's review threads as
  GraphQL returns them, writes the comment list (`docs/contracts.md`, "The comment list") of the
  thread the event's comment is in, or of the review's summary alone, for the spotter to read.
  Prints `wrote <path>: <n> comments` or `skipped · <why>` for an event with nothing a person
  wrote.
- `check --spotter <file> --comments <file>`: holds the spotter's candidates to their form and
  to the comment list they came from: each quote found in its comment's own words, 1 to 40 words,
  a person's words (authorship `human`), never a bot's or an agent's. Prints `ok · <n>
  candidates` or one `refused · <where> · <why>` line per fault and exits 1.
- `comment --spotter <file> --window-days <n> [--existing <file>] [--opt-out <file>] [--mark
  <id>=<mark>]...`: prints the spotter comment's body: the existing one with any new candidate
  appended and every mark applied, ticked boxes kept. A candidate whose author is in the opt-out
  file, one login per line, is left out. A mark is `reworded:<login>:<words>` or
  `dropped:<login>`. Prints nothing, exit 0, when there is no candidate and no existing comment.
- `ticks --before <file> --after <file> --sender <login> [--any-person]`: compares the spotter
  comment before and after a person's edit and prints `endorsed <id> <login>` for each box ticked
  and `withdrawn <id> <login>` for each box cleared. A box ticked by the person who said the
  comment prints `refused · <id> · said by the sender`, unless `--any-person` (the Endorsement
  Dial). An edit that changed anything but the boxes prints `refused · edited · ...` and exits 1,
  so nothing it carries reaches the inbox. A bot's edit prints nothing.
- `reply --comment <file> --thread <id> --author <login> --body <file>`: reads a person's reply in
  a review thread for the two answers a reviewer gives the spotter: `rule: <words>` prints
  `reworded <id> <login> <words>` and `not a rule` prints `dropped <id> <login>`, for each
  candidate from that thread. Anything else, and any bot's reply, prints nothing.
- `write --comment <file> --id <id> --inbox <dir> --endorsed-by <login> --at <ISO time>
  --repo <name> --pr <n>`: writes the candidate's inbox entry, `<inbox>/<id>.md`, from the spotter
  comment. `withdraw --inbox <dir> --id <id> --by <login> --at <ISO time>` adds an objection line
  to an entry, which holds it.
- `sweep --inbox <dir> --now <ISO time> --window-days <n> [--merged <file>]`, `--merged` being
  `window_merges.py`'s printout (`docs/contracts.md`, "The window's merges"): one line per inbox
  entry, oldest first, for the weekly sweep: `provisional <id>` once its source pull request has
  merged and the Objection window has passed with no objection, `waiting <id> <n>d` before then,
  `unmerged <id> pr-NNNN`, `owner <id> <kind>` for lane B, `agenda <id> <why>` for lane C, and
  `held <id> objection by <login>`. It decides nothing it then does: a person or the sweep merges.

Stdlib only, but for `record.py`'s `authorship_of`, loaded beside it.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

MARKER = "<!-- lasp-dev:rule-spotter v1 -->"
ITEM = re.compile(r"^- \[(?P<box>[ xX])\] (?P<text>.*?)\s*<!-- rule-spotter:(?P<data>\{.*\}) -->$")
DROPPED = re.compile(r"^- ~~(?P<text>.*?)~~(?P<note>.*?)\s*<!-- rule-spotter:(?P<data>\{.*\}) -->$")
KINDS = ("rule", "agent-guidance", "data-convention", "decision", "process", "tool-config",
         "exemplar", "review-calibration", "open-question")
COVERED = re.compile(r"[RDAF]-\d+")
THREAD = re.compile(r"PRRT_[\w-]+")
CANDIDATE = {"comment_id": int, "thread": (str, None), "url": str, "author": str, "quote": str,
             "kind": KINDS, "principle": str, "scope": (str, None), "covered_by": (str, None)}
MAX_WORDS = 40
LANE_TEXT = {
    "A": "provisional after {days} quiet days once merged",
    "B": "goes to its owner to confirm",
    "C": "goes to the monthly revision",
}


def record():
    spec = importlib.util.spec_from_file_location("record", Path(__file__).with_name("record.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def flat(text: str) -> str:
    return " ".join(text.split())


def own_words(body: str) -> list[str]:
    """A comment's own passages, flattened: its runs of lines between lines that open `>`, which
    quote someone else; as `guidance_check.py` reads them."""
    runs, run = [], []
    for line in body.splitlines():
        if line.lstrip().startswith(">"):
            runs.append(run)
            run = []
        else:
            run.append(line)
    return [flat("\n".join(r)) for r in [*runs, run] if r]


def holds(body: str, passage: str) -> bool:
    text = flat(passage)
    left = r"(?<!\w)" if re.match(r"\w", text) else ""
    right = r"(?!\w)" if re.search(r"\w$", text) else ""
    return bool(text) and any(re.search(left + re.escape(text) + right, run) for run in own_words(body))


def lane(candidate: dict) -> str:
    """A: a new coding rule or agent habit, provisional after the Objection window. B: a fact or a
    decision, which its owner confirms. C: everything else, and anything a live entry already says,
    since changing a live entry stays the group's."""
    if candidate.get("covered_by"):
        return "C"
    if candidate["kind"] in ("rule", "agent-guidance"):
        return "A"
    if candidate["kind"] in ("data-convention", "decision"):
        return "B"
    return "C"


def candidate_id(candidate: dict) -> str:
    digest = hashlib.sha1(f"{candidate['comment_id']}:{flat(candidate['quote'])}".encode()).hexdigest()
    return "c-" + digest[:8]


def shape(value, want) -> bool:
    if isinstance(want, tuple) and want and all(isinstance(w, str) for w in want):
        return value in want
    if isinstance(want, tuple):
        return any(shape(value, w) for w in want)
    if want is None:
        return value is None
    return isinstance(value, want) and not isinstance(value, bool)


def load_json(path: str):
    return json.loads(Path(path).read_text())


# --- event -------------------------------------------------------------------------------------


def listed(c: dict, pr: int, kind: str, thread: str | None, authorship) -> dict:
    item = {"pr": pr, "id": c["id"], "url": c["url"], "author": c["author"], "authorship": "",
            "kind": kind, "thread": thread, "path": c.get("path"), "line": c.get("line"),
            "created": c["created"], "body": c["body"]}
    item["authorship"] = authorship({"author": c["author"], "body": c["body"]})
    return item


def cmd_event(args) -> int:
    event = load_json(args.event)
    pr = event["pull_request"]["number"]
    authorship = record().authorship_of
    if "review" in event and "comment" not in event:
        r = event["review"]
        if not (r.get("body") or "").strip():
            print("skipped · the review has no summary")
            return 0
        comments = [listed({"id": r["id"], "url": r["html_url"], "author": r["user"]["login"],
                            "created": r["submitted_at"], "body": r["body"]}, pr, "review", None, authorship)]
    else:
        target = event["comment"]["id"]
        threads = load_json(args.threads)
        found = None
        for t in threads:
            nodes = t["comments"]["nodes"] if isinstance(t.get("comments"), dict) else t["comments"]
            if any(n["databaseId"] == target for n in nodes):
                found = (t["id"], nodes)
                break
        if not found:
            print(f"refused · event · comment {target} is in none of the threads given")
            return 1
        tid, nodes = found
        comments = [listed({"id": n["databaseId"], "url": n["url"], "author": (n.get("author") or {}).get("login", "ghost"),
                            "path": n.get("path"), "line": n.get("originalLine"), "created": n["createdAt"],
                            "body": n["body"]}, pr, "thread" if i == 0 else "reply", tid, authorship)
                    for i, n in enumerate(nodes)]
    if not any(c["authorship"] == "human" for c in comments):
        print("skipped · nothing in it a person wrote")
        return 0
    Path(args.out).write_text(json.dumps({"pr": pr, "comments": comments}, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {args.out}: {len(comments)} comments")
    return 0


# --- check -------------------------------------------------------------------------------------


def check(spotter, comments: dict) -> list[str]:
    if not isinstance(spotter, dict) or set(spotter) != {"pr", "candidates"} or not isinstance(spotter["candidates"], list):
        return ["refused · spotter · not an object with exactly pr and candidates"]
    if spotter["pr"] != comments["pr"]:
        return [f"refused · spotter · pr {spotter['pr']!r} is not the comment list's {comments['pr']}"]
    by_id = {c["id"]: c for c in comments["comments"]}
    faults = []
    for i, c in enumerate(spotter["candidates"]):
        where = f"candidate {i + 1}"
        if not isinstance(c, dict) or set(c) != set(CANDIDATE):
            faults.append(f"refused · {where} · keys are not exactly {', '.join(CANDIDATE)}")
            continue
        bad = [k for k, want in CANDIDATE.items() if not shape(c[k], want)]
        if bad:
            faults.append(f"refused · {where} · {', '.join(bad)} not of their form")
            continue
        if c["covered_by"] is not None and not COVERED.fullmatch(c["covered_by"]):
            faults.append(f"refused · {where} · covered_by {c['covered_by']!r} names no entry")
        source = by_id.get(c["comment_id"])
        if source is None:
            faults.append(f"refused · {where} · comment {c['comment_id']} is not in the list")
            continue
        for key in ("url", "author", "thread"):
            if c[key] != source[key]:
                faults.append(f"refused · {where} · {key} is not comment {c['comment_id']}'s")
        if source["authorship"] != "human":
            faults.append(f"refused · {where} · comment {c['comment_id']} is {source['authorship']}, not a person's own words")
        words = len(flat(c["quote"]).split())
        if not 1 <= words <= MAX_WORDS:
            faults.append(f"refused · {where} · quote is {words} words, not 1 to {MAX_WORDS}")
        elif not holds(source["body"], c["quote"]):
            faults.append(f"refused · {where} · quote is not in comment {c['comment_id']}'s own words")
    return faults


def cmd_check(args) -> int:
    spotter, comments = load_json(args.spotter), load_json(args.comments)
    faults = check(spotter, comments)
    if faults:
        print("\n".join(faults))
        return 1
    print(f"ok · {len(spotter['candidates'])} candidates")
    return 0


# --- the spotter comment -----------------------------------------------------------------------


def encode(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c").replace(">", "\\u003e")


def items(body: str) -> list[dict]:
    """Every candidate in a spotter comment, in order: its data, its box (`x`, ` ` or `dropped`)."""
    found = []
    for line in body.splitlines():
        m = ITEM.match(line) or DROPPED.match(line)
        if m:
            data = json.loads(m["data"])
            data["box"] = m["box"].lower() if "box" in m.groupdict() else "dropped"
            found.append(data)
    return found


def render_item(data: dict, days: int) -> str:
    stored = {k: v for k, v in data.items() if k != "box"}
    said = f"\"{flat(data['quote'])}\" (@{data['author']}, [thread]({data['url']}))"
    if data.get("reworded"):
        said += f" · reworded by @{data['reworded']['by']}: \"{flat(data['reworded']['words'])}\""
    note = LANE_TEXT[data["lane"]].format(days=days)
    if data["box"] == "dropped":
        return f"- ~~{said}~~ dropped by @{data['dropped']} <!-- rule-spotter:{encode(stored)} -->"
    return f"- [{data['box']}] {said} · {data['kind']}, {note} <!-- rule-spotter:{encode(stored)} -->"


def render(entries: list[dict], days: int) -> str:
    head = [
        MARKER,
        "**Possible team rules from this review** · lasp-dev rule spotter (bot)",
        "",
        "Tick a box to send that comment to the standards inbox in its author's words; a tick from "
        "someone other than the person who said it counts. Reply `rule: <your words>` in the thread "
        "to reword it, or `not a rule` to drop it. Nothing here changes the standard until a person "
        "ticks it.",
        "",
    ]
    return "\n".join(head + [render_item(e, days) for e in entries]) + "\n"


def cmd_comment(args) -> int:
    spotter = load_json(args.spotter) if args.spotter else {"pr": None, "candidates": []}
    existing = items(Path(args.existing).read_text()) if args.existing else []
    opted = set()
    if args.opt_out and Path(args.opt_out).exists():
        opted = {line.strip().lstrip("@").lower() for line in Path(args.opt_out).read_text().splitlines()
                 if line.strip() and not line.startswith("#")}
    known = {e["id"] for e in existing}
    for c in spotter["candidates"]:
        if c["author"].lower() in opted:
            continue
        data = dict(c, quote=flat(c["quote"]), lane=lane(c), box=" ")
        data["id"] = candidate_id(c)
        if data["id"] not in known:
            existing.append(data)
            known.add(data["id"])
    for mark in args.mark or []:
        cid, _, what = mark.partition("=")
        kind, _, rest = what.partition(":")
        entry = next((e for e in existing if e["id"] == cid), None)
        if entry is None:
            print(f"refused · mark · no candidate {cid}")
            return 1
        if kind == "dropped" and rest:
            entry["box"], entry["dropped"] = "dropped", rest
        elif kind == "reworded" and ":" in rest:
            by, _, words = rest.partition(":")
            entry["reworded"] = {"by": by, "words": flat(words)}
        else:
            print(f"refused · mark · {mark!r} is neither reworded:<login>:<words> nor dropped:<login>")
            return 1
    if not existing:
        return 0
    sys.stdout.write(render(existing, args.window_days))
    return 0


# --- ticks and replies -------------------------------------------------------------------------


def unboxed(body: str) -> str:
    return "\n".join(re.sub(r"^- \[[ xX]\] ", "- [ ] ", line) for line in body.splitlines()).strip()


def ticks(before: str, after: str, sender: str, any_person: bool) -> tuple[list[str], bool]:
    if record().is_bot(sender):
        return [], True
    if MARKER not in after:
        return [], True
    if unboxed(before) != unboxed(after):
        return ["refused · edited · the spotter comment changed beyond its boxes; nothing is sent"], False
    was = {e["id"]: e for e in items(before)}
    lines = []
    for e in items(after):
        old = was.get(e["id"])
        if old is None or old["box"] == e["box"] or "dropped" in (old["box"], e["box"]):
            continue
        if e["box"] == "x":
            if e["author"].lower() == sender.lower() and not any_person:
                lines.append(f"refused · {e['id']} · said by the sender")
            else:
                lines.append(f"endorsed {e['id']} {sender}")
        else:
            lines.append(f"withdrawn {e['id']} {sender}")
    return lines, True


def cmd_ticks(args) -> int:
    lines, ok = ticks(Path(args.before).read_text(), Path(args.after).read_text(), args.sender, args.any_person)
    if lines:
        print("\n".join(lines))
    return 0 if ok else 1


def cmd_reply(args) -> int:
    if record().is_bot(args.author):
        return 0
    body = Path(args.body).read_text().strip()
    reworded = re.match(r"(?is)^rule:\s*(.+)$", body)
    dropped = re.match(r"(?i)^not a rule\b", body)
    if not (reworded or dropped):
        return 0
    for e in items(Path(args.comment).read_text()):
        if e["thread"] != args.thread or e["box"] == "dropped":
            continue
        if reworded:
            print(f"reworded {e['id']} {args.author} {flat(reworded[1])}")
        else:
            print(f"dropped {e['id']} {args.author}")
    return 0


# --- the inbox ---------------------------------------------------------------------------------


def day(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc)


def entry_text(e: dict, repo: str, endorsed_by: str, at: str, pr: int) -> str:
    source = f"{repo}#{pr} {e['thread']}" if e["thread"] else f"{repo}#{pr} review"
    lines = [
        f"### {e['id']} · {flat(e['principle'])}",
        "",
        f"lane: {e['lane']} · kind: {e['kind']} · status: endorsed",
        f"source: {source} · comment {e['comment_id']} · {e['url']}",
        f"said by: @{e['author']} · endorsed by: @{endorsed_by} {day(at).isoformat(timespec='seconds')}",
    ]
    if e.get("scope"):
        lines.append(f"scope: {e['scope']}")
    if e.get("covered_by"):
        lines.append(f"covers: {e['covered_by']}")
    if e.get("reworded"):
        lines.append(f"reworded by: @{e['reworded']['by']}")
    lines += ["", *[f"> {line}" for line in [flat(e["quote"])]]]
    if e.get("reworded"):
        lines += ["", f"wording: {flat(e['reworded']['words'])}"]
    return "\n".join(lines) + "\n"


def cmd_write(args) -> int:
    body = Path(args.comment).read_text()
    entry = next((e for e in items(body) if e["id"] == args.id), None)
    if entry is None or entry["box"] != "x":
        print(f"refused · {args.id} · not a ticked candidate in the spotter comment")
        return 1
    pr = args.pr
    inbox = Path(args.inbox)
    inbox.mkdir(parents=True, exist_ok=True)
    path = inbox / f"{args.id}.md"
    kept = []
    if path.exists():
        kept = [line for line in path.read_text().splitlines() if line.startswith("objected by: ")]
    text = entry_text(entry, args.repo, args.endorsed_by, args.at, pr)
    if kept:
        text = text.replace("\n\n> ", "\n" + "\n".join(kept) + "\n\n> ", 1)
    path.write_text(text)
    print(f"wrote {path}")
    return 0


def cmd_withdraw(args) -> int:
    path = Path(args.inbox) / f"{args.id}.md"
    if not path.exists():
        print(f"skipped · {args.id} · not in the inbox")
        return 0
    text = path.read_text()
    line = f"objected by: @{args.by} {day(args.at).isoformat(timespec='seconds')}"
    path.write_text(text.replace("\n\n> ", f"\n{line}\n\n> ", 1))
    print(f"held {args.id}")
    return 0


FIELD = re.compile(r"^(?P<key>[a-z ]+): (?P<value>.*)$")


def read_entry(path: Path) -> dict:
    fields: dict[str, list[str]] = {}
    for line in path.read_text().splitlines():
        m = FIELD.match(line)
        if m:
            fields.setdefault(m["key"], []).append(m["value"])
    head = dict(part.split(": ", 1) for part in ("lane: " + fields["lane"][0]).split(" · "))
    source = fields["source"][0].split(" · ")[0]
    pr = int(re.search(r"#(\d+)", source)[1])
    endorsed = re.search(r"endorsed by: @(\S+) (\S+)", path.read_text())
    return {"id": path.stem, "lane": head["lane"], "kind": head["kind"], "pr": pr,
            "endorsed_at": day(endorsed[2]), "objections": fields.get("objected by", []),
            "covers": (fields.get("covers") or [None])[0]}


def sweep(inbox: Path, now: datetime, days: int, merged: dict[int, datetime]) -> list[str]:
    entries = sorted((read_entry(p) for p in inbox.glob("c-*.md")), key=lambda e: (e["endorsed_at"], e["id"]))
    lines = []
    for e in entries:
        if e["objections"]:
            lines.append(f"held {e['id']} objection by {e['objections'][0].split()[0]}")
        elif e["lane"] == "B":
            lines.append(f"owner {e['id']} {e['kind']}")
        elif e["lane"] == "C":
            lines.append(f"agenda {e['id']} " + (f"changes {e['covers']}" if e["covers"] else e["kind"]))
        elif e["pr"] not in merged:
            lines.append(f"unmerged {e['id']} pr-{e['pr']:04d}")
        else:
            start = max(e["endorsed_at"], merged[e["pr"]])
            left = start + timedelta(days=days) - now
            if left <= timedelta(0):
                lines.append(f"provisional {e['id']}")
            else:
                lines.append(f"waiting {e['id']} {left.days + (1 if left.seconds else 0)}d")
    return lines


def cmd_sweep(args) -> int:
    merged = {}
    if args.merged:
        for line in Path(args.merged).read_text().splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[0].startswith("pr-"):
                merged[int(parts[0][3:])] = day(parts[2] + "T00:00:00+00:00" if "T" not in parts[2] else parts[2])
    lines = sweep(Path(args.inbox), day(args.now), args.window_days, merged)
    if lines:
        print("\n".join(lines))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("event")
    p.add_argument("--event", required=True)
    p.add_argument("--threads")
    p.add_argument("--out", required=True)
    p = sub.add_parser("check")
    p.add_argument("--spotter", required=True)
    p.add_argument("--comments", required=True)
    p = sub.add_parser("comment")
    p.add_argument("--spotter")
    p.add_argument("--existing")
    p.add_argument("--opt-out")
    p.add_argument("--mark", action="append")
    p.add_argument("--window-days", type=int, required=True)
    p = sub.add_parser("ticks")
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    p.add_argument("--sender", required=True)
    p.add_argument("--any-person", action="store_true")
    p = sub.add_parser("reply")
    p.add_argument("--comment", required=True)
    p.add_argument("--thread", required=True)
    p.add_argument("--author", required=True)
    p.add_argument("--body", required=True)
    p = sub.add_parser("write")
    p.add_argument("--comment", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--inbox", required=True)
    p.add_argument("--endorsed-by", required=True)
    p.add_argument("--at", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--pr", type=int, required=True)
    p = sub.add_parser("withdraw")
    p.add_argument("--inbox", required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--at", required=True)
    p = sub.add_parser("sweep")
    p.add_argument("--inbox", required=True)
    p.add_argument("--now", required=True)
    p.add_argument("--window-days", type=int, required=True)
    p.add_argument("--merged")
    args = parser.parse_args(argv)
    return {"event": cmd_event, "check": cmd_check, "comment": cmd_comment, "ticks": cmd_ticks,
            "reply": cmd_reply, "write": cmd_write, "withdraw": cmd_withdraw, "sweep": cmd_sweep}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
