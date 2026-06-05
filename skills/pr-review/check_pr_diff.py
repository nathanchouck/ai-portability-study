#!/usr/bin/env python3
"""Fetch a PR diff via the GitHub CLI and print it to stdout."""
import subprocess
import sys


def main() -> None:
    pr_number = sys.argv[1] if len(sys.argv) > 1 else None
    if not pr_number:
        print("Usage: check_pr_diff.py <pr-number>", file=sys.stderr)
        sys.exit(1)

    result = subprocess.run(
        ["gh", "pr", "diff", pr_number],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        sys.exit(result.returncode)

    print(result.stdout)


if __name__ == "__main__":
    main()
