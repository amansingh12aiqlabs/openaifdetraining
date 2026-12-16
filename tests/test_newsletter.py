import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "tech-bytes"
spec = importlib.util.spec_from_file_location("newsletter", SKILL / "scripts" / "newsletter.py")
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)
CATALOG = json.loads((SKILL / "references" / "sources.json").read_text())
ISSUE = date(2026, 12, 16)


def candidate(number=1, **changes):
    url = f"https://blog.cloudflare.com/example-{number}/"
    result = {"kind": "article", "source_id": "cloudflare", "title": f"Engineering update {number}", "url": url,
              "key": f"story:cloudflare:example-{number}", "date": "2026-12-15",
              "date_basis": "published", "observed_on": "2026-12-16", "score": 80 - number,
              "evidence": "A short supporting excerpt.", "evidence_url": url,
              "learning": "Test fixture: a specific mechanism and its tradeoff, supported by the fixture evidence.",
              "discovery_url": "https://blog.cloudflare.com/", "discovery_evidence": "Recent engineering articles"}
    result.update(changes)
    return result


def data(*items):
    return {"history_revision": "a" * 40, "coverage": {
        s["id"]: {"status": "checked", "note": "Test fixture", "observed_on": str(ISSUE),
                   "ingestion": "permitted", "ingestion_note": "Synthetic fixture, no live access"}
        for s in CATALOG["sources"]
    }, "sdlc_coverage": {stage: {"status": "empty", "note": "Synthetic fixture",
                                "source_ids": ["cloudflare"]} for stage in n.SDLC_STAGES},
        "candidates": list(items)}


def ai_candidate(number=1, **changes):
    url = f"https://www.anthropic.com/engineering/example-{number}"
    values = {"source_id": "anthropic-engineering", "title": f"Practical AI technique {number}",
              "url": url, "evidence_url": url, "key": f"story:anthropic:example-{number}",
              "discovery_url": "https://www.anthropic.com/engineering/"}
    values.update(changes)
    return candidate(number, **values)


def complete_issue():
    return [candidate(i) for i in range(1, 4)] + [ai_candidate(i) for i in range(1, 4)]


def fixture_judge(packet):
    """Synthetic validator fixture, not a real LLM review."""
    return {"packet_sha256": packet["packet_sha256"], "review_pass": 1,
            "reviewer_mode": "independent", "reviewer": "synthetic test fixture",
            "items": [{"key": i["key"], "verdict": "keep", "title": i["title"], "duplicate": False,
                       "scores": {"grounding": 5, "relevance": 4, "learning_value": 4, "specificity": 4},
                       "note": "Synthetic fixture judgment for validator testing."} for i in packet["candidates"]]}


class NewsletterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.history = Path(self.temp.name) / "history"
        self.history.mkdir()

    def build(self, *items):
        # Isolate validation/selection behavior in small fixtures. Full minimum
        # enforcement is exercised separately through build() and the actual CLI.
        with patch.dict(n.MINIMUMS, {"engineering": 0, "ai": 0}):
            return n.build(data(*items), CATALOG, self.history, ISSUE)

    def report(self, bundle):
        return json.loads(bundle["reviews/2026-12-16.json"])

    def test_tracking_and_fragment_dedup_preserves_semantic_query(self):
        self.assertEqual(n.canonical("https://blog.python.org/post/?utm_source=x#details"),
                         "https://blog.python.org/post")
        self.assertNotEqual(n.canonical("https://example.com/?version=1"),
                            n.canonical("https://example.com/?version=2"))

    def test_approved_url_excluded_and_overflow_carried(self):
        (self.history / "2026-12-09.md").write_text(
            "- [Earlier](https://blog.cloudflare.com/example-1/?utm_source=email)")
        result = self.build(*(candidate(i) for i in range(1, 6)))
        self.assertEqual(len(self.report(result)["selected"]), 3)
        self.assertEqual(len(self.report(result)["excluded"]), 1)
        backlog = json.loads(result["backlog.json"])["candidates"]
        self.assertEqual([i["key"] for i in backlog], ["story:cloudflare:example-5"])
        self.assertTrue(backlog[0]["carried_over"])

    def test_identity_dedup_for_alternate_urls(self):
        original = self.build(candidate())
        (self.history / "2026-12-09.md").write_text(original["newsletters/2026-12-16.md"])
        alt = candidate(url="https://blog.cloudflare.com/alternate", evidence_url="https://blog.cloudflare.com/alternate")
        result = self.build(alt, candidate(2))
        self.assertEqual([i["key"] for i in self.report(result)["selected"]], ["story:cloudflare:example-2"])

    def test_removed_headline_comment_does_not_mark_sent(self):
        original = self.build(candidate())["newsletters/2026-12-16.md"]
        removed = "\n".join(line for line in original.splitlines() if not line.startswith("- ["))
        (self.history / "2026-12-09.md").write_text(removed)
        self.assertEqual(len(self.report(self.build(candidate()))["selected"]), 1)

    def test_reference_style_approved_links(self):
        (self.history / "2026-12-09.md").write_text(
            "[Read][article]\n\n[article]: https://blog.cloudflare.com/example-1/\n")
        self.assertEqual(len(self.report(self.build(candidate(), candidate(2)))["excluded"]), 1)

    def test_unused_reference_definition_is_not_sent(self):
        (self.history / "2026-12-09.md").write_text(
            "# Headline removed\n\n[removed]: <https://blog.cloudflare.com/example-1/>\n")
        self.assertEqual(len(self.report(self.build(candidate()))["selected"]), 1)

    def test_shortcut_and_collapsed_reference_links_are_sent(self):
        for link in ("[Article]", "[Article][]", "[Read this][article]"):
            with self.subTest(link=link):
                (self.history / "2026-12-09.md").write_text(
                    link + "\n\n[article]: <https://blog.cloudflare.com/example-1/>\n")
                self.assertEqual(len(self.report(self.build(candidate(), candidate(2)))["excluded"]), 1)

    def test_duplicate_candidates_not_backlogged(self):
        result = self.build(candidate(), candidate())
        self.assertEqual(len(self.report(result)["selected"]), 1)
        self.assertEqual(json.loads(result["backlog.json"])["candidates"], [])

    def test_freshness_and_carryover_expiry(self):
        result = self.build(ai_candidate(1, date="2026-12-02", carried_over=True),
                            ai_candidate(2, date="2026-12-02"),
                            ai_candidate(3, date="2026-11-01", carried_over=True))
        self.assertEqual(len(self.report(result)["selected"]), 1)
        self.assertEqual(len(self.report(result)["excluded"]), 2)

    def test_future_or_unread_evidence_rejected(self):
        for changes in ({"date": "2026-12-17"}, {"observed_on": "2026-12-01"}, {"evidence": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(candidate(**changes))

    def test_unapproved_sources_and_host_spoof_rejected(self):
        for changes in ({"source_id": "security"},
                        {"url": "https://blog.cloudflare.com.evil.example/post"},
                        {"url": "https://blog.cloudflare.com@evil.example/post"},
                        {"url": "javascript:alert%281%29"},
                        {"discovery_url": "https://example.com/"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(candidate(**changes))

    def test_path_boundary_and_encoded_traversal(self):
        self.assertFalse(n.within("https://www.anthropic.com/engineering-other/x", "https://www.anthropic.com/engineering/"))
        with self.assertRaises(ValueError):
            n.canonical("https://www.anthropic.com/engineering/%2e%2e/other")

    def test_coverage_and_history_required(self):
        bad = data(candidate())
        del bad["coverage"]["rust"]
        with self.assertRaises(ValueError):
            n.build(bad, CATALOG, self.history, ISSUE)
        with self.assertRaises(ValueError):
            n.build(data(candidate()), CATALOG, self.history / "missing", ISSUE)

    def test_failed_source_cannot_supply_candidates(self):
        bad = data(candidate())
        bad["coverage"]["cloudflare"] = {"status": "failed", "note": "Unavailable"}
        with self.assertRaises(ValueError):
            n.build(bad, CATALOG, self.history, ISSUE)

    def test_trending_repo_requires_matching_readme_and_identity(self):
        repo = candidate(source_id="github-trending", url="https://github.com/Example/Tool",
                         key="repo:example/tool", evidence_url="https://raw.githubusercontent.com/example/tool/main/README.md",
                         discovery_url="https://github.com/trending/python?since=weekly",
                         date_basis="discovered", date="2026-12-16")
        self.assertEqual(len(self.report(self.build(repo))["selected"]), 1)
        for changes in ({"evidence_url": "https://github.com/other/tool/blob/main/README.md"},
                        {"key": "repo:example/other"}, {"discovery_url": "https://github.com/example"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build({**repo, **changes})

    def test_arxiv_versions_deduplicate_and_preprint_label_required(self):
        self.assertEqual(n.canonical("https://arxiv.org/pdf/2612.12345v2.pdf"),
                         n.canonical("https://arxiv.org/abs/2612.12345v1"))
        item = candidate(source_id="arxiv-ai", url="https://arxiv.org/abs/2612.12345",
                         evidence_url="https://arxiv.org/abs/2612.12345", discovery_url="https://arxiv.org/list/cs.AI/recent")
        with self.assertRaises(ValueError):
            self.build(item)
        self.build({**item, "title": "Preprint studies an engineering technique"})

    def test_max_twelve_headlines_and_one_per_language(self):
        items = [candidate(i) for i in range(1, 6)]
        for index, source in enumerate(["java", "python", "rust", "javascript", "rust"]):
            config = next(s for s in CATALOG["sources"] if s["id"] == source)
            url = config["prefixes"][0] + f"update-{index}"
            items.append(candidate(10 + index, source_id=source, url=url, evidence_url=url, discovery_url=config["url"]))
        for index in range(6):
            url = f"https://www.anthropic.com/engineering/example-{index}"
            items.append(candidate(20 + index, source_id="anthropic-engineering", url=url, evidence_url=url,
                                   discovery_url="https://www.anthropic.com/engineering/"))
        result = self.build(*items)
        report = self.report(result)
        self.assertEqual(len(report["selected"]), 12)
        self.assertLessEqual(report["visible_word_count"], 200)
        self.assertEqual(report["backlog_count"], 4)

    def test_title_escaping_and_size_rejection(self):
        text = self.build(candidate(title="Tools [beta] <script> & *examples*"))["newsletters/2026-12-16.md"]
        self.assertNotIn("<script>", text)
        self.assertIn("\\[beta\\]", text)
        self.assertIn("](<https://blog.cloudflare.com/example-1>)", text)
        with self.assertRaises(ValueError):
            self.build(candidate(title="word " * 15))

    def test_same_issue_overwrite_and_no_empty_issue(self):
        with self.assertRaises(ValueError):
            self.build(candidate(date="2026-01-01"))
        destination = Path(self.temp.name) / "preview"
        bundle = self.build(candidate())
        n.write_bundle(bundle, destination)
        replacement = self.build(candidate(title="A replacement headline"))
        n.write_bundle(replacement, destination)
        self.assertIn("A replacement headline", (destination / "newsletters/2026-12-16.md").read_text())

    def test_aggregate_excerpt_limit(self):
        with self.assertRaises(ValueError):
            self.build(candidate(discovery_evidence="one " * 15),
                       candidate(2, discovery_evidence="two " * 15))

    def test_engineering_six_month_boundary_and_original_dates(self):
        result = self.build(candidate(1, date="2026-06-16"),
                            candidate(2, date="2026-06-15"),
                            candidate(3, date="2026-08-01", carried_over=True))
        report = self.report(result)
        self.assertEqual([i["date"] for i in report["selected"]], ["2026-06-16", "2026-08-01"])
        self.assertEqual(report["engineering_since"], "2026-06-16")
        self.assertEqual(report["excluded"][0]["reason"], "outside freshness window")

    def test_engineering_cutoff_clamps_month_end_and_leap_year(self):
        self.assertEqual(n.engineering_cutoff(date(2026, 8, 31)), date(2026, 2, 28))
        self.assertEqual(n.engineering_cutoff(date(2024, 8, 31)), date(2024, 2, 29))
        self.assertEqual(n.engineering_cutoff(date(2026, 3, 31)), date(2025, 9, 30))

    def test_older_engineering_still_requires_current_observation(self):
        with self.assertRaisesRegex(ValueError, "observation must be in the issue window"):
            self.build(candidate(date="2026-08-01", observed_on="2026-08-02"))

    def test_six_month_window_does_not_apply_to_language_updates(self):
        rust = candidate(source_id="rust", date="2026-08-01",
                         url="https://blog.rust-lang.org/old-release",
                         evidence_url="https://blog.rust-lang.org/old-release",
                         discovery_url="https://blog.rust-lang.org/")
        report = self.report(self.build(candidate(), rust))
        self.assertEqual(len(report["selected"]), 1)
        self.assertEqual(len(report["excluded"]), 1)

    def test_full_issue_meets_both_minimums(self):
        bundle = n.build(data(*complete_issue(), candidate(4)), CATALOG, self.history, ISSUE)
        report = self.report(bundle)
        self.assertEqual(report["section_counts"], {"engineering": 3, "languages": 0, "ai": 3})
        self.assertEqual(report["minimum_counts"], {"engineering": 3, "ai": 3})
        self.assertEqual(report["backlog_count"], 1)

    def test_minimums_apply_after_deduplication(self):
        (self.history / "2026-12-09.md").write_text(
            "- [Old Engineering](https://blog.cloudflare.com/example-1/)\n"
            "- [Old AI](https://www.anthropic.com/engineering/example-1)\n")
        with self.assertRaisesRegex(ValueError, "Engineering 2/3, AI 2/3"):
            n.build(data(*complete_issue()), CATALOG, self.history, ISSUE)

    def test_minimums_apply_after_freshness_filtering(self):
        items = complete_issue()
        items[0]["date"] = "2026-06-15"
        items[3]["date"] = "2026-08-01"
        with self.assertRaisesRegex(ValueError, "Engineering 2/3, AI 2/3"):
            n.build(data(*items), CATALOG, self.history, ISSUE)

    def test_each_minimum_is_enforced_independently(self):
        for missing, pattern in ((0, "Engineering 2/3"), (3, "AI 2/3")):
            items = complete_issue()
            del items[missing]
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, pattern):
                n.build(data(*items), CATALOG, self.history, ISSUE)

    def run_cli(self, items, output_name):
        path = Path(self.temp.name) / "candidates.json"
        path.write_text(json.dumps(data(*items)), encoding="utf-8")
        output = Path(self.temp.name) / output_name
        packet_path = Path(self.temp.name) / "packet.json"
        command = [sys.executable, str(SKILL / "scripts" / "newsletter.py"),
                   "--candidates", str(path), "--history", str(self.history), "--issue", str(ISSUE)]
        result = subprocess.run(command + ["--prepare-review", str(packet_path)],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            return result, output
        judge_path = Path(self.temp.name) / "judge.json"
        judge_path.write_text(json.dumps(fixture_judge(json.loads(packet_path.read_text()))), encoding="utf-8")
        result = subprocess.run(command + ["--judge", str(judge_path), "--out", str(output)],
                                capture_output=True, text=True, check=False)
        return result, output

    def test_cli_underfilled_issue_writes_nothing(self):
        result, output = self.run_cli([candidate(), ai_candidate()], "underfilled")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Engineering 1/3, AI 1/3", result.stderr)
        self.assertFalse(output.exists())

    def test_cli_complete_issue_writes_plain_linked_markdown(self):
        result, output = self.run_cli(complete_issue(), "complete")
        self.assertEqual(result.returncode, 0, result.stderr)
        text = (output / "newsletters" / "2026-12-16.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Tech Bytes\n"))
        self.assertEqual(len([line for line in text.splitlines() if line.startswith("- [")]), 6)
        self.assertNotIn("\\#", text)
        self.assertNotIn("https\\:", text)
        self.assertFalse(any(line.endswith("\\") for line in text.splitlines()))

    def reviewed(self, items=None):
        inputs = data(*(items if items is not None else complete_issue()))
        packet = n.prepare_review(inputs, CATALOG, self.history, ISSUE)
        return inputs, packet, fixture_judge(packet)

    def test_cli_requires_judge_or_preparation_mode(self):
        result = subprocess.run([sys.executable, str(SKILL / "scripts" / "newsletter.py"),
                                 "--candidates", "unused.json", "--history", str(self.history),
                                 "--issue", str(ISSUE), "--out", str(Path(self.temp.name) / "blocked")],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--prepare-review --judge", result.stderr)

    def test_judge_can_replace_weak_pick_with_reviewed_reserve(self):
        inputs, packet, judge = self.reviewed(complete_issue() + [candidate(4)])
        row = next(r for r in judge["items"] if r["key"] == candidate()["key"])
        row.update(verdict="drop", note="No concrete learning value.")
        bundle = n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        report = self.report(bundle)
        keys = [i["key"] for i in report["selected"]]
        self.assertNotIn(candidate()["key"], keys)
        self.assertIn(candidate(4)["key"], keys)
        self.assertEqual(report["section_counts"]["engineering"], 3)
        self.assertEqual(report["judge"]["review_pass"], 1)
        promoted = next(i for i in report["selected"] if i["key"] == candidate(4)["key"])
        self.assertFalse(promoted["carried_over"])

    def test_final_report_retains_prejudge_exclusions(self):
        (self.history / "2026-12-09.md").write_text(
            "- [Earlier](https://blog.cloudflare.com/example-9/)\n")
        inputs, packet, judge = self.reviewed(complete_issue() + [candidate(9), candidate(8, date="2026-01-01")])
        self.assertEqual(len(packet["excluded"]), 2)
        bundle = n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        self.assertEqual(len(self.report(bundle)["excluded"]), 2)

    def test_judge_rejection_can_block_minimum(self):
        inputs, packet, judge = self.reviewed()
        next(r for r in judge["items"] if r["key"] == ai_candidate()["key"])["verdict"] = "drop"
        with self.assertRaisesRegex(ValueError, "AI 2/3"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)

    def test_judge_cannot_keep_low_quality_or_duplicate(self):
        inputs, packet, judge = self.reviewed()
        judge["items"][0]["scores"]["learning_value"] = 3
        with self.assertRaisesRegex(ValueError, "quality threshold"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        judge["items"][0]["scores"]["learning_value"] = 4
        judge["items"][0]["duplicate"] = True
        with self.assertRaisesRegex(ValueError, "duplicate"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)

    def test_relevance_score_controls_eligibility_and_ranking(self):
        inputs, packet, judge = self.reviewed(complete_issue() + [candidate(4)])
        reserve = next(row for row in judge["items"] if row["key"] == candidate(4)["key"])
        reserve["scores"]["relevance"] = 3
        with self.assertRaisesRegex(ValueError, "quality threshold"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)

        reserve["scores"]["relevance"] = 5
        reserve["note"] = "The supported integration technique applies to client delivery."
        report = self.report(n.finalize(inputs, CATALOG, self.history, ISSUE, judge))
        selected = [item["key"] for item in report["selected"]]
        self.assertIn(candidate(4)["key"], selected)
        self.assertNotIn(candidate(3)["key"], selected)
        recorded = next(row for row in report["judge"]["items"] if row["key"] == reserve["key"])
        self.assertEqual(recorded["scores"]["relevance"], 5)
        self.assertEqual(recorded["note"], reserve["note"])

    def test_changed_candidates_history_or_catalog_invalidates_review(self):
        inputs, packet, judge = self.reviewed()
        inputs["candidates"][0]["title"] = "A changed headline"
        with self.assertRaisesRegex(ValueError, "stale"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        inputs, packet, judge = self.reviewed()
        (self.history / "older.md").write_text("# A newly approved issue\n")
        with self.assertRaisesRegex(ValueError, "stale"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        inputs, packet, judge = self.reviewed()
        changed_catalog = {**CATALOG, "version": CATALOG["version"] + 1}
        with self.assertRaisesRegex(ValueError, "stale"):
            n.finalize(inputs, changed_catalog, self.history, ISSUE, judge)

    def test_judge_must_cover_every_candidate_once(self):
        inputs, packet, judge = self.reviewed()
        judge["items"].pop()
        with self.assertRaisesRegex(ValueError, "every eligible"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        judge = fixture_judge(packet)
        judge["items"][-1] = judge["items"][0]
        with self.assertRaisesRegex(ValueError, "repeated identity"):
            n.finalize(inputs, CATALOG, self.history, ISSUE, judge)

    def test_final_title_and_hash_match_judge(self):
        inputs, packet, judge = self.reviewed()
        judge["items"][0]["title"] = "Specific technique approved by the reviewer"
        bundle = n.finalize(inputs, CATALOG, self.history, ISSUE, judge)
        text = bundle["newsletters/2026-12-16.md"]
        self.assertIn(judge["items"][0]["title"], text)
        self.assertEqual(self.report(bundle)["newsletter_sha256"], n.hashlib.sha256(text.encode()).hexdigest())

    def test_failed_rerun_preserves_previous_draft(self):
        result, output = self.run_cli(complete_issue(), "rerun")
        self.assertEqual(result.returncode, 0, result.stderr)
        before = (output / "newsletters/2026-12-16.md").read_bytes()
        result, output = self.run_cli([candidate(), ai_candidate()], "rerun")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((output / "newsletters/2026-12-16.md").read_bytes(), before)

    def test_write_rejects_unrelated_files_different_issue_and_concurrent_run(self):
        bundle = self.build(candidate())
        folder = Path(self.temp.name) / "draft"
        n.write_bundle(bundle, folder)
        extra = folder / "keep.txt"
        extra.write_text("Unrelated content")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            n.write_bundle(bundle, folder)
        self.assertEqual(extra.read_text(), "Unrelated content")
        extra.unlink()
        other = {k.replace("2026-12-16", "2026-12-17"): v for k, v in bundle.items()}
        with self.assertRaisesRegex(ValueError, "different issue"):
            n.write_bundle(other, folder)
        lock = folder / ".tech-bytes.lock"
        lock.write_text("Busy")
        with self.assertRaises(FileExistsError):
            n.write_bundle(bundle, folder)
        self.assertTrue(lock.exists())

    def test_write_error_restores_previous_files(self):
        folder = Path(self.temp.name) / "draft"
        first = self.build(candidate())
        replacement = self.build(candidate(title="Replacement"))
        n.write_bundle(first, folder)
        original = n.atomic_text
        calls = 0
        def fail_second(path, contents):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("Simulated write failure")
            original(path, contents)
        with patch.object(n, "atomic_text", side_effect=fail_second), self.assertRaises(OSError):
            n.write_bundle(replacement, folder)
        for path, contents in first.items():
            self.assertEqual((folder / path).read_text(encoding="utf-8"), contents)

    def test_approved_issue_cannot_be_regenerated(self):
        (self.history / "2026-12-16.md").write_text("# Approved issue\n")
        with self.assertRaisesRegex(ValueError, "already approved"):
            n.prepare_review(data(*complete_issue()), CATALOG, self.history, ISSUE)

    def test_review_packet_cannot_overwrite_inputs(self):
        path = Path(self.temp.name) / "candidates.json"
        original = json.dumps(data(*complete_issue()))
        path.write_text(original)
        command = [sys.executable, str(SKILL / "scripts" / "newsletter.py"),
                   "--candidates", str(path), "--history", str(self.history), "--issue", str(ISSUE),
                   "--prepare-review", str(path)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("must not overwrite", result.stderr)
        self.assertEqual(path.read_text(), original)


if __name__ == "__main__":
    unittest.main()
