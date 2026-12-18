"""Tests for scripts/rule_inbox.py. Run with `python3 -m unittest discover -s tests`."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("rule_inbox", ROOT / "scripts" / "rule_inbox.py")
rule_inbox = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rule_inbox)

THREAD = "PRRT_kwDOabc123"
OPENER = ("We never fall back to a cached calibration when the current one is missing. "
          "Raise instead, so a bad product cannot ship quietly.")


def comment_list(pr=12, opener=OPENER, authorship="human"):
    return {"pr": pr, "comments": [
        {"pr": pr, "id": 101, "url": "https://github.com/o/r/pull/12#discussion_r101", "author": "hcronk",
         "authorship": authorship, "kind": "thread", "thread": THREAD, "path": "pkg/cal.py", "line": 40,
         "created": "2026-12-01T10:00:00Z", "body": opener},
        {"pr": pr, "id": 102, "url": "https://github.com/o/r/pull/12#discussion_r102", "author": "mmaclay",
         "authorship": "human", "kind": "reply", "thread": THREAD, "path": "pkg/cal.py", "line": 40,
         "created": "2026-12-01T11:00:00Z", "body": "> We never fall back\n\nAgreed, changed."},
    ]}


def candidate(**over):
    c = {"comment_id": 101, "thread": THREAD, "url": "https://github.com/o/r/pull/12#discussion_r101",
         "author": "hcronk", "quote": "We never fall back to a cached calibration when the current one is missing.",
         "kind": "rule", "principle": "Raise when the current calibration is missing; never use a cached one.",
         "scope": "pkg/*.py", "covered_by": None}
    c.update(over)
    return c


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = rule_inbox.main(argv)
    return code, out.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def put(self, name, data):
        path = self.dir / name
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return str(path)

    def spotter_comment(self, *cands, existing=None, marks=(), opt_out=None):
        argv = ["comment", "--spotter", self.put("spotter.json", {"pr": 12, "candidates": list(cands)}),
                "--window-days", "7"]
        if existing:
            argv += ["--existing", self.put("existing.md", existing)]
        if opt_out:
            argv += ["--opt-out", self.put("opt-out.txt", opt_out)]
        for m in marks:
            argv += ["--mark", m]
        code, out = run(argv)
        self.assertEqual(code, 0, out)
        return out


class Lanes(unittest.TestCase):
    def test_a_new_rule_or_habit_is_lane_a_a_fact_or_decision_b_and_a_live_entry_c(self):
        self.assertEqual(rule_inbox.lane(candidate()), "A")
        self.assertEqual(rule_inbox.lane(candidate(kind="agent-guidance")), "A")
        self.assertEqual(rule_inbox.lane(candidate(kind="data-convention")), "B")
        self.assertEqual(rule_inbox.lane(candidate(kind="decision")), "B")
        self.assertEqual(rule_inbox.lane(candidate(kind="process")), "C")
        self.assertEqual(rule_inbox.lane(candidate(covered_by="R-012")), "C")

    def test_the_id_is_stable_across_whitespace(self):
        self.assertEqual(rule_inbox.candidate_id(candidate()),
                         rule_inbox.candidate_id(candidate(quote="We never  fall back to a cached\ncalibration when the current one is missing.")))


class Event(Tmp):
    def test_a_reply_event_lists_its_whole_thread(self):
        event = {"pull_request": {"number": 12}, "comment": {"id": 202}}
        threads = [{"id": "PRRT_other", "comments": {"nodes": [
                        {"databaseId": 300, "url": "u300", "author": {"login": "x"}, "path": "a.py",
                         "originalLine": 1, "createdAt": "2026-12-01T09:00:00Z", "body": "nit"}]}},
                   {"id": THREAD, "comments": {"nodes": [
                        {"databaseId": 201, "url": "u201", "author": {"login": "hcronk"}, "path": "pkg/cal.py",
                         "originalLine": 40, "createdAt": "2026-12-01T10:00:00Z", "body": OPENER},
                        {"databaseId": 202, "url": "u202", "author": {"login": "mmaclay"}, "path": "pkg/cal.py",
                         "originalLine": 40, "createdAt": "2026-12-01T11:00:00Z", "body": "Agreed."}]}}]
        out_path = self.dir / "list.json"
        code, out = run(["event", "--event", self.put("e.json", event), "--threads", self.put("t.json", threads),
                         "--out", str(out_path)])
        self.assertEqual(code, 0, out)
        listed = json.loads(out_path.read_text())
        self.assertEqual([c["id"] for c in listed["comments"]], [201, 202])
        self.assertEqual([c["kind"] for c in listed["comments"]], ["thread", "reply"])
        self.assertEqual({c["thread"] for c in listed["comments"]}, {THREAD})
        self.assertEqual(listed["comments"][0]["authorship"], "human")

    def test_a_review_event_lists_its_summary_and_a_blank_one_is_skipped(self):
        review = {"id": 9, "html_url": "u9", "user": {"login": "hcronk"}, "submitted_at": "2026-12-01T10:00:00Z",
                  "body": "Going forward, keep fill values per field."}
        out_path = self.dir / "list.json"
        code, out = run(["event", "--event", self.put("e.json", {"pull_request": {"number": 12}, "review": review}),
                         "--out", str(out_path)])
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out_path.read_text())["comments"][0]["kind"], "review")
        review["body"] = "  "
        code, out = run(["event", "--event", self.put("e.json", {"pull_request": {"number": 12}, "review": review}),
                         "--out", str(self.dir / "none.json")])
        self.assertEqual((code, out.strip()), (0, "skipped · the review has no summary"))
        self.assertFalse((self.dir / "none.json").exists())

    def test_a_bots_review_is_skipped(self):
        review = {"id": 9, "html_url": "u9", "user": {"login": "github-actions[bot]"},
                  "submitted_at": "2026-12-01T10:00:00Z", "body": "Always do this."}
        code, out = run(["event", "--event", self.put("e.json", {"pull_request": {"number": 12}, "review": review}),
                         "--out", str(self.dir / "l.json")])
        self.assertEqual((code, out.strip()), (0, "skipped · nothing in it a person wrote"))


class Check(Tmp):
    def check(self, cands, listed=None):
        return run(["check", "--spotter", self.put("s.json", {"pr": 12, "candidates": cands}),
                    "--comments", self.put("c.json", listed or comment_list())])

    def test_a_quote_in_the_reviewers_own_words_passes(self):
        self.assertEqual(self.check([candidate()]), (0, "ok · 1 candidates\n"))

    def test_a_quote_not_in_the_comment_or_from_a_quoted_line_is_refused(self):
        code, out = self.check([candidate(quote="We always fall back to a cached calibration.")])
        self.assertEqual(code, 1)
        self.assertIn("quote is not in comment 101's own words", out)
        code, out = self.check([candidate(comment_id=102, author="mmaclay",
                                          url="https://github.com/o/r/pull/12#discussion_r102",
                                          quote="We never fall back")])
        self.assertIn("quote is not in comment 102's own words", out)

    def test_an_agents_or_bots_words_are_refused(self):
        code, out = self.check([candidate()], comment_list(authorship="ai-drafted"))
        self.assertEqual(code, 1)
        self.assertIn("is ai-drafted, not a person's own words", out)

    def test_a_wrong_author_kind_or_key_is_refused(self):
        _, out = self.check([candidate(author="someone")])
        self.assertIn("author is not comment 101's", out)
        _, out = self.check([candidate(kind="vibe")])
        self.assertIn("kind not of their form", out)
        bad = candidate()
        del bad["scope"]
        _, out = self.check([bad])
        self.assertIn("keys are not exactly", out)
        _, out = self.check([candidate(covered_by="rule 12")])
        self.assertIn("names no entry", out)

    def test_a_quote_over_forty_words_is_refused(self):
        long = " ".join(["word"] * 41)
        _, out = self.check([candidate(quote=long)], comment_list(opener=long))
        self.assertIn("quote is 41 words", out)


class Comment(Tmp):
    def test_the_spotter_comment_is_one_marked_comment_with_a_box_per_candidate(self):
        out = self.spotter_comment(candidate(), candidate(comment_id=101, quote="Raise instead, so a bad product cannot ship quietly.",
                                                          kind="decision", scope=None))
        self.assertTrue(out.startswith(rule_inbox.MARKER))
        found = rule_inbox.items(out)
        self.assertEqual([(e["lane"], e["box"]) for e in found], [("A", " "), ("B", " ")])
        self.assertIn("provisional after 7 quiet days once merged", out)
        self.assertIn("goes to its owner to confirm", out)

    def test_a_rerun_keeps_ticks_and_adds_only_new_candidates(self):
        first = self.spotter_comment(candidate())
        ticked = first.replace("- [ ] ", "- [x] ", 1)
        again = self.spotter_comment(candidate(), candidate(quote="Raise instead, so a bad product cannot ship quietly."),
                                     existing=ticked)
        self.assertEqual([e["box"] for e in rule_inbox.items(again)], ["x", " "])

    def test_an_opted_out_author_is_left_out_and_nothing_is_printed_for_nothing(self):
        self.assertEqual(run(["comment", "--spotter", self.put("s.json", {"pr": 12, "candidates": [candidate()]}),
                              "--opt-out", self.put("o.txt", "# people\n@HCronk\n"), "--window-days", "7"]), (0, ""))

    def test_marks_reword_and_drop(self):
        first = self.spotter_comment(candidate())
        cid = rule_inbox.items(first)[0]["id"]
        out = self.spotter_comment(existing=first, marks=[f"{cid}=reworded:capo:Never fall back to a cached calibration."])
        self.assertEqual(rule_inbox.items(out)[0]["reworded"], {"by": "capo", "words": "Never fall back to a cached calibration."})
        out = self.spotter_comment(existing=out, marks=[f"{cid}=dropped:capo"])
        self.assertEqual(rule_inbox.items(out)[0]["box"], "dropped")
        self.assertIn("~~", out)

    def test_a_quote_holding_a_comment_close_cannot_break_out_of_its_data(self):
        out = self.spotter_comment(candidate(quote="never --> ship <b>this</b>"))
        self.assertEqual(rule_inbox.items(out)[0]["quote"], "never --> ship <b>this</b>")


class Ticks(Tmp):
    def setUp(self):
        super().setUp()
        self.before = self.spotter_comment(candidate())
        self.cid = rule_inbox.items(self.before)[0]["id"]
        self.after = self.before.replace("- [ ] ", "- [x] ", 1)

    def ticks(self, before, after, sender, *extra):
        return run(["ticks", "--before", self.put("b.md", before), "--after", self.put("a.md", after),
                    "--sender", sender, *extra])

    def test_a_tick_by_someone_else_endorses_and_clearing_it_withdraws(self):
        self.assertEqual(self.ticks(self.before, self.after, "capo"), (0, f"endorsed {self.cid} capo\n"))
        self.assertEqual(self.ticks(self.after, self.before, "capo"), (0, f"withdrawn {self.cid} capo\n"))

    def test_the_person_who_said_it_cannot_endorse_it_unless_any_person_counts(self):
        self.assertEqual(self.ticks(self.before, self.after, "HCronk"), (0, f"refused · {self.cid} · said by the sender\n"))
        self.assertEqual(self.ticks(self.before, self.after, "hcronk", "--any-person"), (0, f"endorsed {self.cid} hcronk\n"))

    def test_an_edit_beyond_the_boxes_sends_nothing(self):
        tampered = self.after.replace("cached calibration", "cached calibration or anything")
        code, out = self.ticks(self.before, tampered, "capo")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("refused · edited"))

    def test_a_bots_edit_prints_nothing(self):
        self.assertEqual(self.ticks(self.before, self.after, "github-actions[bot]"), (0, ""))


class Reply(Tmp):
    def reply(self, body, author="capo", thread=THREAD):
        comment = self.put("c.md", self.spotter_comment(candidate()))
        return run(["reply", "--comment", comment, "--thread", thread, "--author", author,
                    "--body", self.put("r.txt", body)])

    def test_rule_rewords_and_not_a_rule_drops_the_threads_candidates(self):
        cid = rule_inbox.candidate_id(candidate())
        self.assertEqual(self.reply("rule: Never fall back to a cached calibration.\n"),
                         (0, f"reworded {cid} capo Never fall back to a cached calibration.\n"))
        self.assertEqual(self.reply("Not a rule, just this PR."), (0, f"dropped {cid} capo\n"))

    def test_other_replies_other_threads_and_bots_print_nothing(self):
        self.assertEqual(self.reply("Thanks, changed."), (0, ""))
        self.assertEqual(self.reply("rule: x", thread="PRRT_other"), (0, ""))
        self.assertEqual(self.reply("rule: x", author="github-actions[bot]"), (0, ""))


class Inbox(Tmp):
    def test_the_inbox_entry_and_the_sweep(self):
        """Pins docs/contracts.md "The standards inbox"."""
        a = candidate()
        b = candidate(quote="Raise instead, so a bad product cannot ship quietly.", kind="data-convention", scope=None)
        c = candidate(quote="We never fall back to a cached calibration", covered_by="R-012")
        body = self.spotter_comment(a, b, c).replace("- [ ] ", "- [x] ")
        inbox = self.dir / "inbox"
        ids = [e["id"] for e in rule_inbox.items(body)]
        for minute, cid in enumerate(ids):
            code, out = run(["write", "--comment", self.put("c.md", body), "--id", cid, "--inbox", str(inbox),
                             "--endorsed-by", "capo", "--at", f"2026-12-02T09:0{minute}:00Z", "--repo", "r", "--pr", "12"])
            self.assertEqual(code, 0, out)
        text = (inbox / f"{ids[0]}.md").read_text()
        self.assertEqual(text.splitlines()[:6], [
            f"### {ids[0]} · Raise when the current calibration is missing; never use a cached one.",
            "",
            "lane: A · kind: rule · status: endorsed",
            f"source: r#12 {THREAD} · comment 101 · https://github.com/o/r/pull/12#discussion_r101",
            "said by: @hcronk · endorsed by: @capo 2026-12-02T09:00:00+00:00",
            "scope: pkg/*.py",
        ])
        self.assertIn("> We never fall back to a cached calibration when the current one is missing.", text)

        merged = self.put("merges.txt", "pr-0012 abc1234 2026-12-03 pkg/cal.py\n")

        def sweep(now):
            return run(["sweep", "--inbox", str(inbox), "--now", now, "--window-days", "7", "--merged", merged])[1].splitlines()

        self.assertEqual(sweep("2026-12-05T00:00:00Z"),
                         [f"waiting {ids[0]} 5d", f"owner {ids[1]} data-convention", f"agenda {ids[2]} changes R-012"])
        self.assertEqual(sweep("2026-12-10T00:00:00Z")[0], f"provisional {ids[0]}")
        self.assertEqual(run(["sweep", "--inbox", str(inbox), "--now", "2026-12-30T00:00:00Z", "--window-days", "7"])[1].splitlines()[0],
                         f"unmerged {ids[0]} pr-0012")
        code, out = run(["withdraw", "--inbox", str(inbox), "--id", ids[0], "--by", "gavin", "--at", "2026-12-04T00:00:00Z"])
        self.assertEqual((code, out), (0, f"held {ids[0]}\n"))
        self.assertEqual(sweep("2026-12-30T00:00:00Z")[0], f"held {ids[0]} objection by @gavin")
        # A later tick rewrites the entry but keeps the objection.
        run(["write", "--comment", self.put("c.md", body), "--id", ids[0], "--inbox", str(inbox),
             "--endorsed-by", "mwatwood-cu", "--at", "2026-12-05T09:00:00Z", "--repo", "r", "--pr", "12"])
        self.assertIn("objected by: @gavin", (inbox / f"{ids[0]}.md").read_text())

    def test_only_a_ticked_candidate_is_written(self):
        body = self.spotter_comment(candidate())
        cid = rule_inbox.items(body)[0]["id"]
        code, out = run(["write", "--comment", self.put("c.md", body), "--id", cid, "--inbox", str(self.dir / "i"),
                         "--endorsed-by", "capo", "--at", "2026-12-02T09:00:00Z", "--repo", "r", "--pr", "12"])
        self.assertEqual(code, 1)
        self.assertIn("not a ticked candidate", out)

    def test_a_reworded_entry_carries_the_new_words_beside_the_quote(self):
        first = self.spotter_comment(candidate())
        cid = rule_inbox.items(first)[0]["id"]
        body = self.spotter_comment(existing=first, marks=[f"{cid}=reworded:capo:Never use a cached calibration."])
        body = body.replace("- [ ] ", "- [x] ")
        run(["write", "--comment", self.put("c.md", body), "--id", cid, "--inbox", str(self.dir / "i"),
             "--endorsed-by", "mwatwood-cu", "--at", "2026-12-02T09:00:00Z", "--repo", "r", "--pr", "12"])
        text = (self.dir / "i" / f"{cid}.md").read_text()
        self.assertIn("reworded by: @capo", text)
        self.assertIn("wording: Never use a cached calibration.", text)
        self.assertIn("> We never fall back", text)


if __name__ == "__main__":
    unittest.main()
