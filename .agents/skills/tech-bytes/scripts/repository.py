"""Git history and optional gh publication adapter; no merges or email."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

import newsletter as n


def command(args: list[str], cwd: Path, input: str | None = None, env=None, strip: bool = True) -> str:
    result = subprocess.run(args, cwd=cwd, input=input, capture_output=True,
                            encoding="utf-8", env=env)
    if result.returncode:
        # Command output could contain credential-bearing remote URLs.
        raise ValueError(f"{args[0]} {args[1]} failed (exit {result.returncode}); check authentication, connectivity or concurrent edits")
    return result.stdout.strip() if strip else result.stdout


class GitRepository:
    def __init__(self, root: Path, issue: str):
        self.root, self.issue = root.resolve(), issue
        self.remote = command(["git", "remote", "get-url", "origin"], self.root)
        match = re.fullmatch(r"(?:https://github.com/|git@github.com:)([\w.-]+/[\w.-]+?)(?:\.git)?", self.remote)
        if not match:
            raise ValueError("Origin must be a GitHub repository URL without embedded credentials")
        self.repo = match[1]
        self.branch = "codex/tech-bytes/" + issue
        self.expected_head = None

    def default_tip(self) -> tuple[str, str]:
        listing = command(["git", "ls-remote", "--symref", "origin", "HEAD"], self.root)
        branch = re.search(r"ref: refs/heads/(\S+)\s+HEAD", listing)
        sha = re.search(r"^([0-9a-f]{40,64})\s+HEAD$", listing, re.M)
        if not branch or not sha:
            raise ValueError("Could not verify remote default branch and revision")
        return branch[1], sha[1]

    def branch_tip(self, branch: str) -> str | None:
        listing = command(["git", "ls-remote", "origin", "refs/heads/" + branch], self.root)
        return listing.split()[0] if listing else None

    def snapshot(self, destination: Path) -> dict:
        branch, revision = self.default_tip()
        command(["git", "fetch", "--no-tags", "origin", "refs/heads/" + branch], self.root)
        paths = command(["git", "ls-tree", "-r", "--name-only", revision, "--", "newsletters", "backlog.json"], self.root).splitlines()
        backlog = {"candidates": []}
        for path in paths:
            if path == "backlog.json":
                backlog = json.loads(command(["git", "show", revision + ":" + path], self.root))
            elif path.endswith(".md"):
                relative = Path(path).relative_to("newsletters")
                if ".." in relative.parts:
                    raise ValueError("Unsafe history path")
                n.atomic_text(destination / relative, command(["git", "show", revision + ":" + path], self.root, strip=False))
        # Reuse the old documented branch name when one already exists.
        preferred, legacy = self.branch_tip(self.branch), self.branch_tip("tech-bytes/" + self.issue)
        if preferred and legacy:
            raise ValueError("Competing same-date draft branches exist; resolve them before rerunning")
        if legacy:
            self.branch = "tech-bytes/" + self.issue
        self.expected_head = preferred or legacy
        existing = {}
        if self.expected_head:
            command(["git", "fetch", "--no-tags", "origin", self.branch], self.root)
            branch_paths = command(["git", "ls-tree", "-r", "--name-only", self.expected_head], self.root).splitlines()
            for path in (f"newsletters/{self.issue}.md", f"reviews/{self.issue}.json", "backlog.json"):
                if path in branch_paths:
                    existing[path] = command(["git", "show", self.expected_head + ":" + path], self.root, strip=False)
        self.verify_revision(revision)
        return {"revision": revision, "backlog": backlog, "existing_draft": existing}

    def verify_revision(self, revision: str) -> None:
        if self.default_tip()[1] != revision:
            raise ValueError("Default branch changed; start a new run against current approved history")

    def publish(self, bundle: dict[str, str], revision: str) -> str:
        """Called only for an explicit --publish request. Fast-forward push detects races."""
        expected_paths = {f"newsletters/{self.issue}.md", f"reviews/{self.issue}.json", "backlog.json"}
        if set(bundle) != expected_paths:
            raise ValueError("Publication requires exactly the three finalized issue artifacts")
        report = json.loads(bundle[f"reviews/{self.issue}.json"])
        if (report.get("history_revision") != revision or report.get("issue") != self.issue
                or not report.get("judge") or report.get("newsletter_sha256") != hashlib.sha256(
                    bundle[f"newsletters/{self.issue}.md"].encode("utf-8")).hexdigest()):
            raise ValueError("Publication requires a matching finalized report and Markdown hash")
        self.verify_revision(revision)
        if self.branch_tip(self.branch) != self.expected_head:
            raise ValueError("Draft branch changed concurrently; re-read human edits in a new run")
        prs = json.loads(command(["gh", "pr", "list", "--repo", self.repo, "--head", self.branch,
                                  "--state", "all", "--json", "number,state,url"], self.root))
        if any(p["state"] != "OPEN" for p in prs):
            raise ValueError("This issue has a closed or merged PR; do not create another automatically")
        if len(prs) > 1:
            raise ValueError("Competing PRs exist for this issue")
        with tempfile.TemporaryDirectory(prefix="tech-bytes-publish-") as tmp:
            git = Path(tmp)
            command(["git", "init", "--bare"], git)
            command(["git", "fetch", "--no-tags", self.remote, self.expected_head or revision], git)
            parent = self.expected_head or revision
            command(["git", "read-tree", parent], git)
            for path, text in bundle.items():
                blob = command(["git", "hash-object", "-w", "--stdin"], git, text)
                command(["git", "update-index", "--add", "--cacheinfo", "100644," + blob + "," + path], git)
            tree = command(["git", "write-tree"], git)
            # Read configured author identity; never manufacture a user's identity.
            name = command(["git", "config", "user.name"], self.root)
            email = command(["git", "config", "user.email"], self.root)
            commit = command(["git", "-c", "user.name=" + name, "-c", "user.email=" + email,
                              "commit-tree", tree, "-p", parent], git, "Tech Bytes: " + self.issue + "\n")
            self.verify_revision(revision)
            if self.branch_tip(self.branch) != self.expected_head:
                raise ValueError("Draft branch changed concurrently before push")
            command(["git", "push", self.remote, commit + ":refs/heads/" + self.branch], git)
            # Uploaded content readback from the observed remote head, not local files.
            if self.branch_tip(self.branch) != commit:
                raise ValueError("Remote branch changed during publication; inspect before retrying")
            command(["git", "fetch", "--no-tags", self.remote, "refs/heads/" + self.branch], git)
            for path, expected in bundle.items():
                actual = command(["git", "show", "FETCH_HEAD:" + path], git, strip=False)
                if actual != expected:
                    raise ValueError("Published content readback failed")
            gaps = {key: row for key, row in report["coverage"].items() if row["status"] != "checked"}
            stage_gaps = {key: row for key, row in report["sdlc_coverage"].items() if row["status"] != "checked"}
            carryover = sum(bool(item.get("carried_over")) for item in report["selected"])
            body = (f"Review Tech Bytes for {self.issue}. Counts: {report['section_counts']}.\n\n"
                    f"Window: {report['window_days']} days. Engineering since {report['engineering_since']}. Carryover: {carryover}.\n\n"
                    f"History: {revision}.\n\n"
                    f"Provider coverage: {json.dumps(report['provider_coverage'])}\n\n"
                    f"Source gaps: {json.dumps(gaps)}\n\nSDLC gaps: {json.dumps(stage_gaps)}\n\n"
                    f"[Markdown preview](https://github.com/{self.repo}/blob/{self.branch}/newsletters/{self.issue}.md)\n\n"
                    f"Source coverage and evidence: reviews/{self.issue}.json. One LLM review completed; human approval required.\n\n"
                    "Copy rendered Markdown to Outlook and verify manually. No email sent or merge performed.\n")
            body_file = git / "pr-body.md"
            body_file.write_text(body, encoding="utf-8")
            if prs:
                command(["gh", "pr", "edit", str(prs[0]["number"]), "--repo", self.repo,
                         "--body-file", str(body_file)], self.root)
                url = prs[0]["url"]
            else:
                url = command(["gh", "pr", "create", "--repo", self.repo, "--draft", "--head", self.branch,
                               "--base", self.default_tip()[0], "--title", "Tech Bytes: " + self.issue,
                               "--body-file", str(body_file)], self.root)
            details = json.loads(command(["gh", "pr", "view", url, "--repo", self.repo,
                                           "--json", "headRefName,url"], self.root))
            if details["headRefName"] != self.branch:
                raise ValueError("PR points to an unexpected branch")
            return details["url"]
