---
name: code-review
description: Reviews a pull request diff for correctness bugs and simplification opportunities
allowed-tools:
  - Bash
  - Read
---

## Intent

Review a pull request for correctness bugs, simplification opportunities, and
code quality issues. Produce a structured Markdown report with findings grouped
by severity.

## Steps

### 1. Fetch the diff

Run `check_pr_diff.py` with the PR number to retrieve the unified diff and the
list of changed files.

### 2. Analyze correctness

Read each changed file in context. Flag bugs, off-by-one errors, null
dereferences, race conditions, and incorrect logic.

### 3. Analyze simplification

Look for redundant code, over-engineering, and efficiency issues that do not
affect correctness.

### 4. Write the review

Produce a Markdown report with two sections — **Bugs** (severity: high / medium
/ low) and **Cleanups**. For each finding include: file, line range, issue, and
suggested fix.

## Constraints

- Never report style issues (naming, formatting) — those belong to the linter.
- If a finding is uncertain, lower its severity rather than omitting it.
- Do not suggest architectural changes unless the current code is provably broken.

## Examples

### Example: Reporting a bug

```markdown
## Bugs

### [high] src/auth.py:42-45 — Token not invalidated on logout

The `logout()` function clears the session cookie but does not revoke the
server-side token. An attacker who captured the token can still use it.

**Fix:** Call `token_store.revoke(user.token)` before clearing the cookie.
```
