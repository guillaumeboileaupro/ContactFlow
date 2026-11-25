"""Check the repository workspace policy without changing Git state."""
import subprocess
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    worktrees = [
        Path(line[9:]).resolve()
        for line in result.stdout.splitlines()
        if line.startswith("worktree ")
    ]
    if worktrees != [root]:
        print(
            "Workspace policy violation: expected only the main repository worktree.",
            file=sys.stderr,
        )
        return 1
    print("Workspace check passed: only the main repository worktree is registered.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
