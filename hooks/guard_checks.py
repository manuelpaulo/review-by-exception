#!/usr/bin/env python3
"""review-by-exception hook: the agent may not change the checks without asking.

PreToolUse on Edit/Write/MultiEdit. If the target file is a verification
mechanism or a specification (by .review-by-exception.json or the defaults),
the edit is held with "ask", so a human approves changes to the checks; all
other edits pass. Matches the first rule of review by exception
(arXiv:2612.01434). RBE_HOOK_DISABLE=1 turns it off. Fails open.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "review-by-exception"))
import rbe  # noqa: E402


def handle(event):
    if os.environ.get("RBE_HOOK_DISABLE") == "1" or event.get("tool_name") not in ("Edit", "MultiEdit", "Write", "NotebookEdit"):
        return None
    cwd = event.get("cwd") or os.getcwd()
    top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = top.stdout.strip() if top.returncode == 0 else cwd
    p = str((event.get("tool_input") or {}).get("file_path") or (event.get("tool_input") or {}).get("notebook_path") or "")
    full = os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd, p))
    if not full.startswith(os.path.realpath(root) + os.sep):
        return None
    rel = os.path.relpath(full, os.path.realpath(root)).replace(os.sep, "/")
    cls, pat = rbe.classify(rel, rbe.load_config(root))
    if cls not in ("verification", "specification"):
        return None
    what = "a check (test, CI, lint or hook configuration)" if cls == "verification" else "a specification"
    reason = ("review-by-exception: %s is %s (matches %s). Changes to the checks need a human's approval: "
              "if the code is wrong, fix the code; if the check looks wrong or contradicts the spec, stop and ask the user "
              "instead of changing either side to make it pass." % (rel, what, pat))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": reason}}


def main():
    try:
        raw = sys.stdin.read()
        out = handle(json.loads(raw) if raw.strip() else {})
        if out:
            print(json.dumps(out))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
