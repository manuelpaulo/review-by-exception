---
name: review-by-exception
description: "Decide which parts of a change a human must review: changes to tests, CI, lint or hook configuration (the checks), to specifications, or outside authorized classes. Use before opening a pull request, when asked to make failing checks pass, or when reviewing agent-written changes. Based on arXiv:2612.01434."
---

# review-by-exception

Accept code on independent checks, and send to a human only what changes the
checks, the spec, or falls outside the authorized classes (arXiv:2612.01434).

## Procedure

1. When a check fails and the code is wrong, fix the code. If the check looks
   wrong or contradicts the spec, stop and ask: do not change either side just
   to make it pass.
2. Before finishing, run `python3 rbe.py --base <branch base>` (next to this
   file) and read the classes.
3. Report the files that need human review and why (check, spec, outside
   authorized classes) at the top of your summary or PR description.

## Example

```text
$ python3 rbe.py --base origin/main
Human review needed for 1 of 3 files:
  modified  tests/test_money.py                           changes a check
The other 2 files can be accepted on the checks.
```

## Validation

`rbe.py` exits 0 when every changed file is in an authorized class; otherwise
the summary names each file that needs review.

## If something goes wrong

- A file is in the wrong class: adjust `.review-by-exception.json` in the
  repository root (that file is itself a check, so the change needs review).
- Not a git repository: list the changed files and classify them by hand.
