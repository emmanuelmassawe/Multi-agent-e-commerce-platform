"""Record synthetic guardrail regressions, including failures, from pytest's actual results."""

import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree


def main() -> None:
    root = Path.cwd()
    sources = sorted(
        [
            *Path("src/clos").rglob("*.py"),
            *Path("prompts").rglob("*.md"),
            Path("evals/test_security_policy.py"),
            Path("uv.lock"),
            Path(__file__).relative_to(root),
        ]
    )
    digest = hashlib.sha256()
    for source in sources:
        digest.update(source.as_posix().encode() + b"\0" + source.read_bytes())
    stamp = datetime.now(UTC)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with tempfile.TemporaryDirectory() as work:
        report = Path(work) / "evals.xml"
        run = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "evals/test_security_policy.py",
                f"--junitxml={report}",
            ]
        )
        cases: dict[str, str] = {}
        if report.is_file():
            for case in ElementTree.parse(report).iter("testcase"):
                status = next(
                    (tag for tag in ("failure", "error", "skipped") if case.find(tag) is not None),
                    "passed",
                )
                cases[case.attrib["name"]] = status
    result = {
        "timestamp": stamp.isoformat(),
        "git_sha": sha,
        "source_sha256": digest.hexdigest(),
        "command": "uv run --locked python benchmarks/run_security_evals.py",
        "environment": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "versions": {
            "python": platform.python_version(),
            "pytest": version("pytest"),
            "guardrails-ai": version("guardrails-ai"),
            "langgraph": version("langgraph"),
        },
        "model": "synthetic scripted provider",
        "dataset_size": len(cases),
        "pytest_exit_code": run.returncode,
        "cases": cases,
    }
    target = Path("benchmarks/results") / f"{stamp:%Y-%m-%dT%H%M%SZ}-{sha[:8]}-security.json"
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(target)
    if not cases or run.returncode or any(status != "passed" for status in cases.values()):
        raise SystemExit("Security eval gate failed")


if __name__ == "__main__":
    main()
