"""Offline tests for review-by-exception."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "skills", "review-by-exception", "rbe.py")
HOOK = os.path.join(HERE, "..", "hooks", "guard_checks.py")
sys.path.insert(0, os.path.dirname(TOOL))
import rbe  # noqa: E402


class ClassifyTest(unittest.TestCase):
    def test_defaults(self):
        c = lambda p: rbe.classify(p, rbe.DEFAULTS)[0]  # noqa: E731
        self.assertEqual(c("tests/test_app.py"), "verification")
        self.assertEqual(c("pkg/foo_test.go"), "verification")
        self.assertEqual(c("web/a.spec.ts"), "verification")
        self.assertEqual(c(".github/workflows/ci.yml"), "verification")
        self.assertEqual(c("pyproject.toml"), "unauthorized")
        self.assertEqual(c("api/openapi.yaml"), "specification")
        self.assertEqual(c("src/app.py"), "authorized")
        self.assertEqual(c("app.py"), "authorized")
        self.assertEqual(c("Dockerfile"), "unauthorized")


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        g = lambda *a: subprocess.run(["git", "-C", self.d] + list(a), check=True, capture_output=True)  # noqa: E731
        g("init", "-q"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
        for p in ("src/app.py", "tests/test_app.py"):
            os.makedirs(os.path.dirname(os.path.join(self.d, p)), exist_ok=True)
            with open(os.path.join(self.d, p), "w") as f:
                f.write("x = 1\n")
        g("add", "."); g("commit", "-qm", "i")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_tool(self, *a):
        return subprocess.run([sys.executable, TOOL, "--repo", self.d] + list(a), capture_output=True, text=True)

    def write(self, p, s="y = 2\n"):
        os.makedirs(os.path.dirname(os.path.join(self.d, p)) or self.d, exist_ok=True)
        with open(os.path.join(self.d, p), "w") as f:
            f.write(s)

    def test_code_only_is_accepted(self):
        self.write("src/app.py")
        p = self.run_tool()
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("accept on the checks", p.stdout)

    def test_test_change_needs_review(self):
        self.write("src/app.py")
        self.write("tests/test_app.py")
        self.write("Dockerfile", "FROM x\n")
        p = self.run_tool("--json")
        self.assertEqual(p.returncode, 1)
        d = {r["path"]: r["class"] for r in json.loads(p.stdout)["files"]}
        self.assertEqual(d, {"src/app.py": "authorized", "tests/test_app.py": "verification", "Dockerfile": "unauthorized"})

    def test_config_file(self):
        with open(os.path.join(self.d, ".review-by-exception.json"), "w") as f:
            json.dump({"authorized": ["src/**", "Dockerfile"]}, f)
        subprocess.run(["git", "-C", self.d, "add", "."], check=True)
        subprocess.run(["git", "-C", self.d, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "cfg"], check=True)
        self.write("Dockerfile", "FROM y\n")
        self.assertEqual(self.run_tool().returncode, 0)

    def test_hook(self):
        def hook(path):
            ev = {"tool_name": "Edit", "cwd": self.d, "tool_input": {"file_path": os.path.join(self.d, path)}}
            return subprocess.run([sys.executable, HOOK], input=json.dumps(ev), capture_output=True, text=True).stdout
        out = json.loads(hook("tests/test_app.py"))["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "ask")
        self.assertIn("stop and ask the user", out["permissionDecisionReason"])
        self.assertEqual(hook("src/app.py"), "")


if __name__ == "__main__":
    unittest.main()
