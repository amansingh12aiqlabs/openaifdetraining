"""Synthetic contract tests; these do not claim live LLM or source verification."""
import copy
import io
from datetime import date
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_newsletter import CATALOG, ISSUE, SKILL, candidate, ai_candidate, complete_issue, data, fixture_judge, n

sys.path.insert(0, str(SKILL / "scripts"))
from runtime import CodexFiles, collect, editorial_context, review_and_finalize, run
from providers import OpenAI
from repository import GitRepository
from repository import command as git_command
from agents import item as item_agent


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.history = Path(self.temp.name)

    def packet(self, inputs=None, catalog=None):
        return n.prepare_review(inputs or data(*complete_issue()), catalog or CATALOG, self.history, ISSUE)

    def comparison(self):
        return ai_candidate(kind="model-comparison", title="Vendor test compares two model versions",
                            model_evidence={"models": [{"provider": "A", "version": "1.0"},
                                                       {"provider": "B", "version": "2.0"}],
                                            "attribution": "Publisher benchmark table", "status": "vendor",
                                            "caveats": [], "comparable": True,
                                            "evaluation": {k: "Fixture condition" for k in
                                                           ("benchmark", "dataset", "harness", "hardware", "settings")}})

    def test_watchlist_changes_coverage_and_hash(self):
        original = self.packet()
        catalog = copy.deepcopy(CATALOG)
        catalog["providers"].append({"id": "extra", "name": "Extra", "source_ids": ["swe-bench"]})
        changed = self.packet(catalog=catalog)
        self.assertIn("extra", changed["provider_coverage"])
        self.assertNotEqual(original["packet_sha256"], changed["packet_sha256"])

    def test_provider_gap_does_not_change_minimums(self):
        inputs = data(*complete_issue())
        inputs["coverage"]["meta-releases"].update(status="failed", ingestion="blocked", note="Fixture block")
        packet = self.packet(inputs)
        self.assertEqual(packet["provider_coverage"]["meta"]["status"], "failed")
        self.assertEqual(len(packet["candidates"]), 6)

    def test_provider_all_empty(self):
        inputs = data(*complete_issue())
        inputs["coverage"]["xai-releases"]["status"] = "empty"
        self.assertEqual(self.packet(inputs)["provider_coverage"]["xai"]["status"], "empty")

    def test_invalid_watchlist_reference(self):
        catalog = copy.deepcopy(CATALOG)
        catalog["providers"][0]["source_ids"] = ["unapproved"]
        with self.assertRaisesRegex(ValueError, "approved AI"):
            self.packet(catalog=catalog)

    def test_all_sdlc_stages_required(self):
        inputs = data(*complete_issue())
        del inputs["sdlc_coverage"]["maintenance"]
        with self.assertRaisesRegex(ValueError, "maintenance"):
            self.packet(inputs)

    def test_source_ingestion_and_observation_required(self):
        for changes in ({"ingestion": "unknown"}, {"observed_on": "2026-11-01"}):
            inputs = data(*complete_issue())
            inputs["coverage"]["cloudflare"].update(changes)
            with self.assertRaises(ValueError):
                self.packet(inputs)

    def test_case_study_from_ai_source_is_engineering(self):
        item = ai_candidate(7, kind="sdlc-case-study", sdlc_stages=["testing", "review"],
                            implementation_evidence="Fixture paraphrase: evaluation checks run before changes are approved.")
        checked = n.check_candidate(item, n.validate_catalog(CATALOG), ISSUE, 7)
        self.assertEqual(checked["section"], "engineering")
        with self.assertRaisesRegex(ValueError, "implementation"):
            n.check_candidate({**item, "implementation_evidence": ""}, n.validate_catalog(CATALOG), ISSUE, 7)

    def test_exact_versions_and_comparison_conditions(self):
        sources = n.validate_catalog(CATALOG)
        n.check_candidate(self.comparison(), sources, ISSUE, 7)
        item = self.comparison()
        item["model_evidence"]["models"][0]["version"] = "latest"
        with self.assertRaisesRegex(ValueError, "exact version"):
            n.check_candidate(item, sources, ISSUE, 7)
        for field in ("models", "evaluation", "attribution", "status", "caveats", "comparable"):
            item = self.comparison()
            del item["model_evidence"][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                n.check_candidate(item, sources, ISSUE, 7)

    def test_incompatible_comparison_must_remain_qualified_after_judge(self):
        item = self.comparison()
        item["model_evidence"].update(comparable=False, caveats=["Different harnesses"], qualification="Vendor test")
        inputs = data(*complete_issue()[:3], item, ai_candidate(2), ai_candidate(3))
        packet = self.packet(inputs)
        judge = fixture_judge(packet)
        n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        row = next(row for row in judge["items"] if row["key"] == item["key"])
        row["title"] = "Two models compared"
        with self.assertRaisesRegex(ValueError, "qualification"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)

    def test_unknown_conditions_need_caveats(self):
        item = self.comparison()
        item["model_evidence"]["evaluation"]["hardware"] = "not reported"
        with self.assertRaisesRegex(ValueError, "qualification"):
            n.check_candidate(item, n.validate_catalog(CATALOG), ISSUE, 7)

    def test_universal_rankings_rejected(self):
        item = self.comparison()
        item["title"] = "The best model beats all competitors"
        with self.assertRaisesRegex(ValueError, "universal"):
            n.check_candidate(item, n.validate_catalog(CATALOG), ISSUE, 7)

    def test_dated_grounded_samples_match_schema_and_sections(self):
        sample_path = SKILL.parents[2] / "docs" / "source-samples-2026-12-16.json"
        samples = json.loads(sample_path.read_text(encoding="utf-8"))
        actual = [n.check_candidate(item, n.validate_catalog(CATALOG), ISSUE, 7)["section"]
                  for item in samples["candidates"]]
        self.assertEqual(actual, ["engineering", "languages", "ai"])


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.history = self.root / "history"
        self.history.mkdir()
        self.inputs = data(*complete_issue())
        self.context = editorial_context(CATALOG, ISSUE, self.history, "a" * 40, {"candidates": []})
        for section in n.CAPS:
            sources = {s["id"] for s in CATALOG["sources"] if s["section"] == section}
            result = {"leads": [item_agent.lead_from(i) for i in self.inputs["candidates"] if i["source_id"] in sources],
                      "coverage": {key: value for key, value in self.inputs["coverage"].items() if key in sources}}
            if section == "engineering":
                result["sdlc_coverage"] = self.inputs["sdlc_coverage"]
            n.atomic_text(self.root / "discovery" / section / "result.json", json.dumps(result))
        for candidate in self.inputs["candidates"]:
            lead = item_agent.validate_lead(item_agent.lead_from(candidate), n.validate_catalog(CATALOG))
            n.atomic_text(self.root / "items" / item_agent.identity(lead) / "result.json",
                          json.dumps({"status": "accepted", "candidate": candidate}))
        packet = n.prepare_review(self.inputs, CATALOG, self.history, ISSUE)
        (self.root / "judge.json").write_text(json.dumps(fixture_judge(packet)))

    def test_codex_and_standalone_finalized_artifacts_are_identical(self):
        host = CodexFiles(self.root)
        standalone = OpenAI({"provider": "openai", "model": "synthetic-fixture"}, "not-a-key")
        # Mock only the external API boundary; actual adapter parsing/orchestration stays shared.
        with patch.object(standalone, "discover", side_effect=host.discover), patch.object(
                standalone, "research_item", side_effect=host.research_item), patch.object(
                standalone, "judge", side_effect=host.judge) as judge:
            collected = collect(standalone, self.context)
            self.assertEqual(collected, collect(host, self.context))
            api_bundle = review_and_finalize(standalone, collected, CATALOG, self.history, ISSUE, self.root / "api")
            host_bundle = review_and_finalize(host, collected, CATALOG, self.history, ISSUE, self.root / "host")
            self.assertEqual(api_bundle, host_bundle)
            judge.assert_called_once()

    def test_run_readback_same_date_and_failed_judge_preserves_output(self):
        class Repo:
            def snapshot(self, folder):
                return {"revision": "a" * 40, "backlog": {"candidates": []}}
            def verify_revision(self, revision):
                pass
        host, work = CodexFiles(self.root), self.root / "run"
        path = run(host, Repo(), CATALOG, ISSUE, work)
        original = path.read_bytes()
        self.assertEqual(run(host, Repo(), CATALOG, ISSUE, work), path)
        self.assertEqual(path.read_bytes(), original)
        with patch.object(host, "judge", side_effect=ValueError("LLM unavailable")) as judge:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                run(host, Repo(), CATALOG, ISSUE, work)
            judge.assert_called_once()
        self.assertEqual(path.read_bytes(), original)

    def test_history_race_preserves_output(self):
        class Repo:
            def snapshot(self, folder):
                return {"revision": "a" * 40, "backlog": {"candidates": []}}
            def verify_revision(self, revision):
                raise ValueError("Default branch changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            run(CodexFiles(self.root), Repo(), CATALOG, ISSUE, self.root / "race")
        self.assertFalse((self.root / "race" / "draft").exists())

    def test_fake_carryover_is_rejected(self):
        host = CodexFiles(self.root)
        original = host.discover
        def forged(section, context):
            result = original(section, context)
            for item in result["leads"]:
                item["carried_over"] = True
            return result
        with patch.object(host, "discover", side_effect=forged), self.assertRaisesRegex(ValueError, "backlog"):
            collect(host, self.context)

    def test_missing_source_is_a_blocker(self):
        path = self.root / "discovery" / "ai" / "result.json"
        result = json.loads(path.read_text())
        del result["coverage"]["meta-releases"]
        path.write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError, "every assigned"):
            collect(CodexFiles(self.root), self.context)

    def test_publication_checks_concurrent_head_before_writing(self):
        repo = object.__new__(GitRepository)
        repo.issue = str(ISSUE)
        repo.expected_head, repo.branch = "a" * 40, "codex/tech-bytes/2026-12-16"
        packet = n.prepare_review(self.inputs, CATALOG, self.history, ISSUE)
        bundle = n.finalize(self.inputs, CATALOG, self.history, ISSUE, fixture_judge(packet))
        with patch.object(repo, "verify_revision"), patch.object(repo, "branch_tip", return_value="b" * 40), patch("repository.command") as cmd:
            with self.assertRaisesRegex(ValueError, "concurrently"):
                repo.publish(bundle, "a" * 40)
            cmd.assert_not_called()

    def test_usage_cost_is_explicitly_unavailable_without_rates(self):
        api = OpenAI({"model": "fixture"}, "not-a-key")
        api.calls = [{"model": "fixture", "usage": {"input_tokens": 100}, "web_search_calls": 0}]
        self.assertIsNone(api.telemetry()["estimated_usd"])

    def test_api_transport_checks_original_reads_and_records_usage(self):
        api = OpenAI({"model": "fixture"}, "not-a-key")
        item = candidate()
        result = {"status": "completed", "model": "fixture", "usage": {"input_tokens": 12, "output_tokens": 8},
                  "output": [{"type": "web_search_call", "action": {"type": "search", "sources": [{"url": item["url"]}]}},
                             {"type": "message", "content": [{"type": "output_text", "text": json.dumps({"status": "accepted", "candidate": item})}]}]}
        source = next(s for s in CATALOG["sources"] if s["id"] == "cloudflare")
        with patch("providers.urlopen", return_value=io.BytesIO(json.dumps(result).encode())):
            with self.assertRaisesRegex(ValueError, "original-page"):
                api.request("Fixture", model="fixture", sources=[source])
        result["output"] += [{"type": "web_search_call", "action": {"type": "open_page", "url": url}}
                             for url in (item["evidence_url"], item["discovery_url"])]
        with patch("providers.urlopen", return_value=io.BytesIO(json.dumps(result).encode())) as transport:
            self.assertEqual(api.request("Fixture", model="fixture", sources=[source])["candidate"], item)
            body = json.loads(transport.call_args.args[0].data)
            self.assertFalse(body["store"])
            self.assertEqual(body["tools"][0]["filters"]["allowed_domains"], ["blog.cloudflare.com"])
        self.assertEqual(api.telemetry()["calls"][-1]["usage"]["input_tokens"], 12)

    def test_api_no_tools_and_incomplete_response_are_blockers(self):
        api = OpenAI({"model": "fixture"}, "not-a-key")
        for status, expected in (("incomplete", "did not complete"), ("completed", "no web tool")):
            result = {"status": status, "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}]}
            with patch("providers.urlopen", return_value=io.BytesIO(json.dumps(result).encode())):
                with self.assertRaisesRegex(ValueError, expected):
                    api.request("Fixture", model="fixture", sources=[])


class LocalGitLifecycleTests(unittest.TestCase):
    """Real Git against a temporary local remote; gh responses are synthetic."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote, self.checkout = self.root / "remote.git", self.root / "checkout"
        self.remote.mkdir()
        self.checkout.mkdir()
        git_command(["git", "init", "--bare"], self.remote)
        git_command(["git", "init", "-b", "main"], self.checkout)
        git_command(["git", "config", "user.name", "Test Fixture"], self.checkout)
        git_command(["git", "config", "user.email", "fixture@example.invalid"], self.checkout)
        git_command(["git", "commit", "--allow-empty", "-m", "Fixture root"], self.checkout)
        git_command(["git", "remote", "add", "origin", str(self.remote)], self.checkout)
        git_command(["git", "push", "origin", "main"], self.checkout)
        git_command(["git", "symbolic-ref", "HEAD", "refs/heads/main"], self.remote)
        # Explicit test injection avoids accepting local/non-GitHub remotes in production.
        self.repo = object.__new__(GitRepository)
        self.repo.root, self.repo.remote = self.checkout, str(self.remote)
        self.repo.issue, self.repo.repo = str(ISSUE), "fixture/fixture"
        self.repo.branch, self.repo.expected_head = "codex/tech-bytes/" + str(ISSUE), None
        self.prs, self.gh_calls = [], []

    def command(self, args, cwd, input=None, env=None, strip=True):
        if args[0] != "gh":
            return git_command(args, cwd, input, env, strip)
        self.gh_calls.append(args)
        if args[2] == "list":
            return json.dumps(self.prs)
        if args[2] == "create":
            self.assertIn("--draft", args)
            self.prs = [{"number": 1, "state": "OPEN", "url": "https://example.invalid/pr/1"}]
            return self.prs[0]["url"]
        if args[2] == "view":
            return json.dumps({"headRefName": self.repo.branch, "url": self.prs[0]["url"]})
        return ""

    def bundle(self, history, revision, items=None):
        inputs = data(*(items or complete_issue()))
        inputs["history_revision"] = revision
        packet = n.prepare_review(inputs, CATALOG, history, ISSUE)
        return n.finalize(inputs, CATALOG, history, ISSUE, fixture_judge(packet))

    def test_publish_rerun_readback_and_approved_history_overflow(self):
        history = self.root / "history"
        history.mkdir()
        snapshot = self.repo.snapshot(history)
        bundle = self.bundle(history, snapshot["revision"], complete_issue() + [candidate(4)])
        with patch("repository.command", side_effect=self.command):
            first = self.repo.publish(bundle, snapshot["revision"])
            first_head = self.repo.branch_tip(self.repo.branch)
            rerun_history = self.root / "rerun-history"
            rerun_history.mkdir()
            rerun = self.repo.snapshot(rerun_history)
            self.assertEqual(rerun["existing_draft"][f"newsletters/{ISSUE}.md"], bundle[f"newsletters/{ISSUE}.md"])
            self.assertEqual(self.repo.publish(bundle, rerun["revision"]), first)
            self.assertNotEqual(self.repo.branch_tip(self.repo.branch), first_head)
        self.assertEqual(sum(c[2] == "create" for c in self.gh_calls), 1)
        self.assertEqual(sum(c[2] == "edit" for c in self.gh_calls), 1)
        # Simulate a human-approved default-branch snapshot in a disposable fixture.
        for path, content in bundle.items():
            n.atomic_text(self.checkout / path, content)
        git_command(["git", "add", "newsletters", "reviews", "backlog.json"], self.checkout)
        git_command(["git", "commit", "-m", "Fixture human approval"], self.checkout)
        git_command(["git", "push", "origin", "main"], self.checkout)
        approved = self.root / "approved"
        approved.mkdir()
        snap = self.repo.snapshot(approved)
        self.assertEqual(snap["backlog"]["candidates"][0]["key"], candidate(4)["key"])
        next_issue = date(2026, 12, 17)
        inputs = data(*(complete_issue() + [candidate(i) for i in range(4, 7)] + [ai_candidate(i) for i in range(4, 7)]))
        inputs["history_revision"] = snap["revision"]
        result = n.prepare_review(inputs, CATALOG, approved, next_issue)
        self.assertEqual(len(result["excluded"]), 6)
        self.assertIn(candidate(4)["key"], {i["key"] for i in result["candidates"]})


if __name__ == "__main__":
    unittest.main()
