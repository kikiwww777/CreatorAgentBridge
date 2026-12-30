import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import agent_bridge as b


def creator(i):
    return dict(creatorId=str(i), email=f"{i}@example.org", platform="TikTok",
                region="US", language="en", name="Mia", skinTone="A", gender="F",
                followers=10, avgViews=5, hasContact=True)


class Bridge(unittest.TestCase):
    def setUp(self):
        self.project = dict(projectId="P", expired=False, existing={})
        self.data = json.loads((b.HERE/"fixtures"/"fixtures.json").read_text(encoding="utf8"))
        self.call = b.mock_server(self.project, [creator(1)], {})

    def plan(self, *rows):
        return b.plan_invite_batch(list(rows), self.project)

    def test_default(self):
        self.assertEqual(b.filter_creators([creator(1), dict(creator(2), platform="X")], {}), [creator(1)])

    def test_strict_contact(self):
        for flag in (1, None, False, "true"):
            self.assertFalse(b.filter_creators([dict(creator(1), hasContact=flag)], {}))

    def test_dimensions(self):
        for key in b.FIELDS:
            self.assertFalse(b.filter_creators([creator(1)], {key: "other"}))

    def test_bounds(self):
        for p, n in (("follower", 10), ("avgViews", 5)):
            self.assertTrue(b.filter_creators([creator(1)], {p+"Min": n, p+"Max": n}))
            self.assertFalse(b.filter_creators([creator(1)], {p+"Min": n+1}))
            self.assertFalse(b.filter_creators([creator(1)], {p+"Max": n-1}))

    def test_keyword(self):
        self.assertEqual(self.call("screen_creators", dict(mode="keyword", aiQuery="MI")), ["1"])

    def test_invalid_criteria(self):
        for x in [dict(mode="keyword"), dict(aiQuery="xyz"), dict(avgViewsMin=3, avgViewsMax=1),
                  dict(followerMin=True), dict(balance=123), dict(hasContact=False)]:
            with self.assertRaises(ValueError):
                self.call("screen_creators", x)

    def test_stable(self):
        x, y = creator(1), dict(creator(1), name="Z")
        self.assertEqual(b.filter_creators([creator(2), y, x], {}), [y, x, creator(2)])

    def test_no_email(self):
        for email in ("", None, "not-a-mail"):
            self.assertEqual(self.plan(dict(creator(1), email=email))[0]["reason"], "no_email")

    def test_expired(self):
        self.project["expired"] = True
        self.assertEqual(self.plan(creator(1))[0]["reason"], "project_expired")

    def test_duplicate_id(self):
        self.assertEqual(self.plan(creator(1), creator(1))[1]["reason"], "duplicate_in_request")

    def test_duplicate_email(self):
        self.assertEqual(self.plan(creator(1), dict(creator(2), email=" 1@EXAMPLE.org "))[1]["reason"], "duplicate_email")

    def test_existing(self):
        self.project["existing"] = {"1":"sent", "2":"queued"}
        self.assertEqual([r["status"] for r in self.plan(creator(1), creator(2))], ["duplicate"]*2)

    def test_bad_existing_isolated(self):
        self.project["existing"] = {"1":"unverified"}
        self.assertEqual([r["status"] for r in self.plan(creator(1), creator(2))], ["failed", "planned"])

    def test_limit(self):
        rows = self.plan(creator(0), *map(creator, range(201)))
        self.assertEqual(sum(r["status"] == "planned" for r in rows), 200)
        self.assertEqual(rows[-1]["reason"], "batch_limit")

    def test_input_limit(self):
        self.assertEqual(len(self.plan(*[creator(1)]*1000)), 1000)
        with self.assertRaises(ValueError):
            self.plan(*[creator(1)]*1001)

    def test_no_email_exposure(self):
        rows = self.call("plan_invite_batch", dict(projectId="P", creatorIds=["1"]))
        self.assertNotIn("@", str(rows))
        self.assertEqual(rows[0]["status"], "planned")

    def test_injection(self):
        with self.assertRaises(ValueError):
            self.call("plan_invite_batch", dict(projectId="P", creatorIds=["1"], email="a@example.org"))

    def test_draft_forbidden(self):
        for k in ("threadVersion", "idempotencyKey", "brandId"):
            with self.assertRaises(ValueError):
                self.call("draft_negotiation", {"threadId":"T", k:1})

    def test_no_write(self):
        with self.assertRaises(PermissionError):
            self.call("send", {})

    def test_alignment(self):
        self.assertTrue(b.check_negotiation_items([1], ["video"]))
        self.assertFalse(b.check_negotiation_items([], ["video"]))
        self.assertFalse(b.check_negotiation_items("x", ["video"]))

    def test_queue(self):
        self.assertNotIn("已发送", str(b.interpret(dict(status="queued"))))

    def test_budget(self):
        self.assertIn("需重试", str(b.interpret(self.data["results"][3])))

    def test_no_false_success(self):
        for row in self.data["results"]:
            if row["status"] != "sent":
                self.assertNotIn("已发送", str(b.interpret(row)))

    def test_http(self):
        rows, logs = b.workflow(self.data)
        for i, (code, category) in enumerate([(429,4),(401,3),(403,3)], 1):
            self.assertIn(f"responses/R{i} HTTP_{code}", logs)
            self.assertEqual(dict(rows)[f"responses/R{i}"]["category"], b.CATEGORIES[category])

    def test_isolation(self):
        rows, logs = b.workflow(self.data)
        self.assertIn("responses-4 invalid_json", logs)
        self.assertIn("thread-3 missing_field", logs)
        self.assertIn("responses/R5", dict(rows))

    def test_bad_selection(self):
        self.data["selection"] = [None, "C8"]
        self.assertIn("P1/2/C8", dict(b.workflow(self.data)[0]))

    def test_redaction(self):
        self.data["responses"][1]["body"] = "private-marker"
        rows, logs = b.workflow(self.data)
        output = b.render(rows)+str(logs)
        self.assertNotIn("private-marker", output)
        self.assertNotIn("@", output)

    def test_repeat(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            target = Path(folder)
            def generate():
                b.run(b.HERE/"fixtures"/"fixtures.json", [target])
                return (target/"report.md").read_bytes()
            self.assertEqual(generate(), generate())

    def test_broken_file(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            target = Path(folder)
            path = target/"bad.json"
            path.write_text("{")
            self.assertEqual(b.run(path, [target]), 2)
            self.assertIn("invalid_json", (target/"errors.log").read_text())


try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


@unittest.skipUnless(Draft202012Validator, "optional jsonschema dependency")
class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = (b.HERE.parent/"answer.md").read_text(encoding="utf8")
        blocks = [json.loads(part.split("```")[0]) for part in doc.split("```json")[1:]]
        cls.schemas = [Draft202012Validator(schema) for schema in blocks[:4]]
        cls.examples = blocks[4:]

    def test_definitions(self):
        self.assertEqual(len(self.schemas), 4)
        for validator in self.schemas:
            validator.check_schema(validator.schema)

    def test_tool_inputs(self):
        screen, plan, draft, _ = self.schemas
        screen.validate({"mode":"keyword", "aiQuery":"Mia"})
        self.assertFalse(screen.is_valid({"mode":"keyword"}))
        p = {"creatorIds":["C1"], "projectId":"P1"}
        plan.validate(p)
        self.assertFalse(plan.is_valid(dict(p, email="x@example.org")))
        draft.validate({"threadId":"T1"})
        for field in ("idempotencyKey", "threadVersion"):
            self.assertFalse(draft.is_valid({"threadId":"T1", field:1}))

    def test_workflow_and_examples(self):
        self.assertEqual(len(self.examples), 2)
        for case in self.examples:
            self.schemas[3].validate(case["expected"])
        data = json.loads((b.HERE/"fixtures"/"fixtures.json").read_text(encoding="utf8"))
        for _, decision in b.workflow(data)[0]:
            self.schemas[3].validate(decision)


if __name__ == "__main__":
    unittest.main()
