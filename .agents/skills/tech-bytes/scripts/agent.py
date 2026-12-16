"""Run Tech Bytes independently of Codex, or replay host-produced files."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

import newsletter as n
from providers import OpenAI, load_key
from repository import GitRepository
from runtime import CodexFiles, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version="Tech Bytes " + n.VERSION)
    parser.add_argument("--mode", choices=("standalone", "codex-files"), default="standalone")
    parser.add_argument("--config", type=Path, help="Nonsecret provider/model configuration JSON")
    parser.add_argument("--env-file", type=Path, default=Path(".env.local"))
    parser.add_argument("--host-files", type=Path)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--issue", type=date.fromisoformat, default=date.today())
    parser.add_argument("--work", type=Path)
    parser.add_argument("--catalog", type=Path, default=n.CATALOG)
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--publish", action="store_true", help="Explicitly publish/update a draft PR with gh")
    parser.add_argument("--prepare-only", action="store_true", help="Collect item outputs and prepare the judge packet; no judge or draft")
    parser.add_argument("--check-model", action="store_true", help="One small live request; no research or newsletter")
    args = parser.parse_args()
    runtime = None
    work = args.work or args.repo / "work" / "tech-bytes" / str(args.issue)
    try:
        if args.prepare_only and (args.publish or args.check_model):
            raise ValueError("--prepare-only cannot publish or check model access")
        if args.mode == "standalone":
            if not args.config:
                raise ValueError("Standalone mode requires --config with an explicit model")
            config = json.loads(args.config.read_text(encoding="utf-8-sig"))
            runtime = OpenAI(config, load_key(args.env_file))
        else:
            if not args.host_files or args.check_model:
                raise ValueError("codex-files requires --host-files and does not use an API model check")
            runtime = CodexFiles(args.host_files)
        if args.check_model:
            result = runtime.request('Return the JSON object {"ok":true}.', model=runtime.config["model"])
            if result.get("ok") is not True:
                raise ValueError("Model access check did not return the expected result")
            print("Model access verified; usage recorded in run.json")
            return
        catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
        repository = GitRepository(args.repo, str(args.issue))
        if args.publish:
            # Fail before spending API tokens when a required publication tool is absent.
            import shutil
            if not shutil.which("gh"):
                raise ValueError("Publication requires authenticated GitHub CLI (gh); local preview remains available")
        path = run(runtime, repository, catalog, args.issue, work, args.window_days, args.prepare_only)
        if args.prepare_only:
            print(f"Review packet ready: {path}; no judge called or final newsletter created")
            return
        report = json.loads((work / "draft" / f"reviews/{args.issue}.json").read_text(encoding="utf-8"))
        print(f"Prepared {path}; counts={report['section_counts']}; judge=one pass")
        if args.publish:
            files = (f"newsletters/{args.issue}.md", f"reviews/{args.issue}.json", "backlog.json")
            bundle = {p: (work / "draft" / p).read_text(encoding="utf-8") for p in files}
            print(repository.publish(bundle, report["history_revision"]))
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"Tech Bytes blocker: {exc}\n")
    finally:
        if isinstance(runtime, OpenAI) and not (work / ".run.lock").exists():
            n.atomic_text(work / "run.json", json.dumps(runtime.telemetry(), indent=2) + "\n")


if __name__ == "__main__":
    main()
