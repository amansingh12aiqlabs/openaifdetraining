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
    result = {"source_id": "cloudflare", "title": f"Engineering update {number}", "url": url,
              "key": f"story:cloudflare:example-{number}", "date": "2026-12-15",
              "date_basis": "published", "observed_on": "2026-12-16", "score": 80 - number,
              "evidence": "A short supporting excerpt.", "evidence_url": url,
              "discovery_url": "https://blog.cloudflare.com/", "discovery_evidence": "Recent engineering articles"}
    result.update(changes)
    return result


def data(*items):
    return {"history_revision": "a" * 40, "coverage": {
        s["id"]: {"status": "checked", "note": "Test fixture"} for s in CATALOG["sources"]
    }, "candidates": list(items)}


def ai_candidate(number=1, **changes):
    url = f"https://www.anthropic.com/engineering/example-{number}"
    values = {"source_id": "anthropic-engineering", "title": f"Practical AI technique {number}",
              "url": url, "evidence_url": url, "key": f"story:anthropic:example-{number}",
              "discovery_url": "https://www.anthropic.com/engineering/"}
    values.update(changes)
    return candidate(number, **values)


def complete_issue():
    return [candidate(i) for i in range(1, 4)] + [ai_candidate(i) for i in range(1, 4)]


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

    def test_no_overwrite_and_no_empty_issue(self):
        with self.assertRaises(ValueError):
            self.build(candidate(date="2026-01-01"))
        destination = Path(self.temp.name) / "preview"
        bundle = self.build(candidate())
        n.write_bundle(bundle, destination)
        with self.assertRaises(FileExistsError):
            n.write_bundle(bundle, destination)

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
        result = subprocess.run([sys.executable, str(SKILL / "scripts" / "newsletter.py"),
                                 "--candidates", str(path), "--history", str(self.history),
                                 "--issue", str(ISSUE), "--out", str(output)],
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


if __name__ == "__main__":
    unittest.main()
