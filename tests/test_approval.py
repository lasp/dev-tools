"""Tests for scripts/approval.py, the hook that writes a write plan's approval record from the person's yes. Run with `python3 -m unittest discover -s tests`."""

import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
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
        cases = [(mode, name, text) for mode in ("answer", "prompt", "created") for name, text in unread.items()]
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
            "an empty summary": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "summary": ""}]),
            "a summary that is not text": lambda: self.plan(items=[{"n": 1, "tool": "jira_create_issue", "target": "PROJ", "summary": 1}]),
        }
        for name, make in bad.items():
            with self.subTest(plan=name):
                make()
                out = self.answer({GATE: "Write all"})
                self.assertFalse(self.record_path.exists())
                self.assertFalse(self.plan_path.exists())
                self.assertTrue(out["hookSpecificOutput"]["additionalContext"].startswith("not recorded: "))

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

    # created

    def approve(self, items, session="s1", t=None, kind="jira"):
        path = self.top / ".review" / f"{kind}-approval.json"
        path.write_text(json.dumps({"session": session, "t": t or int(time.time()), "items": items}))
        return path

    def create(self, summary, response, project="PROJ", session="s1"):
        return self.run_mode("created", {"tool_name": "mcp__atlassian__jira_create_issue", "session_id": session,
                                         "tool_input": {"project_key": project, "summary": summary, "issue_type": "Task"},
                                         "tool_response": response})

    def two_creates(self):
        return self.approve([
            {"tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": "First"},
            {"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Second"},
            {"tool": "jira_add_comment", "target": "new:a"},
            {"tool": "jira_create_issue_link", "target": "new:a new:b"},
            {"tool": "jira_link_to_epic", "target": "new:ab PROJ-9"}])

    def targets(self, kind="jira"):
        return [i["target"] for i in json.loads((self.top / ".review" / f"{kind}-approval.json").read_text())["items"]]

    def test_a_jira_create_puts_its_key_in_place_of_its_slug(self):
        self.two_creates()
        result = json.dumps({"message": "Issue created successfully", "issue": {"key": "PROJ-12"}})
        self.create("Second", result)
        self.assertEqual(self.targets(), ["PROJ", "PROJ", "new:a", "new:a PROJ-12", "new:ab PROJ-9"])
        self.create("First", [{"type": "text", "text": json.dumps({"issue": {"key": "PROJ-11"}})}])
        self.assertEqual(self.targets(), ["PROJ", "PROJ", "PROJ-11", "PROJ-11 PROJ-12", "new:ab PROJ-9"])

    def test_a_create_matching_no_item_or_several_or_unreadable_changes_nothing(self):
        result = json.dumps({"issue": {"key": "PROJ-12"}})
        for name, args in {
            "another summary": ("Other", result),
            "a summary differing in a trailing space": ("Second ", result),
            "another project's key": ("Second", json.dumps({"issue": {"key": "OTHER-12"}})),
            "a result that is not JSON": ("Second", "Error: boom"),
            "a result with no key": ("Second", json.dumps({"message": "x"})),
            "a result that is a list of two blocks": ("Second", [{"type": "text", "text": result}] * 2),
        }.items():
            with self.subTest(case=name):
                before = self.two_creates().read_text()
                self.create(*args)
                self.assertEqual(self.record_path.read_text(), before)
        self.approve([{"tool": "jira_create_issue", "target": "PROJ", "slug": "a", "summary": "Same"},
                      {"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Same"},
                      {"tool": "jira_add_comment", "target": "new:a"}])
        self.create("Same", result)
        self.assertEqual(self.targets(), ["PROJ", "PROJ", "new:a"])

    def test_another_sessions_or_a_stale_record_is_left_alone(self):
        result = json.dumps({"issue": {"key": "PROJ-12"}})
        before = self.two_creates().read_text()
        self.create("Second", result, session="s2")
        self.assertEqual(self.record_path.read_text(), before)
        self.approve([{"tool": "jira_create_issue", "target": "PROJ", "slug": "b", "summary": "Second"},
                      {"tool": "jira_add_comment", "target": "new:b"}], t=int(time.time()) - 1800)
        self.create("Second", result)
        self.assertEqual(self.targets(), ["PROJ", "new:b"])

    def test_a_create_or_record_that_cannot_be_read_changes_nothing(self):
        result = json.dumps({"issue": {"key": "PROJ-12"}})
        call = {"tool_name": "mcp__atlassian__jira_create_issue",
                "tool_input": {"project_key": "PROJ", "summary": "Second", "issue_type": "Task"}, "tool_response": result}
        for name, change in {
            "a result that is an object": {"tool_response": {"issue": {"key": "PROJ-12"}}},
            "a result whose issue is not an object": {"tool_response": json.dumps({"issue": "PROJ-12"})},
            "no input": {"tool_input": None},
            "a summary that is not text": {"tool_input": {"project_key": "PROJ", "summary": 1, "issue_type": "Task"}},
            "a project key that is not text": {"tool_input": {"project_key": ["PROJ"], "summary": "Second", "issue_type": "Task"}},
            "no session": {"session_id": ""},
        }.items():
            with self.subTest(case=name):
                before = self.two_creates().read_text()
                self.assertIsNone(self.run_mode("created", {**call, **change}))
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
                self.assertIsNone(self.run_mode("created", call))
                self.assertEqual(self.record_path.read_text(), rec)
        self.record_path.unlink()
        self.assertIsNone(self.run_mode("created", call))
        self.assertFalse(self.record_path.exists())

    def test_a_github_create_puts_its_number_in_place_of_its_slug(self):
        self.approve([{"tool": "issue_write", "target": "a/b Refuse a count", "slug": "c"},
                      {"tool": "add_issue_comment", "target": "a/b#new:c"}], kind="github")
        call = {"tool_name": "mcp__github__issue_write",
                "tool_input": {"method": "create", "owner": "a", "repo": "b", "title": "Refuse a count", "body": "x"},
                "tool_response": json.dumps({"id": "1", "url": "https://github.com/a/b/issues/41"})}
        self.run_mode("created", call)
        self.assertEqual(self.targets("github"), ["a/b Refuse a count", "a/b#41"])
        other = dict(call, tool_input=dict(call["tool_input"], title="Refuse a count!"))
        self.approve([{"tool": "issue_write", "target": "a/b Refuse a count", "slug": "c"},
                      {"tool": "add_issue_comment", "target": "a/b#new:c"}], kind="github")
        self.run_mode("created", other)
        self.run_mode("created", dict(call, tool_response="not json"))
        self.run_mode("created", dict(call, tool_input=dict(call["tool_input"], method="update", issue_number=41)))
        self.assertEqual(self.targets("github"), ["a/b Refuse a count", "a/b#new:c"])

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
        ):
            with self.subTest(command=command):
                self.assertEqual(self.guard("Bash", {"command": command}), "deny")

    def test_the_documented_removal_and_other_files_pass(self):
        for command in (
            'rm -f "$(git rev-parse --show-toplevel)/.review/jira-approval.json"',
            'rm -f "$(git rev-parse --show-toplevel)/.review/github-approval.json"',
            "rm -f .review/jira-approval.json",
            "cat .review/jira-plan.json",
            "grep -rn jira-approval.json docs/",
        ):
            with self.subTest(command=command):
                self.assertIsNone(self.guard("Bash", {"command": command}))
        self.assertIsNone(self.guard("Write", {"file_path": str(self.plan_path), "content": "{}"}))
        self.assertIsNone(self.guard("Write", {"file_path": str(self.top / "docs" / "jira-approval.md"), "content": ""}))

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
        (created,) = matchers("PostToolUse", "created")
        for tool in ("mcp__atlassian__jira_create_issue", "mcp__github-example__issue_write"):
            self.assertTrue(re.fullmatch(created, tool), tool)
        self.assertFalse(re.fullmatch(created, "mcp__atlassian__jira_update_issue"))
        (guard,) = matchers("PreToolUse", "guard")
        for tool in ("Bash", "Write", "Edit", "MultiEdit", "NotebookEdit", "AskUserQuestion"):
            self.assertTrue(re.fullmatch(guard, tool), tool)
        self.assertFalse(re.fullmatch(guard, "Read"))


if __name__ == "__main__":
    unittest.main()
