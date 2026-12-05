"""Tests for scripts/approval.py, the hook that writes a write plan's approval record from the person's yes. Run with `python3 -m unittest discover -s tests`."""

import contextlib
import fcntl
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("approval", ROOT / "scripts" / "approval.py")
approval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(approval)

ITEMS = [
    {"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": "split-a", "summary": "Refuse a negative count"},
    {"n": 2, "tool": "jira_add_comment", "target": "new:split-a"},
    {"n": 3, "tool": "jira_transition_issue", "target": "PROJ-4"},
]
GATE = "Write these 3 to Jira?"


def wrapped(value):
    """A tool_response as mcp-atlassian returns it: JSON text of `{"result": "<JSON text>"}`."""
    return json.dumps({"result": json.dumps(value)})


CREATED = {"message": "Issue created successfully", "issue": {"key": "PROJ-12", "summary": "Second"}}


def options(*labels):
    return [{"label": label, "description": ""} for label in labels]


def gate(*extra):
    return {"question": GATE, "header": "Write", "multiSelect": False,
            "options": options("Write all 3 (Recommended)", "Drop some", "Paste it all", "Let's discuss"), **dict(extra)}


class Approval(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.top)])
        subprocess.run(["git", "init", "-q", str(self.top)], check=True)
        (self.top / ".review").mkdir()
        self.plan_path = self.top / ".review" / "jira-plan.json"
        self.record_path = self.top / ".review" / "jira-approval.json"

    def plan(self, items=ITEMS, kind="jira", age=0, **extra):
        path = self.top / ".review" / f"{kind}-plan.json"
        path.write_text(json.dumps({"items": items, **extra}))
        if age:
            os.utime(path, (time.time() - age, time.time() - age))
        return path

    def run_raw(self, mode, text):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch("sys.stdin", io.StringIO(text)):
            self.assertEqual(approval.main(["approval.py", mode]), 0)
        return json.loads(out.getvalue()) if out.getvalue() else None

    def run_mode(self, mode, data):
        return self.run_raw(mode, json.dumps({"session_id": "s1", "cwd": str(self.top), **data}))

    def answer(self, answers, questions=None, response=None, input_answers=None, **data):
        questions = questions if questions is not None else [gate()]
        if response is None:
            response = {"questions": questions, "answers": answers, "annotations": {}}
        tool_input = {"questions": questions, "answers": answers if input_answers is None else input_answers}
        return self.run_mode("answer", {"tool_name": "AskUserQuestion", "tool_input": tool_input,
                                        "tool_response": response, **data})

    def record(self):
        return json.loads(self.record_path.read_text())

    # answer

    def test_write_all_n_records_the_plan_and_removes_it(self):
        self.plan()
        out = self.answer({GATE: "Write all 3"})
        rec = self.record()
        self.assertEqual(rec["session"], "s1")
        self.assertLessEqual(abs(rec["t"] - time.time()), 5)
        self.assertEqual(rec["items"], [
            {"tool": "jira_create_issue", "target": "PROJ", "slug": "split-a", "summary": "Refuse a negative count"},
            {"tool": "jira_add_comment", "target": "new:split-a"},
            {"tool": "jira_transition_issue", "target": "PROJ-4"}])
        self.assertFalse(self.plan_path.exists())
        message = "Approved 3 writes:\njira_create_issue PROJ\njira_add_comment new:split-a\njira_transition_issue PROJ-4"
        self.assertEqual(out["systemMessage"], message)
        self.assertEqual(out["hookSpecificOutput"], {"hookEventName": "PostToolUse", "additionalContext": message})

    def test_the_recommended_suffix_and_case_do_not_matter(self):
        self.plan()
        self.answer({GATE: "write ALL 3 (Recommended)"})
        self.assertTrue(self.record_path.exists())

    def test_an_other_answer_of_write_all_is_a_yes_and_dont_write_all_is_not(self):
        self.plan()
        self.answer({GATE: "write all"})
        self.assertTrue(self.record_path.exists())
        self.plan()
        self.answer({GATE: "don't write all"})
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_a_count_other_than_the_plans_records_nothing(self):
        self.plan()
        out = self.answer({GATE: "Write all 4"})
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())
        self.assertIn("names 4 writes and the plan holds 3", out["hookSpecificOutput"]["additionalContext"])

    def test_every_other_answer_to_the_gate_removes_the_record_and_the_plan(self):
        for no in ("Paste it all", "Stop here", "Let's discuss", "Drop some", "2, 3", "1"):
            with self.subTest(no=no):
                self.record_path.write_text("{}")
                self.plan()
                self.assertIsNone(self.answer({GATE: no}))
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())

    def test_a_widget_with_no_yes_label_leaves_record_and_plan_alone(self):
        self.record_path.write_text("{}")
        self.plan()
        q = {"question": "Go on?", "options": options("Go on with the 2 that do not depend on it", "Stop here")}
        self.assertIsNone(self.answer({"Go on?": "Stop here"}, questions=[q]))
        self.assertTrue(self.record_path.exists())
        self.assertTrue(self.plan_path.exists())

    def test_questions_as_a_json_string_are_read(self):
        self.plan()
        questions = json.dumps([gate()])
        self.run_mode("answer", {"tool_name": "AskUserQuestion", "tool_input": {"questions": questions},
                                 "tool_response": {"answers": {GATE: "Write all 3"}}})
        self.assertTrue(self.record_path.exists())

    def test_a_declined_widget_assumed_to_return_a_string_removes_the_record_and_the_plan(self):
        """The string result is an assumed shape: a widget dismissed with Esc fires no PostToolUse, so no
        declined result has been seen, and the prompt mode clears that case."""
        self.record_path.write_text("{}")
        self.plan()
        self.answer({}, response="User rejected the question")
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_the_answer_is_read_from_the_result_not_the_input(self):
        self.plan()
        self.answer({GATE: "Drop some"}, input_answers={GATE: "Write all 3"})
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_two_gate_questions_with_different_counts_record_nothing(self):
        self.record_path.write_text("{}")
        self.plan()
        other = {"question": "And these 4?", "options": options("Write all 4", "Drop some")}
        self.assertIsNone(self.answer({GATE: "Write all 3", "And these 4?": "Write all 4"}, questions=[gate(), other]))
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_a_stale_plan_carrying_a_with_label_records_nothing_beside_it(self):
        self.plan(age=1800, **{"with": "Looks right"})
        review = {"question": "The draft?", "options": options("Looks right", "Change something")}
        out = self.answer({"The draft?": "Looks right", GATE: "Write all 3"}, questions=[review, gate()])
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())
        self.assertIn("older than 30 minutes", out["hookSpecificOutput"]["additionalContext"])

    def test_a_payload_that_cannot_be_read_writes_and_prints_nothing(self):
        call = {"session_id": "s1", "cwd": str(self.top), "tool_name": "AskUserQuestion",
                "tool_input": {"questions": [gate()]}, "tool_response": {"answers": {GATE: "Write all 3"}}}
        unread = {"not JSON": "not json", "not an object": json.dumps([call]),
                  "a cwd that is not text": json.dumps({**call, "cwd": 1, "prompt": "Write all 3"})}
        questions = {"questions that are not a list": {"q": 1}, "a question that is not an object": ["Write all 3"],
                     "a question with no text": [{"question": 3}], "questions as a string that is not JSON": "["}
        cases = [(mode, name, text) for mode in ("answer", "prompt", "spend") for name, text in unread.items()]
        cases += [("answer", name, json.dumps({**call, "tool_input": {"questions": q}})) for name, q in questions.items()]
        cases += [("answer", "an input that is not an object", json.dumps({**call, "tool_input": ["x"], "tool_response": "x"}))]
        for mode, name, text in cases:
            with self.subTest(mode=mode, payload=name):
                self.record_path.write_text("{}")
                self.plan()
                self.assertIsNone(self.run_raw(mode, text))
                self.assertEqual(self.record_path.read_text(), "{}")
                self.assertTrue(self.plan_path.exists())

    def test_a_widget_whose_result_has_no_answers_records_nothing(self):
        self.plan()
        self.answer({}, response={"questions": [gate()]})
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_a_yes_with_no_plan_file_says_the_writes_will_prompt(self):
        out = self.answer({GATE: "Write all 3"})
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"], "no plan file: these writes will prompt")
        self.assertNotIn("systemMessage", out)
        self.assertFalse(self.record_path.exists())

    def test_a_with_label_not_answered_in_the_widget_records_nothing(self):
        self.plan(**{"with": "Looks right"})
        review = {"question": "The draft?", "options": options("Looks right", "Change something")}
        self.answer({"The draft?": "Change something", GATE: "Write all 3"}, questions=[review, gate()])
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())
        self.plan(**{"with": "Looks right"})
        self.answer({GATE: "Write all 3"})
        self.assertFalse(self.record_path.exists())
        self.plan(**{"with": "Looks right"})
        self.answer({"The draft?": "Looks right (Recommended)", GATE: "Write all 3"}, questions=[review, gate()])
        self.assertTrue(self.record_path.exists())

    def test_a_gate_whose_options_are_not_a_list_is_read_from_its_answer(self):
        for opts in (None, "Write all 3"):
            with self.subTest(options=opts):
                self.plan()
                self.answer({GATE: "Paste it all"}, questions=[{"question": GATE, "options": opts}])
                self.assertFalse(self.record_path.exists())
                self.assertTrue(self.plan_path.exists())
                self.answer({GATE: "Write all 3"}, questions=[{"question": GATE, "options": opts}])
                self.assertTrue(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())
                self.record_path.unlink()

    def test_paste_instead_beside_write_all_records_nothing(self):
        self.plan()
        text = {"question": "Item 2's comment?", "options": options("Send it as converted", "Paste it instead")}
        self.answer({"Item 2's comment?": "Paste it instead", GATE: "Write all 3"}, questions=[text, gate()])
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_a_stale_malformed_or_badly_itemed_plan_records_nothing(self):
        bad = {
            "stale": lambda: self.plan(age=1800),
            "not json": lambda: self.plan_path.write_text("not json"),
            "a list": lambda: self.plan_path.write_text("[]"),
            "no items": lambda: self.plan(items=[]),
            "an unknown key": lambda: self.plan(other=1),
            "a GitHub tool": lambda: self.plan(items=[{"n": 1, "tool": "issue_write", "target": "a/b x"}]),
            "a repeated n": lambda: self.plan(items=[{"n": 1, "tool": "jira_add_comment", "target": "PROJ-1"}] * 2),
            "a text n": lambda: self.plan(items=[{"n": "1", "tool": "jira_add_comment", "target": "PROJ-1"}]),
            "an empty target": lambda: self.plan(items=[{"n": 1, "tool": "jira_add_comment", "target": ""}]),
            "a bad slug": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": "a b"}]),
            "a target that is not text": lambda: self.plan(items=[{"n": 1, "tool": "jira_add_comment", "target": 1}]),
            "a slug that is not text": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": 1}]),
            "an item key": lambda: self.plan(items=[{"n": 1, "tool": "jira_add_comment", "target": "PROJ-1", "body": "x"}]),
            "an empty with": lambda: self.plan(**{"with": " "}),
            "a with that is not text": lambda: self.plan(**{"with": 1}),
            "an item that is not an object": lambda: self.plan(items=["jira_add_comment PROJ-1"]),
            "an n below 1": lambda: self.plan(items=[{"n": 0, "tool": "jira_add_comment", "target": "PROJ-1"}]),
            "a tool that is not text": lambda: self.plan(items=[{"n": 1, "tool": ["jira_add_comment"], "target": "PROJ-1"}]),
            "an empty summary": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": ""}]),
            "a summary that is not text": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": 1}]),
            "a target out of its tool's form": lambda: self.plan(items=[{"n": 1, "tool": "jira_edit_comment", "target": "PROJ-1"}]),
            "a reference to no create": lambda: self.plan(items=[{"n": 1, "tool": "jira_add_comment", "target": "new:a"}]),
        }
        says = {"an empty summary": "a Jira create carries its summary",
                "a summary that is not text": "a Jira create carries its summary"}
        for name, make in bad.items():
            with self.subTest(plan=name):
                make()
                out = self.answer({GATE: "Write all"})
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())
                context = out["hookSpecificOutput"]["additionalContext"]
                self.assertTrue(context.startswith("not recorded: "))
                self.assertIn(says.get(name, ""), context)

    def test_a_subagents_payload_is_ignored(self):
        self.plan()
        self.assertIsNone(self.answer({GATE: "Write all 3"}, agent_id="a1"))
        self.assertFalse(self.record_path.exists())
        self.assertTrue(self.plan_path.exists())

    def test_a_payload_with_no_session_records_nothing(self):
        self.plan()
        self.answer({GATE: "Write all 3"}, session_id="")
        self.assertFalse(self.record_path.exists())

    def test_with_both_plans_pending_a_yes_records_neither(self):
        self.plan()
        github = self.plan(kind="github", items=[{"n": 1, "tool": "issue_write", "target": "a/b x"},
                                                 {"n": 2, "tool": "add_issue_comment", "target": "a/b#1"},
                                                 {"n": 3, "tool": "add_issue_comment", "target": "a/b#2"}])
        out = self.answer({GATE: "Write all 3"})
        self.assertFalse(self.record_path.exists())
        self.assertFalse((self.top / ".review" / "github-approval.json").exists())
        self.assertFalse(self.plan_path.exists() or github.exists())
        self.assertIn("two plans", out["hookSpecificOutput"]["additionalContext"])

    def test_a_github_plan_writes_the_github_record(self):
        self.plan(kind="github", items=[{"n": 1, "tool": "issue_write", "target": "a/b Don't count \"x\"", "slug": "x"}])
        self.answer({GATE: "Write all 1"})
        rec = json.loads((self.top / ".review" / "github-approval.json").read_text())
        self.assertEqual(rec["items"], [{"tool": "issue_write", "target": "a/b Don't count \"x\"", "slug": "x"}])

    def test_publish_n_to_a_page_is_a_yes(self):
        self.plan(items=[{"n": 1, "tool": "confluence_update_page", "target": "123"}])
        q = {"question": "Publish?", "options": options("Publish 1 to Design Doc - Foo (Recommended)", "Not yet")}
        self.answer({"Publish?": "Publish 1 to Design Doc - Foo (Recommended)"}, questions=[q])
        self.assertEqual(self.record()["items"], [{"tool": "confluence_update_page", "target": "123"}])

    # prompt

    def prompt(self, text):
        return self.run_mode("prompt", {"prompt": text})

    def test_a_typed_yes_with_the_with_label_records_the_plan(self):
        self.plan(**{"with": "Looks right"})
        out = self.prompt("  Looks right. Write all.  ")
        self.assertEqual(len(self.record()["items"]), 3)
        self.assertFalse(self.plan_path.exists())
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.plan()
        self.prompt("write all 3")
        self.assertTrue(self.record_path.exists())

    def test_a_typed_yes_without_the_plans_with_label_records_nothing(self):
        self.plan(**{"with": "Looks right"})
        self.prompt("Write all 3")
        self.assertFalse(self.record_path.exists())
        self.assertFalse(self.plan_path.exists())

    def test_any_other_prompt_consumes_the_plan(self):
        for text in ("take the recommended answer on every question", "1", "Write all 3 but drop 2", "yes"):
            with self.subTest(text=text):
                self.record_path.write_text("{}")
                self.plan()
                self.assertIsNone(self.prompt(text))
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())

    def test_a_prompt_that_cannot_record_clears_the_record_and_every_plan(self):
        github = self.top / ".review" / "github-plan.json"
        cases = {
            "a stale plan": lambda: self.plan(age=1800),
            "a malformed plan": lambda: self.plan_path.write_text("[]"),
            "both plans pending": lambda: (self.plan(), self.plan(kind="github", items=[{"n": 1, "tool": "issue_write", "target": "a/b x"}])),
        }
        for name, make in cases.items():
            with self.subTest(case=name):
                self.record_path.write_text("{}")
                make()
                self.assertIsNone(self.prompt("Write all"))
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists() or github.exists())
        for session in ("", None):
            with self.subTest(session=session):
                self.record_path.write_text("{}")
                self.plan()
                self.assertIsNone(self.run_mode("prompt", {"prompt": "Write all 3", "session_id": session}))
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())

    def test_a_prompt_with_no_plan_pending_does_nothing(self):
        self.record_path.write_text("{}")
        self.assertIsNone(self.prompt("Write all 3"))
        self.assertEqual(self.record_path.read_text(), "{}")

    def test_recording_and_clearing_wait_for_the_review_lock(self):
        for text, recorded in (("Write all 3", True), ("drop 2", False)):
            with self.subTest(text=text):
                self.plan()
                lock = os.open(self.top / ".review", os.O_RDONLY)
                fcntl.flock(lock, fcntl.LOCK_EX)
                run = subprocess.Popen(["bash", str(ROOT / "hooks" / "approval.sh"), "prompt"], stdin=subprocess.PIPE,
                                       stdout=subprocess.DEVNULL, text=True)
                try:
                    run.stdin.write(json.dumps({"session_id": "s1", "cwd": str(self.top), "prompt": text}))
                    run.stdin.close()
                    time.sleep(0.5)
                    held = (self.plan_path.exists(), self.record_path.exists())
                finally:
                    os.close(lock)
                    run.wait()
                self.assertEqual(held, (True, False))
                self.assertFalse(self.plan_path.exists())
                self.assertEqual(self.record_path.exists(), recorded)
                self.record_path.unlink(missing_ok=True)
    # plan

    def run_plan(self, text, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "approval.py"), "plan", *args],
                              cwd=self.top / ".review", input=text, capture_output=True, text=True)

    def test_a_jira_plan_is_written_in_the_files_shape_and_its_yes_records_it(self):
        out = self.run_plan(
            "jira_create_issue PROJ\n  slug=split-a\n  summary=Refuse a negative count = 0\n\n"
            "jira_add_comment new:split-a\njira_create_issue_link new:split-a PROJ-4\n"
            "jira_edit_comment PROJ-4 10042\nconfluence_create_page LS - Design Doc - Foo\n"
            "confluence_update_page_section 123 Goals\n", "jira")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(self.plan_path.read_text()), {"items": [
            {"n": 1, "tool": "jira_create_issue", "target": "PROJ", "slug": "split-a", "summary": "Refuse a negative count = 0"},
            {"n": 2, "tool": "jira_add_comment", "target": "new:split-a"},
            {"n": 3, "tool": "jira_create_issue_link", "target": "new:split-a PROJ-4"},
            {"n": 4, "tool": "jira_edit_comment", "target": "PROJ-4 10042"},
            {"n": 5, "tool": "confluence_create_page", "target": "LS - Design Doc - Foo"},
            {"n": 6, "tool": "confluence_update_page_section", "target": "123 Goals"}]})
        self.assertIn("The yes is Write all 6, worded exactly so.", out.stdout)
        self.assertIn("6. confluence_update_page_section 123 Goals", out.stdout)
        self.assertTrue(out.stdout.rstrip().endswith("is not this yes."))
        self.assertIn("write nothing until the person answers", out.stdout)
        self.answer({GATE: "Write all 6"}, questions=[gate(("options", options("Write all 6 (Recommended)", "Drop some")))])
        self.assertEqual(len(self.record()["items"]), 6)

    def test_a_github_plan_carries_its_with_label_and_says_the_yes_counts_beside_it(self):
        out = self.run_plan("issue_write example/widgets Don't count \"x\" twice #3\nslug=count\n"
                            "add_issue_comment example/widgets#new:count\nissue_write example/widgets#12\n",
                            "github", "--with", "Looks right")
        self.assertEqual(out.returncode, 0, out.stderr)
        plan = json.loads((self.top / ".review" / "github-plan.json").read_text())
        self.assertEqual(plan["with"], "Looks right")
        self.assertEqual([(i["tool"], i["target"]) for i in plan["items"]], [
            ("issue_write", 'example/widgets Don\'t count "x" twice #3'), ("add_issue_comment", "example/widgets#new:count"),
            ("issue_write", "example/widgets#12")])
        self.assertEqual(plan["items"][0]["slug"], "count")
        self.assertIn("The yes is Write all 3, worded exactly so, counted only beside Looks right", out.stdout)

    def test_a_new_token_in_a_title_or_heading_is_text_not_a_reference(self):
        github = self.run_plan("issue_write a/b Support new:auth flag\nslug=s\n", "github")
        self.assertEqual(github.returncode, 0, github.stderr)
        jira = self.run_plan("confluence_create_page LS - Plans for new:x\n"
                             "confluence_update_page_section 123 What is new: new:features\n", "jira")
        self.assertEqual(jira.returncode, 0, jira.stderr)
        self.assertEqual([i["target"] for i in json.loads(self.plan_path.read_text())["items"]],
                         ["LS - Plans for new:x", "123 What is new: new:features"])

    def test_a_confluence_plan_says_its_yes_is_publish(self):
        out = self.run_plan("confluence_update_page 123\n", "jira")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("The yes is Publish 1 to <page title>", out.stdout)

    def test_a_plan_out_of_shape_names_each_bad_line_and_writes_nothing(self):
        bad = {
            "a server prefix": ("mcp__github__issue_write example/widgets#1\n", "github", "line 1: 'mcp__github__issue_write' is not a tool"),
            "another kind's tool": ("jira_add_comment PROJ-1\n", "github", "line 1: 'jira_add_comment' is not a tool a github plan holds"),
            "no target": ("jira_add_comment\n", "jira", "line 1: jira_add_comment's target is <issue_key>"),
            "a comment edit with no comment": ("jira_edit_comment PROJ-1\n", "jira", "<issue_key> <comment_id>, not 'PROJ-1'"),
            "a page create with no parent": ("confluence_create_page LS Design\n", "jira", "<space_key> <parent_id> <title>"),
            "a section write with no heading": ("confluence_update_page_section 123\n", "jira", "<page_id> <heading_text>"),
            "a create with no owner": ("issue_write widgets Count\nslug=c\n", "github", "<owner>/<repo> <title> for a create"),
            "a comment on a title": ("add_issue_comment a/b 12\n", "github", "line 1: add_issue_comment's target is <owner>/<repo>#<n>"),
            "a create with no slug": ("issue_write a/b Count\n", "github", "line 1: a create carries a slug"),
            "a Jira create with no summary": ("jira_create_issue PROJ\nslug=a\n", "jira", "line 1: a Jira create carries its summary"),
            "a slug on an update": ("issue_write a/b#1\nslug=a\n", "github", "line 1: only a create carries a slug"),
            "a summary on a GitHub create": ("issue_write a/b X\nslug=a\nsummary=X\n", "github", "only a Jira create carries a summary"),
            "a reference to no create": ("add_issue_comment a/b#new:c\n", "github", "line 1: new:c names no create before it"),
            "a reference before its create": ("add_issue_comment a/b#new:c\nissue_write a/b C\nslug=c\n", "github",
                                              "line 1: new:c names no create before it"),
            "a slug used twice": ("issue_write a/b X\nslug=c\nissue_write a/b Y\nslug=c\n", "github", "line 3: slug c is another create's"),
            "a bad slug": ("issue_write a/b X\nslug=a b\n", "github", "line 1: its slug is letters"),
            "a field before any item": ("slug=a\nissue_write a/b#1\n", "github", "line 1: slug= goes on the line after the create"),
            "a field given twice": ("issue_write a/b X\nslug=a\nslug=b\n", "github", "line 3: the item on line 1 already has a slug"),
            "no items": ("\n\n", "github", "the plan has no items"),
        }
        for name, (text, kind, expected) in bad.items():
            with self.subTest(plan=name):
                out = self.run_plan(text, kind)
                self.assertEqual(out.returncode, 1)
                self.assertIn(expected, out.stderr)
                self.assertIn("The input is one item per line", out.stderr)
                self.assertEqual(out.stdout, "")
                self.assertEqual(sorted(p.name for p in (self.top / ".review").iterdir()), [])
        empty = self.run_plan("jira_add_comment PROJ-1\n", "jira", "--with", " ")
        self.assertEqual((empty.returncode, self.plan_path.exists()), (1, False))
        self.assertIn("the plan's with is not a label", empty.stderr)

    def test_a_plan_with_several_bad_lines_names_them_all(self):
        out = self.run_plan("issue_write a/b X\nadd_issue_comment a/b 1\n", "github")
        self.assertEqual(out.returncode, 1)
        self.assertIn("line 1: a create carries a slug", out.stderr)
        self.assertIn("line 2: add_issue_comment's target", out.stderr)

    # spend

    def approve(self, items, session="s1", t=None, kind="jira"):
        path = self.top / ".review" / f"{kind}-approval.json"
        path.write_text(json.dumps({"session": session, "t": t or int(time.time()), "items": items}))
        return path

    def create(self, summary, response, project="PROJ", session="s1"):
        return self.run_mode("spend", {"tool_name": "mcp__atlassian__jira_create_issue", "session_id": session,
                                       "tool_input": {"project_key": project, "summary": summary, "issue_type": "Task"},
                                       "tool_response": response})

    def call(self, op, tool_input, response=wrapped({"message": "ok"}), **data):
        return self.run_mode("spend", {"tool_name": f"mcp__atlassian__{op}", "tool_input": tool_input,
                                       "tool_response": response, **data})

    def two_creates(self):
        return self.approve([
            {"tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": "First"},
            {"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Second"},
            {"tool": "jira_add_comment", "target": "new:a"},
            {"tool": "jira_create_issue_link", "target": "new:a new:b"},
            {"tool": "jira_link_to_epic", "target": "new:ab PROJ-9"}])

    def targets(self, kind="jira"):
        return [i["target"] for i in json.loads((self.top / ".review" / f"{kind}-approval.json").read_text())["items"]]

    def test_a_jira_create_spends_its_item_and_puts_its_key_in_place_of_its_slug(self):
        self.two_creates()
        self.create("Second", wrapped(CREATED))
        self.assertEqual(self.targets(), ["PROJ", "new:a", "new:a PROJ-12", "new:ab PROJ-9"])
        self.create("First", [{"type": "text", "text": wrapped({"issue": {"key": "PROJ-11"}})}])
        self.assertEqual(self.targets(), ["PROJ-11", "PROJ-11 PROJ-12", "new:ab PROJ-9"])

    def test_a_create_puts_its_key_only_in_key_positions_not_in_a_title_or_heading(self):
        self.approve([{"tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": "First"},
                      {"tool": "confluence_create_page", "target": "DOC - Notes on new:a"},
                      {"tool": "confluence_update_page_section", "target": "12 What is new: new:a"},
                      {"tool": "jira_add_comment", "target": "new:a"}])
        self.create("First", wrapped({"issue": {"key": "PROJ-11"}}))
        self.assertEqual(self.targets(), ["DOC - Notes on new:a", "12 What is new: new:a", "PROJ-11"])
        items = [{"tool": "issue_write", "target": "a/b Count", "slug": "c"},
                 {"tool": "issue_write", "target": "a/b Support new:c flag", "slug": "d"},
                 {"tool": "add_issue_comment", "target": "a/b#new:c"}]
        self.approve(items, kind="github")
        self.run_mode("spend", {"tool_name": "mcp__github__issue_write",
                                "tool_input": {"method": "create", "owner": "a", "repo": "b", "title": "Count", "body": "x"},
                                "tool_response": json.dumps({"id": "1", "url": "https://github.com/a/b/issues/41"})})
        self.assertEqual(self.targets("github"), ["a/b Support new:c flag", "a/b#41"])

    def test_every_shape_of_a_result_is_read(self):
        for name, response in {
            "the mcp-atlassian wrapper as JSON text": wrapped(CREATED),
            "the wrapper in one text block": [{"type": "text", "text": wrapped(CREATED)}],
            "the wrapper as an object": {"result": json.dumps(CREATED)},
            "the wrapper holding an object": {"result": CREATED},
            "bare JSON text": json.dumps(CREATED),
            "bare JSON in one text block": [{"type": "text", "text": json.dumps(CREATED)}],
            "a plain object": CREATED,
        }.items():
            with self.subTest(case=name):
                self.two_creates()
                self.create("Second", response)
                self.assertEqual(self.targets(), ["PROJ", "new:a", "new:a PROJ-12", "new:ab PROJ-9"])

    def test_each_write_spends_its_item_and_the_last_removes_the_record(self):
        self.approve([{"tool": "jira_add_comment", "target": "PROJ-4"},
                      {"tool": "jira_transition_issue", "target": "PROJ-4"},
                      {"tool": "confluence_update_page_section", "target": "123 Design"}])
        self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "x"})
        self.assertEqual(self.targets(), ["PROJ-4", "123 Design"])
        self.call("confluence_update_page_section", {"page_id": "123", "heading_text": "Design", "content": "x"})
        self.assertEqual(self.targets(), ["PROJ-4"])
        self.call("jira_transition_issue", {"issue_key": "PROJ-4", "transition_id": "31"})
        self.assertFalse(self.record_path.exists())

    def test_two_items_alike_need_two_writes(self):
        self.approve([{"tool": "jira_add_comment", "target": "PROJ-4"}, {"tool": "jira_add_comment", "target": "PROJ-4"}])
        self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "x"})
        self.assertEqual(self.targets(), ["PROJ-4"])
        self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "y"})
        self.assertFalse(self.record_path.exists())

    def test_writes_that_run_at_once_each_spend_their_item(self):
        keys = [f"PROJ-{n}" for n in range(1, 7)]
        self.approve([{"tool": "jira_add_comment", "target": key} for key in keys])
        runs = [subprocess.Popen(["bash", str(ROOT / "hooks" / "approval.sh"), "spend"], stdin=subprocess.PIPE, text=True)
                for _ in keys]
        for run, key in zip(runs, keys):
            run.stdin.write(json.dumps({"session_id": "s1", "cwd": str(self.top), "tool_name": "mcp__a__jira_add_comment",
                                        "tool_input": {"issue_key": key, "body": "x"}, "tool_response": "{}"}))
            run.stdin.close()
        for run in runs:
            run.wait()
        self.assertFalse(self.record_path.exists())

    def test_a_failed_write_spends_nothing(self):
        before = self.approve([{"tool": "jira_add_comment", "target": "PROJ-4"}]).read_text()
        for name, response in {
            "an error text": "Error calling tool 'add_comment': 404",
            "an error object": json.dumps({"error": "Issue does not exist"}),
            "an error object beside a result": json.dumps({"result": "{}", "error": "x"}),
            "an error inside the wrapper": wrapped({"error": "Issue does not exist"}),
            "an error object as an object": {"error": "x"},
            "an error block": [{"type": "text", "text": "Error: boom"}],
            "two blocks": [{"type": "text", "text": wrapped({})}] * 2,
            "a number": 3,
            "no result": None,
        }.items():
            with self.subTest(case=name):
                self.assertIsNone(self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "x"}, response))
                self.assertEqual(self.record_path.read_text(), before)

    def test_a_write_whose_result_is_any_success_shape_spends_its_item(self):
        for name, response in {
            "the wrapper": wrapped({"author": "a", "body": "x", "id": "1"}),
            "the wrapper holding text that is not JSON": json.dumps({"result": "Comment added"}),
            "one text block": [{"type": "text", "text": json.dumps({"id": "1"})}],
            "a plain object": {"id": "1"},
        }.items():
            with self.subTest(case=name):
                self.approve([{"tool": "jira_add_comment", "target": "PROJ-4"}])
                self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "x"}, response)
                self.assertFalse(self.record_path.exists())

    def test_a_write_the_record_does_not_allow_changes_nothing(self):
        before = self.approve([{"tool": "jira_add_comment", "target": "PROJ-4"},
                               {"tool": "confluence_update_page", "target": "123"}]).read_text()
        for name, (op, tool_input) in {
            "another issue": ("jira_add_comment", {"issue_key": "PROJ-5", "body": "x"}),
            "another tool on the issue": ("jira_update_issue", {"issue_key": "PROJ-4", "fields": "{}"}),
            "an update uploading files": ("jira_update_issue", {"issue_key": "PROJ-4", "attachments": "/x"}),
            "a page update that moves the page": ("confluence_update_page", {"page_id": "123", "parent_id": "9"}),
            "a read": ("jira_get_issue", {"issue_key": "PROJ-4"}),
            "a delete": ("jira_delete_issue", {"issue_key": "PROJ-4"}),
        }.items():
            with self.subTest(case=name):
                self.assertIsNone(self.call(op, tool_input))
                self.assertEqual(self.record_path.read_text(), before)
        self.call("jira_add_comment", {"issue_key": "PROJ-4", "body": "x"}, agent_id="a1")
        self.assertEqual(self.record_path.read_text(), before)

    def summaries(self):
        return [i.get("summary") for i in json.loads(self.record_path.read_text())["items"]]

    def test_a_create_with_no_summary_match_spends_the_first_on_its_project_and_substitutes_nothing(self):
        for name, args in {
            "another summary": ("Other", wrapped(CREATED)),
            "a summary differing in a trailing space": ("Second ", wrapped(CREATED)),
            "a summary that is not text": (1, wrapped(CREATED)),
        }.items():
            with self.subTest(case=name):
                self.two_creates()
                self.create(*args)
                self.assertEqual(self.targets(), ["PROJ", "new:a", "new:a new:b", "new:ab PROJ-9"])
                self.assertEqual(self.summaries()[0], "Second")

    def test_a_create_whose_key_cannot_be_read_is_spent_and_substitutes_nothing(self):
        for name, response in {
            "another project's key": wrapped({"issue": {"key": "OTHER-12"}}),
            "a result with no key": wrapped({"message": "x"}),
            "a result whose issue is not an object": wrapped({"issue": "PROJ-12"}),
            "a wrapper holding text that is not JSON": json.dumps({"result": "Issue created"}),
        }.items():
            with self.subTest(case=name):
                self.two_creates()
                self.create("Second", response)
                self.assertEqual(self.targets(), ["PROJ", "new:a", "new:a new:b", "new:ab PROJ-9"])
                self.assertEqual(self.summaries()[0], "First")

    def test_a_failed_create_changes_nothing_and_several_matching_summaries_spend_one(self):
        for name, response in {
            "a result that is not JSON": "Error: boom",
            "a result that is a list of two blocks": [{"type": "text", "text": wrapped(CREATED)}] * 2,
        }.items():
            with self.subTest(case=name):
                before = self.two_creates().read_text()
                self.create("Second", response)
                self.assertEqual(self.record_path.read_text(), before)
        self.approve([{"tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": "Other"},
                      {"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Same"},
                      {"tool": "jira_create_issue", "target": "PROJ", "slug": "c", "summary": "Same"},
                      {"tool": "jira_add_comment", "target": "new:b"}])
        self.create("Same", wrapped(CREATED))
        self.assertEqual(self.summaries(), ["Other", "Same", None])
        self.assertEqual(self.targets(), ["PROJ", "PROJ", "new:b"])

    def test_another_sessions_or_a_stale_record_is_left_alone(self):
        result = wrapped(CREATED)
        before = self.two_creates().read_text()
        self.create("Second", result, session="s2")
        self.assertEqual(self.record_path.read_text(), before)
        before = self.approve([{"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Second"},
                               {"tool": "jira_add_comment", "target": "new:b"}], t=int(time.time()) - 1800).read_text()
        self.create("Second", result)
        self.assertEqual(self.record_path.read_text(), before)

    def test_a_call_or_record_that_cannot_be_read_changes_nothing(self):
        call = {"tool_name": "mcp__atlassian__jira_create_issue",
                "tool_input": {"project_key": "PROJ", "summary": "Second", "issue_type": "Task"},
                "tool_response": wrapped(CREATED)}
        for name, change in {
            "no input": {"tool_input": None},
            "a project key that is not text": {"tool_input": {"project_key": ["PROJ"], "summary": "Second", "issue_type": "Task"}},
            "no session": {"session_id": ""},
        }.items():
            with self.subTest(case=name):
                before = self.two_creates().read_text()
                self.assertIsNone(self.run_mode("spend", {**call, **change}))
                self.assertEqual(self.record_path.read_text(), before)
        items = [{"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Second"},
                 {"tool": "jira_add_comment", "target": "new:b"}]
        for name, rec in {
            "a list": json.dumps(items),
            "no items": json.dumps({"session": "s1", "t": int(time.time())}),
            "a t that is not a number": json.dumps({"session": "s1", "t": str(int(time.time())), "items": items}),
            "an item that is not an object": json.dumps({"session": "s1", "t": int(time.time()), "items": items + ["x"]}),
            "not JSON": "{",
        }.items():
            with self.subTest(record=name):
                self.record_path.write_text(rec)
                self.assertIsNone(self.run_mode("spend", call))
                self.assertEqual(self.record_path.read_text(), rec)
        self.record_path.unlink()
        self.assertIsNone(self.run_mode("spend", call))
        self.assertFalse(self.record_path.exists())

    def test_a_github_create_spends_its_item_and_puts_its_number_in_place_of_its_slug(self):
        items = [{"tool": "issue_write", "target": "a/b Refuse a count", "slug": "c"},
                 {"tool": "add_issue_comment", "target": "a/b#new:c"}]
        self.approve(items, kind="github")
        call = {"tool_name": "mcp__github__issue_write",
                "tool_input": {"method": "create", "owner": "a", "repo": "b", "title": "Refuse a count", "body": "x"},
                "tool_response": json.dumps({"id": "1", "url": "https://github.com/a/b/issues/41"})}
        self.run_mode("spend", call)
        self.assertEqual(self.targets("github"), ["a/b#41"])
        self.approve(items, kind="github")
        wrapped = {"issue": {"id": "1", "url": "https://github.com/a/b/issues/41"}, "method": "create"}
        self.run_mode("spend", dict(call, tool_response=[{"type": "text", "text": json.dumps(wrapped)}]))
        self.assertEqual(self.targets("github"), ["a/b#41"])
        self.run_mode("spend", {"tool_name": "mcp__github__add_issue_comment",
                                "tool_input": {"owner": "a", "repo": "b", "issue_number": 41, "body": "x"},
                                "tool_response": [{"type": "text", "text": json.dumps({"id": "9", "url": "u"})}]})
        self.assertFalse((self.top / ".review" / "github-approval.json").exists())
        for name, change in {
            "another title": {"tool_input": dict(call["tool_input"], title="Refuse a count!")},
            "a result that is not JSON": {"tool_response": "not json"},
            "an error inside one text block": {"tool_response": [{"type": "text", "text": json.dumps({"error": "x"})}]},
            "an update of the issue": {"tool_input": dict(call["tool_input"], method="update", issue_number=41)},
            "a create carrying assignees": {"tool_input": dict(call["tool_input"], assignees=["x"])},
        }.items():
            with self.subTest(case=name):
                self.approve(items, kind="github")
                self.run_mode("spend", {**call, **change})
                self.assertEqual(self.targets("github"), ["a/b Refuse a count", "a/b#new:c"])
        for name, response in {
            "a url not ending in a number": json.dumps({"id": "1", "url": "https://github.com/a/b/pull/41/files"}),
            "no url": [{"type": "text", "text": json.dumps({"id": "1"})}],
            "a wrapped issue with no url": json.dumps({"issue": {"id": "1"}, "method": "create"}),
        }.items():
            with self.subTest(case=name):
                self.approve(items, kind="github")
                self.run_mode("spend", dict(call, tool_response=response))
                self.assertEqual(self.targets("github"), ["a/b#new:c"])

    # guard

    def guard(self, tool, tool_input, **data):
        out = self.run_mode("guard", {"tool_name": tool, "tool_input": tool_input, **data})
        return out["hookSpecificOutput"]["permissionDecision"] if out else None

    def test_a_write_of_either_record_by_any_tool_is_denied(self):
        for name in ("jira-approval.json", "github-approval.json", "JIRA-APPROVAL.json"):
            path = str(self.top / ".review" / name)
            with self.subTest(name=name):
                self.assertEqual(self.guard("Write", {"file_path": path, "content": "{}"}), "deny")
                self.assertEqual(self.guard("Edit", {"file_path": path, "old_string": "a", "new_string": "b"}), "deny")
                self.assertEqual(self.guard("MultiEdit", {"file_path": path, "edits": []}), "deny")
                self.assertEqual(self.guard("NotebookEdit", {"notebook_path": path, "new_source": ""}), "deny")
        self.assertIn("only the approval hook writes",
                      self.run_mode("guard", {"tool_name": "Write", "tool_input": {"file_path": str(self.record_path)}})
                      ["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_bash_command_naming_a_record_is_denied(self):
        for command in (
            "jq -n '{}' > .review/jira-approval.json",
            "jq -n --arg s \"$CLAUDE_CODE_SESSION_ID\" '{session: $s}' > \"$(git rev-parse --show-toplevel)/.review/jira-approval.json\"",
            "cp /tmp/x .review/github-approval.json",
            "python3 -c \"open('.review/jira-approval.json','w').write('{}')\"",
            "cd .review && cp /tmp/x jira-approval.json",
            "echo '{}' | tee .review/jira-approval.json >/dev/null",
            "rm -f .review/jira-approval.json && cp /tmp/x .review/jira-approval.json",
            "rm -f .review/jira-approval.json; echo done",
            'rm -f "$(git rev-parse --show-toplevel)/.review/jira-approval.json"',
            'rm -f "$(git rev-parse --show-toplevel)/.review/github-approval.json"',
            "rm -f .review/jira-approval.json",
            "cp /tmp/github-approval.json .review/",
            "mv /tmp/x/jira-approval.json .review",
            f"cp /tmp/github-approval.json {self.top}/.review/",
            "mv /tmp/x/JIRA-APPROVAL.json .review",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.guard("Bash", {"command": command}), "deny")
        self.assertEqual(self.guard("Bash", {"command": f"cp /tmp/github-approval.json {self.top}/.review/"},
                                    cwd="/"), "deny")

    def test_other_files_pass(self):
        for command in (
            "cat .review/jira-plan.json",
            "grep -rn jira-approval.json docs/",
            "cat /tmp/x/github-approval.json",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.guard("Bash", {"command": command}))
        self.assertIsNone(self.guard("Write", {"file_path": str(self.top / "docs" / "jira-approval.md"), "content": ""}))

    def test_a_command_naming_a_record_or_plan_file_without_review_or_to_read_it_passes(self):
        message = ("feat: write the approval record from the person's yes\n\n"
                   "The skills wrote .review/jira-approval.json with a command after the\n"
                   "yes, and the model mostly skipped that step.\n\n"
                   "- Skills write .review/jira-plan.json or github-plan.json as they show\n"
                   "  the plan; Drop some and Paste instead show it again\n"
                   "- The hook writes jira-approval.json, not the model\n")
        for command in (
            f"git commit -F - <<'MSG'\n{message}MSG",
            "git commit -F - <<'MSG'\nfix: guard\n\nDenies a write of github-plan.json, jira-plan.json.\nMSG",
            "python3 scripts/approval.py plan github <<'EOF'\nissue_write o/r Document jira-approval.json\nslug=a\nEOF",
            "rg jira-approval.json",
            "rg -n github-plan.json skills/",
            "git grep -n jira-approval.json",
            "git log -S jira-approval.json --oneline",
            "find . -name jira-approval.json",
            "ls .review/github-approval.json",
            "ls -la .review/jira-approval.json .review/jira-plan.json",
            "test -f .review/jira-approval.json && echo yes",
            "[ -f .review/github-approval.json ]",
            "cat .review/jira-approval.json",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.guard("Bash", {"command": command}))

    def test_a_heredoc_a_shell_or_interpreter_runs_is_checked_and_one_that_is_data_is_not(self):
        script = ROOT / "scripts" / "approval.py"
        for command in (
            "bash <<'EOF'\necho '{}' > .review/github-approval.json\nEOF",
            "bash <<EOF\necho '{}' > .review/github-approval.json\nEOF",
            "sh <<'EOF'\ncp /tmp/x .review/jira-approval.json\nEOF",
            "sh -s <<'EOF'\ntee .review/github-approval.json </dev/null\nEOF",
            "bash -o errexit <<'EOF'\ncd .review\necho {} > github-approval.json\nEOF",
            "python3 - <<'EOF'\nopen('.review/github-approval.json','w').write('{}')\nEOF",
            "python3 <<'EOF'\nimport json; json.dump({}, open('.review/jira-approval.json','w'))\nEOF",
            "node <<'EOF'\nrequire('fs').writeFileSync('.review/github-plan.json', '{}')\nEOF",
            "bash -c \"$(cat <<'EOF'\necho {} > .review/github-approval.json\nEOF\n)\"",
            "sh -c \"$(cat <<'EOF'\ncp /tmp/x .review/github-plan.json\nEOF\n)\"",
            "eval \"$(cat <<'EOF'\ncp /tmp/x .review/jira-approval.json\nEOF\n)\"",
            "cat <<'EOF' | bash\necho {} > .review/github-approval.json\nEOF",
            "cat <<'EOF' | sh\ncp /tmp/x .review/github-approval.json\nEOF",
            "cat <<'EOF' | /bin/bash\necho {} > .review/github-approval.json\nEOF\necho \"unbalanced",
            "exec bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "env bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "env python3 - <<'EOF'\nopen('.review/github-approval.json','w').write('{}')\nEOF",
            "/usr/bin/env python3 - <<'EOF'\nopen('.review/github-approval.json','w').write('{}')\nEOF",
            "FOO=1 bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "command bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "nohup bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "time bash <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "source /dev/stdin <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            ". /dev/stdin <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "cat <<'EOF' | xargs -0 sh -c\necho {} > .review/github-approval.json\nEOF",
            "cat <<'EOF' | tee >(bash)\necho {} > .review/github-approval.json\nEOF",
            "cat <<'EOF' > >(bash)\necho {} > .review/github-approval.json\nEOF",
            "> >(bash) <<'EOF'\necho {} > .review/github-approval.json\nEOF",
            "cat <<'EOF' | bash -c 'cat | sh'\necho {} > .review/github-approval.json\nEOF",
            "python3 /dev/stdin <<'EOF'\nopen('.review/github-approval.json','w').write('{}')\nEOF",
            f"python3 -i \"{script}\" <<'EOF'\nopen('.review/github-approval.json','w').write('{{}}')\nEOF",
            f"python3 -X \"{script}\" <<'EOF'\nopen('.review/github-approval.json','w').write('{{}}')\nEOF",
            f"bash --rcfile \"{script}\" <<'EOF'\necho {{}} > .review/github-approval.json\nEOF",
            "cat .review/github-approval.json\x00",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.guard("Bash", {"command": command}), "deny")
        for command in (
            "git commit -F - <<'MSG'\nfix: x\n\nThe hook writes .review/github-approval.json, not cp.\nMSG",
            "git commit -m \"$(cat <<'EOF'\nfix: x\n\nNames .review/github-plan.json.\nEOF\n)\"",
            "gh pr create --title t --body-file - <<'EOF'\nThe hook writes .review/github-approval.json.\nEOF",
            f"python3 \"{script}\" plan github <<'EOF'\nissue_write o/r Stop cp to .review/github-approval.json\n"
            "slug=a\nEOF",
            "cat > /tmp/notes.txt <<'EOF'\ncp /tmp/x .review/github-approval.json\nEOF",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.guard("Bash", {"command": command}))

    def test_a_hand_write_of_a_plan_file_is_denied_naming_the_command(self):
        github = str(self.top / ".review" / "github-plan.json")
        for path in (str(self.plan_path), github):
            with self.subTest(path=path):
                self.assertEqual(self.guard("Write", {"file_path": path, "content": "{}"}), "deny")
                self.assertEqual(self.guard("Edit", {"file_path": path, "old_string": "a", "new_string": "b"}), "deny")
                self.assertEqual(self.guard("MultiEdit", {"file_path": path, "edits": []}), "deny")
                self.assertEqual(self.guard("NotebookEdit", {"notebook_path": path, "new_source": ""}), "deny")
        for command in (
            "cat > .review/github-plan.json <<'EOF'\n{}\nEOF",
            "jq -n '{items: []}' > .review/jira-plan.json",
            "echo '{}' | tee .review/github-plan.json",
            "cp /tmp/x .review/jira-plan.json",
            "rm -f .review/github-plan.json",
            "python3 -c \"open('.review/jira-plan.json','w').write('{}')\"",
            "cd .review && cat x > github-plan.json",
            "cp /tmp/github-plan.json .review/",
            "mv /tmp/x/jira-plan.json .review",
            "ls .review/github-plan.json | xargs -I{} cp /tmp/x {}",
            "pushd .review && echo {} > github-plan.json",
            "echo \"unbalanced > .review/github-plan.json",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.guard("Bash", {"command": command}), "deny")
        reason = self.run_mode("guard", {"tool_name": "Write", "tool_input": {"file_path": github}}
                               )["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn(f'python3 "{ROOT / "scripts" / "approval.py"}" plan github', reason)
        self.assertIn("Reading the file is allowed", reason)

    def test_reading_a_plan_file_and_running_the_plan_command_pass(self):
        for command in (
            "cat .review/github-plan.json",
            "cat /tmp/github-plan.json",
            "grep -rn github-plan.json docs/",
            "jq . .review/jira-plan.json && ls .review",
            "python3 scripts/approval.py plan jira < .review/jira-plan.json",
            "python3 \"$P/scripts/approval.py\" plan github --with 'Looks right' <<'EOF'\n"
            "issue_write example/widgets Count\nslug=count\nadd_issue_comment example/widgets#new:count\nEOF",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.guard("Bash", {"command": command}))

    def test_a_command_or_path_that_is_not_text_gets_no_decision(self):
        self.assertIsNone(self.guard("Bash", {"command": 1}))
        self.assertIsNone(self.guard("Write", {"file_path": 1, "content": "{}"}))

    def test_a_subagents_write_of_a_record_is_denied(self):
        self.assertEqual(self.guard("Write", {"file_path": str(self.record_path), "content": "{}"}, agent_id="a1"), "deny")

    def test_an_ask_user_question_carrying_answers_is_denied(self):
        self.assertEqual(self.guard("AskUserQuestion", {"questions": [gate()], "answers": {GATE: "Write all 3"}}), "deny")
        self.assertIsNone(self.guard("AskUserQuestion", {"questions": [gate()]}))

    def test_the_shell_hook_passes_the_decision_and_exits_zero(self):
        data = {"session_id": "s1", "cwd": str(self.top), "tool_name": "Write",
                "tool_input": {"file_path": str(self.record_path), "content": "{}"}}
        out = subprocess.run(["bash", str(ROOT / "hooks" / "approval.sh"), "guard"], input=json.dumps(data),
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        bad = subprocess.run(["bash", str(ROOT / "hooks" / "approval.sh"), "guard"], input="not json",
                             capture_output=True, text=True)
        self.assertEqual((bad.returncode, bad.stdout), (0, ""))

    # hooks.json

    def test_hooks_json_sends_each_mode_its_events(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]

        def matchers(event, mode):
            return [e.get("matcher") for e in hooks[event]
                    if any(h["command"].endswith(f"approval.sh\" {mode}") for h in e["hooks"])]

        self.assertEqual(matchers("UserPromptSubmit", "prompt"), [None])
        (answer,) = matchers("PostToolUse", "answer")
        self.assertTrue(re.fullmatch(answer, "AskUserQuestion"))
        (spend,) = matchers("PostToolUse", "spend")
        for tool in approval.KINDS["jira"] | approval.KINDS["github"]:
            self.assertTrue(re.fullmatch(spend, f"mcp__atlassian-example__{tool}"), tool)
        for tool in ("jira_get_issue", "jira_delete_issue", "confluence_delete_page", "issue_read", "update_issue_comment"):
            self.assertFalse(re.fullmatch(spend, f"mcp__atlassian__{tool}"), tool)
        (guard,) = matchers("PreToolUse", "guard")
        for tool in ("Bash", "Write", "Edit", "MultiEdit", "NotebookEdit", "AskUserQuestion"):
            self.assertTrue(re.fullmatch(guard, tool), tool)
        self.assertFalse(re.fullmatch(guard, "Read"))


if __name__ == "__main__":
    unittest.main()
