"""The two block steps: ``loop`` repeats the steps after it once per item, ``parallel`` runs them together."""

from __future__ import annotations

import time
import unittest

from tests.helpers import Harness


class Blocks(unittest.TestCase):
    def setUp(self) -> None:
        self.h = Harness()
        self.ws = self.h.setup_workspace()

    def tearDown(self) -> None:
        self.h.close()

    def create(self, steps: list, trigger: dict | None = None) -> dict:
        return self.h.api("POST", f"/api/w/{self.ws}/workflows", json={
            "name": "Per invoice", "definition": {"trigger": trigger or {"type": "manual"}, "steps": steps},
            "enabled": True})

    def bad(self, steps: list) -> str:
        """Refused when it is saved: 422 where the shape itself is wrong, 400 where a field is still empty."""
        r = self.h.client.post(f"/api/w/{self.ws}/workflows", json={
            "name": "x", "definition": {"trigger": {"type": "manual"}, "steps": steps}, "enabled": True})
        self.assertIn(r.status_code, (400, 422), r.text)
        return r.text

    def fire(self, wf: dict, body: dict) -> dict:
        """Start it through its webhook, which is the one trigger that can carry a list. The harness's own client
        sends the event, with the hook's secret in place of its session: a second client would run the request
        on an event loop that ends with it, and a step that waits for anything (a tool, the assistant) would
        never come back. Who may call a hook is test_workflow_more's subject, not this file's."""
        hook = self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/webhook")
        r = self.h.client.post(f"/api/hooks/workflows/{wf['id']}", json=body,
                               headers={"authorization": f"Bearer {hook['secret']}"})
        self.assertEqual(r.status_code, 202, r.text)
        return self.h.wait_workflow(r.json()["run_id"])

    def notes(self) -> list[str]:
        return [n["title"] for n in self.h.api("GET", f"/api/w/{self.ws}/notifications")["items"]]

    # -- loop ------------------------------------------------------------------------------------
    def test_a_loop_repeats_the_steps_inside_it_once_per_item(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me",
             "message": "{{loop.number}}/{{loop.count}}: {{loop.item.ref}}"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "all done"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": [{"ref": "A"}, {"ref": "B"}, {"ref": "C"}]})
        self.assertEqual(run["status"], "done", run)
        titles = self.notes()
        for want in ("Per invoice: 1/3: A", "Per invoice: 2/3: B", "Per invoice: 3/3: C", "Per invoice: all done"):
            self.assertIn(want, titles)
        self.assertEqual(sum(t.startswith("Per invoice: all done") for t in titles), 1)  # the step after runs once
        each = run["context"]["steps"]["each"]
        self.assertEqual(each["output"], "3 items")
        self.assertEqual(each["data"]["count"], 3)
        self.assertEqual([r["tell"] for r in each["data"]["results"]], ["1/3: A", "2/3: B", "3/3: C"])
        self.assertEqual([x["step"] for x in run["log"]].count("tell"), 3)

    def test_an_empty_list_skips_the_steps_inside_the_loop(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "never"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "nothing to do"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": []})
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"], {"output": "0 items", "data": {"count": 0, "results": []}})
        self.assertNotIn("tell", [x["step"] for x in run["log"]])
        self.assertIn("Per invoice: nothing to do", self.notes())

    def test_a_long_list_is_cut_to_max_items(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1,
             "max_items": 2},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "{{loop.item}}"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": ["a", "b", "c", "d"]})
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 2)
        self.assertIn("only the first 2 are used", " ".join(x["message"] for x in run["log"]))

    def test_an_approval_inside_a_loop_is_asked_once_per_item(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "ok", "name": "Sign off", "type": "approval", "message": "Pay {{loop.item}}?"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "paid"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": ["first", "second"]})
        self.assertEqual(run["status"], "waiting_approval", run)
        seen = []
        for _ in range(2):
            appr = self.h.api("GET", f"/api/w/{self.ws}/approvals")[0]
            seen.append(appr["summary"])
            self.h.api("POST", f"/api/w/{self.ws}/approvals/{appr['id']}/decide", json={"approve": True})
            run = self.h.wait_workflow(run["id"], {"waiting_approval", "done", "failed"})
        self.assertEqual(seen, ["Per invoice: Pay first?", "Per invoice: Pay second?"])
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 2)
        self.assertEqual(sum(t == "Per invoice: paid" for t in self.notes()), 1)

    def test_an_assistant_step_inside_a_loop_runs_once_per_item(self) -> None:
        """Here the list is a tool's own output: calc_variance answers one row per line."""
        self.h.llm.script = ["Checked first.", "Checked second."]
        wf = self.create([
            {"id": "var", "name": "Variance", "type": "tool", "tool": "calc_variance",
             "arguments": {"lines": [{"name": "Rent", "actual": 10, "budget": 8},
                                     {"name": "Fuel", "actual": 4, "budget": 5}]}},
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{steps.var.data}}", "body": 1},
            {"id": "ask", "name": "Ask", "type": "agent", "prompt": "Check {{loop.item.0}} ({{loop.number}})."},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me",
             "message": "{{steps.each.data.count}} checked"}])
        run = self.h.wait_workflow(self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/run",
                                              json={"input": ""})["run_id"], {"done", "failed", "stopped"})
        self.assertEqual(run["status"], "done", run)
        asked = [c["messages"][-1]["content"] for c in self.h.llm.calls]
        self.assertEqual(asked, ["Check Rent (1).", "Check Fuel (2)."])
        self.assertEqual([r["ask"] for r in run["context"]["steps"]["each"]["data"]["results"]],
                         ["Checked first.", "Checked second."])
        self.assertIn("Per invoice: 2 checked", self.notes())

    def run_by_hand(self, wf: dict, text: str = "", until: set[str] | None = None) -> dict:
        rid = self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/run", json={"input": text})["run_id"]
        return self.h.wait_workflow(rid, until or {"done", "failed", "stopped", "waiting_approval"})

    def test_a_loop_reads_a_list_the_assistant_wrote_as_text(self) -> None:
        self.h.llm.script = ['["Rent", "Fuel"]']
        wf = self.create([
            {"id": "ask", "name": "Ask", "type": "agent", "prompt": "Name the two largest costs as a JSON list."},
            {"id": "each", "name": "Per cost", "type": "loop", "over": "{{steps.ask.output}}", "body": 1},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "cost {{loop.item}}"}])
        run = self.run_by_hand(wf, until={"done", "failed"})
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 2)
        self.assertIn("Per invoice: cost Rent", self.notes())
        self.assertIn("Per invoice: cost Fuel", self.notes())

    def test_a_loop_over_what_is_not_a_list_stops_the_run_or_is_passed_over(self) -> None:
        steps = [
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.text}}", "body": 1},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "never {{loop.item}}"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "went on"}]
        run = self.run_by_hand(self.create(steps), "three invoices")
        self.assertEqual(run["status"], "failed", run)
        self.assertIn("is text, not a list", run["error"])
        steps[0] = {**steps[0], "on_error": "continue"}
        run = self.run_by_hand(self.create(steps), "three invoices")
        self.assertEqual(run["status"], "done", run)
        self.assertIn("not a list", run["context"]["steps"]["each"]["error"])
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 0)
        titles = self.notes()
        self.assertIn("Per invoice: went on", titles)
        self.assertFalse([t for t in titles if "never" in t])

    def test_a_step_skipped_for_one_item_does_not_show_what_it_produced_for_the_last(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 2},
            {"id": "check", "name": "Large?", "type": "condition", "left": "{{loop.item.n}}", "op": "gt", "right": "1",
             "on_false": "skip_next"},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "large {{loop.item.n}}"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "closed"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": [{"n": 5}, {"n": 0}, {"n": 7}]})
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"]["data"]["results"],
                         [{"check": "True", "tell": "large 5"}, {"check": "False", "tell": ""},
                          {"check": "True", "tell": "large 7"}])
        titles = self.notes()
        self.assertEqual(sum("large" in t for t in titles), 2)
        self.assertEqual(sum(t == "Per invoice: closed" for t in titles), 1)

    def test_the_timeline_says_how_many_items_a_step_ran_for_and_does_not_call_them_tries(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "{{loop.item}}"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "end"}],
            {"type": "webhook"})
        rows = {r["id"]: r for r in self.fire(wf, {"rows": ["a", "b", "c"]})["timeline"]}
        self.assertEqual((rows["tell"]["runs"], rows["tell"]["attempts"], rows["tell"]["status"]), (3, 1, "done"))
        self.assertEqual((rows["each"]["runs"], rows["each"]["status"], rows["each"]["output"]), (None, "done", "3 items"))
        self.assertEqual((rows["after"]["runs"], rows["after"]["attempts"]), (None, 1))

    def test_a_run_waiting_inside_a_loop_stops_when_the_workflow_is_changed_under_it(self) -> None:
        tell = {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "paid"}
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "ok", "name": "Sign off", "type": "approval", "message": "Pay {{loop.item}}?"}, tell],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": ["first", "second"]})
        self.assertEqual(run["status"], "waiting_approval", run)
        self.h.api("PUT", f"/api/w/{self.ws}/workflows/{wf['id']}", json={
            "name": "Per invoice", "enabled": True, "definition": {"trigger": {"type": "webhook"}, "steps": [
                {"id": "ok", "name": "Sign off", "type": "approval", "message": "Pay?"}, tell]}})
        appr = self.h.api("GET", f"/api/w/{self.ws}/approvals")[0]
        self.h.api("POST", f"/api/w/{self.ws}/approvals/{appr['id']}/decide", json={"approve": True})
        run = self.h.wait_workflow(run["id"], {"done", "failed"})
        self.assertEqual(run["status"], "failed", run)
        self.assertIn("changed while this run was inside a loop", run["error"])
        self.assertNotIn("Per invoice: paid", self.notes())

    def test_a_run_interrupted_inside_a_loop_picks_up_the_next_item_when_the_engine_starts_again(self) -> None:
        wf = self.create([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "ok", "name": "Sign off", "type": "approval", "message": "Pay {{loop.item}}?"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "paid"}],
            {"type": "webhook"})
        run = self.fire(wf, {"rows": ["first", "second"]})
        self.assertEqual(run["status"], "waiting_approval", run)
        # the row as the engine leaves it when it stops between two steps: the first item's step is behind it, the
        # run is still marked running, and nothing of the loop is held anywhere but in this row
        self.h.engine.db.execute("UPDATE workflow_runs SET status = 'running', step_index = 2 WHERE id = ?",
                                 (run["id"],))
        self.h.client.portal.call(self.h.engine.workflows.resume_interrupted)
        deadline = time.time() + 10
        while time.time() < deadline:
            run = self.h.api("GET", f"/api/w/{self.ws}/workflow-runs/{run['id']}")
            if run["status"] == "waiting_approval" and run["context"]["loop"]["i"] == 1:
                break
            time.sleep(0.05)
        self.assertEqual((run["status"], run["context"]["loop"]["item"]), ("waiting_approval", "second"), run)
        second = [a for a in self.h.api("GET", f"/api/w/{self.ws}/approvals") if a["summary"].endswith("Pay second?")]
        self.assertEqual(len(second), 1)
        self.h.api("POST", f"/api/w/{self.ws}/approvals/{second[0]['id']}/decide", json={"approve": True})
        run = self.h.wait_workflow(run["id"], {"done", "failed"})
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 2)
        self.assertEqual(len(run["context"]["steps"]["each"]["data"]["results"]), 2)
        self.assertEqual(sum(t == "Per invoice: paid" for t in self.notes()), 1)

    def test_a_tool_that_writes_inside_a_loop_asks_for_each_item(self) -> None:
        """A loop is not a way round an approval: the tool waits for a person once per item, and a rejection at
        any item ends the run there."""
        steps = [
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 1},
            {"id": "msg", "name": "Ping", "type": "tool", "tool": "message_colleague",
             "arguments": {"member": "me@this-computer.local", "message": "Close {{loop.item}} starts tomorrow"}},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "all sent"}]
        run = self.fire(self.create(steps, {"type": "webhook"}), {"rows": ["A", "B"]})
        seen = []
        for _ in range(2):
            self.assertEqual(run["status"], "waiting_approval", run)
            pending = [a for a in self.h.api("GET", f"/api/w/{self.ws}/approvals") if a["status"] == "pending"]
            self.assertEqual(len(pending), 1)
            seen.append(pending[0]["summary"])
            self.h.api("POST", f"/api/w/{self.ws}/approvals/{pending[0]['id']}/decide", json={"approve": True})
            run = self.h.wait_workflow(run["id"], {"waiting_approval", "done", "failed"})
        self.assertIn("Close A starts tomorrow", seen[0])
        self.assertIn("Close B starts tomorrow", seen[1])
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(len(run["context"]["steps"]["each"]["data"]["results"]), 2)
        self.assertIn("Per invoice: all sent", self.notes())
        # and a rejection at the first item: nothing is sent for the second, the step after never runs
        run = self.fire(self.create(steps, {"type": "webhook"}), {"rows": ["C", "D"]})
        pending = [a for a in self.h.api("GET", f"/api/w/{self.ws}/approvals") if a["status"] == "pending"]
        self.h.api("POST", f"/api/w/{self.ws}/approvals/{pending[0]['id']}/decide", json={"approve": False})
        run = self.h.wait_workflow(run["id"], {"rejected", "done", "failed"})
        self.assertEqual(run["status"], "rejected", run)
        self.assertFalse([a for a in self.h.api("GET", f"/api/w/{self.ws}/approvals") if a["status"] == "pending"])
        self.assertEqual(sum(t == "Per invoice: all sent" for t in self.notes()), 1)

    def test_what_the_largest_loop_stores_stays_small(self) -> None:
        """The limit of 1,000 steps in one loop rests on this: a run's log and context are rewritten at every
        step, so what a loop adds to them is what a long one costs. 200 items through 5 steps, plain arithmetic."""
        steps = [{"id": "rows", "name": "Rows", "type": "tool", "tool": "calc_variance", "arguments": {
                      "lines": [{"name": f"Line {i}", "actual": 100 + i, "budget": 90} for i in range(200)]}},
                 {"id": "each", "name": "Per row", "type": "loop", "over": "{{steps.rows.data}}", "body": 5,
                  "max_items": 200}]
        steps += [{"id": f"tax{b}", "name": f"Tax {b}", "type": "tool", "tool": "calc_sales_tax",
                   "arguments": {"amount": "{{loop.item.1}}", "rate": 0.15, "amount_includes_tax": False}}
                  for b in range(5)]
        wf = self.create(steps)
        rid = self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/run", json={"input": ""})["run_id"]
        run = self.h.wait_workflow(rid, {"done", "failed"}, timeout=120)
        self.assertEqual(run["status"], "done", run.get("error"))
        self.assertEqual(run["context"]["steps"]["each"]["data"]["count"], 200)
        self.assertEqual(sum(1 for e in run["log"] if e["step"].startswith("tax")), 1000)
        size = self.h.engine.db.one("SELECT length(log) AS log, length(context) AS context FROM workflow_runs "
                                    "WHERE id = ?", (rid,))
        self.assertLess(size["log"], 200 * 1024)        # 123 KB when this was written
        self.assertLess(size["context"], 100 * 1024)    # 60 KB

    # -- parallel --------------------------------------------------------------------------------
    def test_parallel_runs_its_steps_together_and_the_run_carries_on(self) -> None:
        wf = self.create([
            {"id": "both", "name": "Two sums", "type": "parallel", "body": 2},
            {"id": "a", "name": "A", "type": "tool", "tool": "calc_npv_irr",
             "arguments": {"cashflows": [-1000, 600, 600], "discount_rate": 0.05}},
            {"id": "b", "name": "B", "type": "tool", "tool": "calc_npv_irr",
             "arguments": {"cashflows": [-500, 400, 400], "discount_rate": 0.05}},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me",
             "message": "{{steps.a.data.npv}} and {{steps.b.data.npv}}"}])
        run = self.h.wait_workflow(self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/run",
                                              json={"input": ""})["run_id"])
        self.assertEqual(run["status"], "done", run)
        self.assertEqual(run["context"]["steps"]["both"]["output"], "2 of 2 finished")
        self.assertEqual(run["context"]["steps"]["both"]["data"]["steps"], ["a", "b"])
        self.assertAlmostEqual(run["context"]["steps"]["a"]["data"]["npv"], 115.65, places=1)
        self.assertAlmostEqual(run["context"]["steps"]["b"]["data"]["npv"], 243.76, places=1)
        self.assertTrue(self.notes()[0].startswith("Per invoice: 115.6"), self.notes()[0])

    def test_one_failure_beside_the_others_fails_the_run_unless_the_step_continues(self) -> None:
        steps = [
            {"id": "both", "name": "Two", "type": "parallel", "body": 2},
            {"id": "bad", "name": "Missing file", "type": "file", "file_id": "file_nothing", "action": "refresh"},
            {"id": "good", "name": "Tell", "type": "notify", "recipients": "me", "message": "ok"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me", "message": "never"}]
        wf = self.create(steps)
        run = self.h.wait_workflow(self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf['id']}/run",
                                              json={"input": ""})["run_id"])
        self.assertEqual(run["status"], "failed", run)
        self.assertEqual(run["context"]["steps"]["both"]["data"]["failed"], 1)
        self.assertEqual(run["context"]["steps"]["good"]["output"], "ok")   # the other one still ran
        self.assertNotIn("Per invoice: never", self.notes())
        steps[1] = {**steps[1], "on_error": "continue"}
        wf2 = self.create(steps)
        run = self.h.wait_workflow(self.h.api("POST", f"/api/w/{self.ws}/workflows/{wf2['id']}/run",
                                              json={"input": ""})["run_id"])
        self.assertEqual(run["status"], "done", run)
        self.assertTrue(run["context"]["steps"]["bad"]["error"])
        self.assertIn("Per invoice: never", self.notes())

    def test_a_block_set_to_continue_carries_on_past_a_step_that_stops(self) -> None:
        wf = self.create([
            {"id": "both", "name": "Two", "type": "parallel", "body": 2, "on_error": "continue"},
            {"id": "bad", "name": "Missing file", "type": "file", "file_id": "file_nothing", "action": "refresh"},
            {"id": "good", "name": "Tell", "type": "notify", "recipients": "me", "message": "ok"},
            {"id": "after", "name": "After", "type": "notify", "recipients": "me",
             "message": "after: {{steps.both.error}}"}])
        run = self.run_by_hand(wf)
        self.assertEqual(run["status"], "done", run)
        both = run["context"]["steps"]["both"]
        self.assertEqual((both["output"], both["data"]["failed"]), ("1 of 2 finished", 1))
        self.assertTrue(both["error"])
        self.assertTrue([t for t in self.notes() if t.startswith("Per invoice: after: ") and len(t) > 25])

    def test_a_tool_that_needs_an_approval_does_not_run_beside_others(self) -> None:
        wf = self.create([
            {"id": "both", "name": "Two", "type": "parallel", "body": 2},
            {"id": "msg", "name": "Ping", "type": "tool", "tool": "message_colleague",
             "arguments": {"member": "me@this-computer.local", "message": "Close starts tomorrow"}},
            {"id": "good", "name": "Tell", "type": "notify", "recipients": "me", "message": "ok"}])
        run = self.run_by_hand(wf)
        self.assertEqual(run["status"], "failed", run)
        self.assertIn("needs an approval", run["error"])
        self.assertEqual(self.h.api("GET", f"/api/w/{self.ws}/approvals"), [])   # and none was asked for

    # -- what a block may not be -----------------------------------------------------------------
    def test_a_block_is_checked_when_the_workflow_is_saved(self) -> None:
        tell = {"id": "tell", "name": "Tell", "type": "notify", "recipients": "me", "message": "x"}
        self.assertIn("only 1 follow", self.bad([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 2}, tell]))
        self.assertIn("cannot hold another", self.bad([
            {"id": "outer", "name": "Outer", "type": "loop", "over": "{{trigger.data.rows}}", "body": 2},
            {"id": "inner", "name": "Inner", "type": "loop", "over": "{{loop.item.lines}}", "body": 1}, tell]))
        self.assertIn("may only be tool, file or notify", self.bad([
            {"id": "both", "name": "Two", "type": "parallel", "body": 2},
            {"id": "ok", "name": "Sign off", "type": "approval", "message": "?"}, tell]))
        self.assertIn("say which list to repeat over", self.bad([
            {"id": "each", "name": "Per row", "type": "loop", "over": "", "body": 1}, tell]))
        self.assertIn("one loop runs at most 1000", self.bad([
            {"id": "each", "name": "Per row", "type": "loop", "over": "{{trigger.data.rows}}", "body": 3,
             "max_items": 500}, tell, {**tell, "id": "t2"}, {**tell, "id": "t3"}]))
