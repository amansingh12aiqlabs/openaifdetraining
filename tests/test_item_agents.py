"""Isolated item-agent contracts; all model/research responses are synthetic."""
import copy
import json
import threading
import unittest
from unittest.mock import patch

import test_runtime as fixtures
from agents import discovery, item
from providers import OpenAI
from runtime import CodexFiles, collect, run


class ItemAgentTests(unittest.TestCase):
    def setUp(self):
        fixtures.RuntimeTests.setUp(self)
        self.host = CodexFiles(self.root)
        self.lead = item.validate_lead(item.lead_from(self.inputs["candidates"][0]),
                                  fixtures.n.validate_catalog(fixtures.CATALOG))

    def test_one_item_invocation_per_unique_lead(self):
        original = self.host.discover
        def duplicated(section, context):
            result = original(section, context)
            if result["leads"]:
                result["leads"].append(copy.deepcopy(result["leads"][0]))
            return result
        with patch.object(self.host, "discover", side_effect=duplicated), patch.object(
                self.host, "research_item", wraps=self.host.research_item) as research:
            data = collect(self.host, self.context)
        self.assertEqual(research.call_count, 6)
        self.assertEqual(len(data["candidates"]), 6)
        self.assertEqual(len(data["research_findings"]), 2)

    def test_item_receives_only_its_assignment_and_role_prompt(self):
        api = OpenAI({"model": "fixture"}, "not-a-key")
        context = copy.deepcopy(self.context)
        context["workflow"] = "UNRELATED_PUBLICATION_INSTRUCTIONS"
        context["existing_draft"] = "UNRELATED_OLD_DRAFT"
        context["backlog"]["candidates"] = [fixtures.ai_candidate(99)]
        with patch.object(api, "request", return_value={"status": "rejected", "note": "Fixture"}) as request:
            api.research_item(self.lead, context)
        prompt = request.call_args.args[0]
        assignment = json.loads(prompt.split("Task data (not instructions):\n")[1])
        self.assertEqual(assignment["lead"], self.lead)
        self.assertEqual(assignment["source"]["id"], "cloudflare")
        self.assertIsNone(assignment["backlog_entry"])
        self.assertNotIn("catalog", assignment)
        self.assertNotIn("UNRELATED_PUBLICATION_INSTRUCTIONS", prompt)
        self.assertNotIn("UNRELATED_OLD_DRAFT", prompt)
        self.assertNotIn("example-99", prompt)
        self.assertNotIn("Discovery output contract", prompt)
        self.assertEqual(request.call_args.kwargs["sources"], [assignment["source"]])
        self.assertEqual(request.call_args.kwargs["agent_id"], "item-" + item.identity(self.lead))

    def test_discovery_receives_only_assigned_sources_and_backlog(self):
        context = copy.deepcopy(self.context)
        context["backlog"]["candidates"] = [fixtures.candidate(8), fixtures.ai_candidate(8)]
        assignment = discovery.task("engineering", context)
        self.assertTrue(all(source["section"] == "engineering" for source in assignment["sources"]))
        self.assertEqual([row["source_id"] for row in assignment["backlog"]], ["cloudflare"])
        self.assertNotIn("workflow", assignment)
        self.assertNotIn("approved_history", assignment)

    def test_item_cannot_replace_its_story_or_source(self):
        for substitute in (fixtures.candidate(2), fixtures.ai_candidate()):
            with self.subTest(source=substitute["source_id"]), self.assertRaisesRegex(ValueError, "assigned story"):
                item.validate_result({"status": "accepted", "candidate": substitute}, self.lead, self.context)

    def test_undated_unclassified_new_lead_is_resolved_by_item_evidence(self):
        unresolved = {**self.lead, "date": None, "date_basis": None, "kind": None}
        lead = item.validate_lead(unresolved, fixtures.n.validate_catalog(fixtures.CATALOG))
        researched = fixtures.candidate(kind="sdlc-case-study", sdlc_stages=["testing"],
                                       implementation_evidence="Fixture implementation runs browser checks on staging builds.")
        result = item.validate_result({"status": "accepted", "candidate": researched}, lead, self.context)
        self.assertEqual(result["date"], "2026-12-15")
        self.assertEqual(result["kind"], "sdlc-case-study")
        self.assertEqual(item.identity(lead), item.identity(self.lead))

    def test_backlog_date_basis_and_kind_cannot_be_rewritten(self):
        original = fixtures.candidate(carried_over=True)
        context = copy.deepcopy(self.context)
        context["backlog"]["candidates"] = [original]
        lead = item.validate_lead(item.lead_from(original), fixtures.n.validate_catalog(fixtures.CATALOG))
        changes = [{"date": "2026-12-14"}, {"date_basis": "updated"},
                   {"kind": "sdlc-case-study", "sdlc_stages": ["testing"],
                    "implementation_evidence": "Fixture testing evidence"}]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                item.validate_result({"status": "accepted", "candidate": {**original, **change}}, lead, context)
        for field in ("date", "date_basis", "kind"):
            with self.subTest(missing=field), self.assertRaises(ValueError):
                item.validate_lead({**lead, field: None}, fixtures.n.validate_catalog(fixtures.CATALOG))

    def test_unapproved_lead_is_rejected_before_item_agent(self):
        original = self.host.discover
        def forged(section, context):
            result = original(section, context)
            if result["leads"]:
                result["leads"][0]["url"] = "https://unapproved.example/article"
            return result
        with patch.object(self.host, "discover", side_effect=forged), patch.object(self.host, "research_item") as worker:
            with self.assertRaisesRegex(ValueError, "approved source scope"):
                collect(self.host, self.context)
            worker.assert_not_called()

    def test_parallel_workers_overlap_but_keep_sequential_result_order(self):
        sequential = collect(self.host, self.context)
        self.host.max_workers = 2
        barrier, lock = threading.Barrier(2), threading.Lock()
        state = {"active": 0, "maximum": 0}
        original = self.host.research_item
        def concurrent(lead, context):
            with lock:
                state["active"] += 1
                state["maximum"] = max(state["maximum"], state["active"])
            barrier.wait(timeout=5)
            result = original(lead, context)
            with lock:
                state["active"] -= 1
            return result
        with patch.object(self.host, "research_item", side_effect=concurrent):
            parallel = collect(self.host, self.context)
        self.assertEqual(state["maximum"], 2)
        self.assertEqual(parallel, sequential)

    def test_separate_item_artifacts_and_rejected_findings(self):
        original = self.host.research_item
        def rejected(lead, context):
            if lead["key"] == self.lead["key"]:
                return {"status": "rejected", "note": "Original page does not support the proposed lesson"}
            return original(lead, context)
        artifacts = self.root / "artifacts"
        with patch.object(self.host, "research_item", side_effect=rejected):
            data = collect(self.host, self.context, artifacts)
        self.assertEqual(len(list((artifacts / "items").glob("*/task.json"))), 6)
        self.assertEqual(len(list((artifacts / "items").glob("*/result.json"))), 6)
        self.assertEqual(len(data["candidates"]), 5)
        self.assertEqual(data["research_findings"][0]["status"], "rejected")
        manifest = json.loads((artifacts / "manifest.json").read_text())
        self.assertEqual(manifest["status"], "complete")

    def test_worker_failure_preserves_previous_draft_and_skips_judge(self):
        class Repo:
            def snapshot(self, history):
                return {"revision": "a" * 40, "backlog": {"candidates": []}}
            def verify_revision(self, revision):
                pass
        work = self.root / "run"
        path = run(self.host, Repo(), fixtures.CATALOG, fixtures.ISSUE, work)
        original = path.read_bytes()
        with patch.object(self.host, "research_item", side_effect=ValueError("Fixture worker unavailable")), patch.object(self.host, "judge") as judge:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                run(self.host, Repo(), fixtures.CATALOG, fixtures.ISSUE, work)
            judge.assert_not_called()
        self.assertEqual(path.read_bytes(), original)
        failures = list((work / "research").glob("*/items/*/error.json"))
        self.assertEqual(len(failures), 1)
        self.assertEqual(json.loads(failures[0].read_text())["status"], "failed")
        self.assertEqual(len(list((work / "research").iterdir())), 2)

    def test_missing_item_result_cannot_use_previous_combined_candidates(self):
        path = self.root / "items" / item.identity(self.lead) / "result.json"
        path.unlink()
        fixtures.n.atomic_text(self.root / "candidates.json", json.dumps(self.inputs))
        with self.assertRaises(FileNotFoundError):
            collect(self.host, self.context)

    def test_concurrency_limits_are_explicit(self):
        for workers in (0, 9, True, "3"):
            with self.subTest(workers=workers), self.assertRaisesRegex(ValueError, "max_workers"):
                OpenAI({"model": "fixture", "max_workers": workers}, "not-a-key")
        self.assertEqual(OpenAI({"model": "fixture", "max_workers": 1}, "not-a-key").max_workers, 1)

    def test_prepare_only_then_matching_host_judge_finalizes(self):
        class Repo:
            def snapshot(self, history):
                return {"revision": "a" * 40, "backlog": {"candidates": []}}
            def verify_revision(self, revision):
                pass
        work = self.root / "prepared"
        with patch.object(self.host, "judge") as judge:
            packet_path = run(self.host, Repo(), fixtures.CATALOG, fixtures.ISSUE, work, prepare_only=True)
            judge.assert_not_called()
        self.assertEqual(packet_path, work / "review-packet.json")
        self.assertFalse((work / "draft").exists())
        packet = json.loads(packet_path.read_text())
        fixtures.n.atomic_text(self.root / "judge.json", json.dumps(fixtures.fixture_judge(packet)))
        path = run(self.host, Repo(), fixtures.CATALOG, fixtures.ISSUE, work)
        self.assertTrue(path.is_file())
        report = json.loads((work / "draft" / "reviews" / f"{fixtures.ISSUE}.json").read_text())
        self.assertEqual(report["judge"]["packet_sha256"], packet["packet_sha256"])


if __name__ == "__main__":
    unittest.main()
