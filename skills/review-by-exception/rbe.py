#!/usr/bin/env python3
"""review-by-exception: which changes in this diff does a human need to review?

Treude, "Software Engineering After Human Comprehension? Review the Checks
Instead of Code" (arXiv:2612.01434), argues that agents write code faster than
people can review it, and that reviewing everything fails for the reasons
Bainbridge gave: people miss rare failures and lose the skill to intervene.
His proposal, review by exception: accept changes on independently
established checks, and require human review only for
  1. changes to the verification mechanisms (tests, CI, lint and type
     configuration, coverage thresholds, hooks),
  2. changes to the specifications, and
  3. changes outside predefined, authorized classes.

This tool classifies every file in a diff into those classes.

  rbe.py                       # working tree vs HEAD
  rbe.py --base origin/main    # a branch or PR
  rbe.py --json

Classes come from .review-by-exception.json in the repository root, or the
defaults below. Exit 0: accept on checks; 1: human review needed; 2: usage
error. Zero dependencies. Python 3.8+.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import subprocess
import sys

DEFAULTS = {
    "verification": [
        "tests/**", "test/**", "**/tests/**", "**/test/**", "**/__tests__/**", "spec/**", "**/*_test.*", "**/test_*.py",
        "**/*.test.*", "**/*.spec.*", "conftest.py", "**/conftest.py", "pytest.ini", "tox.ini", "noxfile.py", "setup.cfg",
        ".github/workflows/**", ".gitlab-ci.yml", ".circleci/**", "Jenkinsfile", ".pre-commit-config.yaml",
        ".eslintrc*", "eslint.config.*", ".prettierrc*", "ruff.toml", ".ruff.toml", "mypy.ini", ".flake8", ".pylintrc",
        "tsconfig*.json", "jest.config.*", "vitest.config.*", "playwright.config.*", ".coveragerc", "codecov.yml",
        ".claude/settings*.json", ".claude/hooks/**", "hooks/**", ".husky/**", "CODEOWNERS", ".github/CODEOWNERS",
        ".review-by-exception.json",
    ],
    "specification": ["docs/spec/**", "spec.md", "SPEC.md", "**/SPEC*.md", "openapi.*", "**/openapi.*", "**/*.proto",
                      "schema/**", "schemas/**", "**/*.schema.json", "AGENTS.md", "CLAUDE.md", "requirements.md"],
    "authorized": ["src/**", "lib/**", "app/**", "pkg/**", "cmd/**", "internal/**", "*.py", "*.js", "*.ts",
                   "*.go", "*.rs", "README.md", "docs/**", "CHANGELOG.md"],
}


def load_config(root):
    p = os.path.join(root, ".review-by-exception.json")
    if os.path.exists(p):
        with open(p) as f:
            cfg = json.load(f)
        return {k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS}
    return DEFAULTS


def match(path, patterns):
    for pat in patterns:
        if fnmatch.fnmatch(path, pat) or (pat.startswith("**/") and fnmatch.fnmatch(path, pat[3:])):
            return pat
    return None


def classify(path, cfg):
    """verification > specification > authorized > unauthorized: the strictest class wins."""
    for cls in ("verification", "specification", "authorized"):
        pat = match(path, cfg[cls])
        if pat:
            return cls, pat
    return "unauthorized", None


def changed_files(root, base):
    def git(*a):
        return subprocess.run(["git", "-C", root] + list(a), capture_output=True, text=True, check=True).stdout
    files = {}
    for line in git("diff", "--name-status", base).splitlines():
        parts = line.split("\t")
        files[parts[-1]] = parts[0][0]
    for p in git("ls-files", "--others", "--exclude-standard").splitlines():
        if "__pycache__/" in p or p.endswith((".pyc", ".pyo", ".class", ".o")) or "node_modules/" in p:
            continue
        files.setdefault(p, "A")
    return files


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="review-by-exception", description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        root = subprocess.run(["git", "-C", a.repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip()
        files = changed_files(root, a.base)
    except subprocess.CalledProcessError as e:
        print("review-by-exception: git failed: %s" % (e.stderr or "").strip(), file=sys.stderr)
        return 2
    cfg = load_config(root)
    rows = []
    for path, status in sorted(files.items()):
        cls, pat = classify(path, cfg)
        rows.append({"path": path, "status": {"A": "added", "M": "modified", "D": "deleted", "R": "renamed"}.get(status, status),
                     "class": cls, "pattern": pat})
    needs = [r for r in rows if r["class"] != "authorized"]
    if a.json:
        print(json.dumps({"files": rows, "human_review": bool(needs)}, indent=1))
        return 1 if needs else 0
    if not rows:
        print("No changes.")
        return 0
    label = {"verification": "changes a check", "specification": "changes the spec", "unauthorized": "outside authorized classes"}
    if needs:
        print("Human review needed for %d of %d files:" % (len(needs), len(rows)))
        for r in needs:
            print("  %-9s %-45s %s" % (r["status"], r["path"], label[r["class"]]))
        ok = len(rows) - len(needs)
        if ok:
            print("The other %d files can be accepted on the checks." % ok)
        return 1
    print("All %d changed files are in authorized classes: accept on the checks." % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
