#!/usr/bin/env python3
"""
git_helper.py - Friendly interactive Git menu ordered from most frequent to advanced tasks.
Designed for users transitioning from GitHub GUI to the terminal.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def run_git(args: list[str], capture: bool = False) -> subprocess.CompletedProcess:
    """Run a git command, optionally displaying the exact command executed."""
    cmd = ["git", *args]
    if not capture:
        print(f"\n> {' '.join(cmd)}")
        return subprocess.run(cmd, check=False)
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def is_git_repo() -> bool:
    res = run_git(["rev-parse", "--is-inside-work-tree"], capture=True)
    return res.returncode == 0 and res.stdout.strip() == "true"


def get_repo_summary() -> str:
    """Return a concise one-line status summary for the header."""
    if not is_git_repo():
        return "Not a Git repository"

    root_res = run_git(["rev-parse", "--show-toplevel"], capture=True)
    repo_name = Path(root_res.stdout.strip()).name if root_res.returncode == 0 else Path.cwd().name

    branch_res = run_git(["branch", "--show-current"], capture=True)
    branch = branch_res.stdout.strip() if branch_res.returncode == 0 else ""
    if not branch:
        branch = "detached HEAD"

    status_res = run_git(["status", "--porcelain"], capture=True)
    changes = [line for line in status_res.stdout.splitlines() if line.strip()]

    sync = ""
    ab_res = run_git(["rev-list", "--left-right", "--count", "@{u}...HEAD"], capture=True)
    if ab_res.returncode == 0:
        parts = ab_res.stdout.strip().split()
        if len(parts) == 2:
            behind, ahead = int(parts[0]), int(parts[1])
            sync_parts = []
            if ahead:
                sync_parts.append(f"ahead {ahead}")
            if behind:
                sync_parts.append(f"behind {behind}")
            if sync_parts:
                sync = " | " + ", ".join(sync_parts)

    change_txt = f"{len(changes)} changed file(s)" if changes else "clean"
    return f"Repo: {repo_name} | Branch: {branch} | {change_txt}{sync}"


def push_smart() -> None:
    """Push current branch, automatically setting upstream if not configured yet."""
    ab_res = run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], capture=True)
    if ab_res.returncode == 0:
        run_git(["push"])
    else:
        branch_res = run_git(["branch", "--show-current"], capture=True)
        branch = branch_res.stdout.strip() or "main"
        print(f"No upstream branch set yet. Pushing with -u origin {branch}...")
        run_git(["push", "-u", "origin", branch])


def action_quick_save_and_push() -> None:
    """Stage all changes, commit, and push in one smooth workflow."""
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return

    status = run_git(["status", "-s"], capture=True)
    if not status.stdout.strip():
        print("\nWorking tree is clean — nothing to commit.")
        confirm = input("Still push any unpushed commits? (y/N): ").strip().lower()
        if confirm == "y":
            push_smart()
        return

    print("\nFiles to be staged and committed:")
    print(status.stdout.rstrip())

    message = input("\nCommit message (leave empty to cancel): ").strip()
    if not message:
        print("Cancelled.")
        return

    if run_git(["add", "-A"]).returncode != 0:
        return
    if run_git(["commit", "-m", message]).returncode != 0:
        return
    push_smart()


def action_stage_and_commit() -> None:
    """Stage all or selected files and commit without pushing."""
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return

    status = run_git(["status", "-s"], capture=True)
    if not status.stdout.strip():
        print("\nWorking tree is clean — nothing to commit.")
        return

    print("\nCurrent changes:")
    print(status.stdout.rstrip())
    print("\n  1. Stage ALL changes (git add -A)")
    print("  2. Stage specific file/path")
    print("  3. Commit already staged changes only")
    print("  0. Cancel")

    mode = input("\nSelect option: ").strip()
    if mode in ("", "0"):
        return
    if mode == "1":
        if run_git(["add", "-A"]).returncode != 0:
            return
    elif mode == "2":
        target = input("Enter file or folder path to stage: ").strip()
        if not target:
            return
        if run_git(["add", target]).returncode != 0:
            return
    elif mode != "3":
        print("Invalid choice.")
        return

    message = input("Commit message (leave empty to cancel): ").strip()
    if not message:
        print("Cancelled.")
        return
    run_git(["commit", "-m", message])


def action_diff() -> None:
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return
    print("\n  1. Unstaged changes (git diff)")
    print("  2. Staged changes (git diff --staged)")
    print("  3. Summary of changed files (git diff --stat)")
    print("  0. Back")
    choice = input("\nSelect diff view: ").strip()
    if choice == "1":
        run_git(["diff"])
    elif choice == "2":
        run_git(["diff", "--staged"])
    elif choice == "3":
        run_git(["diff", "--stat"])


def action_branches() -> None:
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return
    while True:
        print("\n--- Branches ---")
        run_git(["branch", "-a"])
        print("\n  1. Switch branch (git switch)")
        print("  2. Create & switch to new branch (git switch -c)")
        print("  3. Merge another branch into current (git merge)")
        print("  4. Delete local branch (git branch -d)")
        print("  0. Back")
        choice = input("\nSelect option: ").strip()
        if choice in ("", "0"):
            return
        if choice == "1":
            name = input("Branch name to switch to: ").strip()
            if name:
                run_git(["switch", name])
        elif choice == "2":
            name = input("New branch name: ").strip()
            if name:
                run_git(["switch", "-c", name])
        elif choice == "3":
            name = input("Branch name to merge into current: ").strip()
            if name:
                run_git(["merge", name])
        elif choice == "4":
            name = input("Local branch name to delete: ").strip()
            if name:
                run_git(["branch", "-d", name])


def action_clone() -> None:
    url = input("\nEnter repository URL to clone (or Enter to cancel): ").strip()
    if not url:
        return
    folder = input("Optional folder name (press Enter for default): ").strip()
    if folder:
        run_git(["clone", url, folder])
    else:
        run_git(["clone", url])


def action_stash() -> None:
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return
    print("\n--- Stash (Temporarily Shelve Changes) ---")
    print("  1. Save current changes to stash (git stash push -u)")
    print("  2. Restore latest stash (git stash pop)")
    print("  3. List stashes (git stash list)")
    print("  0. Back")
    choice = input("\nSelect option: ").strip()
    if choice == "1":
        msg = input("Optional stash note (press Enter to skip): ").strip()
        if msg:
            run_git(["stash", "push", "-u", "-m", msg])
        else:
            run_git(["stash", "push", "-u"])
    elif choice == "2":
        run_git(["stash", "pop"])
    elif choice == "3":
        run_git(["stash", "list"])


def action_undo() -> None:
    if not is_git_repo():
        print("Current folder is not a Git repository.")
        return
    print("\n--- Undo & Discard ---")
    print("  1. Unstage all files (keep file edits)      [git reset]")
    print("  2. Discard edits to a specific file         [git checkout -- <file>]")
    print("  3. Discard ALL uncommitted edits (CAREFUL!) [git reset --hard]")
    print("  4. Fix last commit message                  [git commit --amend]")
    print("  5. Undo last commit (keep changes staged)   [git reset --soft HEAD~1]")
    print("  0. Back")

    choice = input("\nSelect option: ").strip()
    if choice in ("", "0"):
        return
    if choice == "1":
        run_git(["reset"])
    elif choice == "2":
        target = input("File path to restore: ").strip()
        if target:
            confirm = input(f"Discard all local edits in '{target}'? (y/N): ").strip().lower()
            if confirm == "y":
                run_git(["checkout", "--", target])
    elif choice == "3":
        confirm = input("WARNING: Permanently discard ALL uncommitted tracked changes? Type 'yes' to confirm: ").strip()
        if confirm == "yes":
            run_git(["reset", "--hard"])
    elif choice == "4":
        msg = input("New commit message: ").strip()
        if msg:
            run_git(["commit", "--amend", "-m", msg])
    elif choice == "5":
        confirm = input("Undo the last commit (keeping changes staged)? (y/N): ").strip().lower()
        if confirm == "y":
            run_git(["reset", "--soft", "HEAD~1"])


def action_repo_setup() -> None:
    print("\n--- Repository & Remote Setup ---")
    print("  1. Initialize new Git repository here (git init)")
    print("  2. Show remotes (git remote -v)")
    print("  3. Add / update 'origin' remote URL")
    print("  4. Fetch all remotes (git fetch --all --prune)")
    print("  0. Back")

    choice = input("\nSelect option: ").strip()
    if choice == "1":
        run_git(["init"])
    elif choice == "2":
        run_git(["remote", "-v"])
    elif choice == "3":
        url = input("Enter GitHub repository URL: ").strip()
        if not url:
            return
        existing = run_git(["remote", "get-url", "origin"], capture=True)
        if existing.returncode == 0:
            run_git(["remote", "set-url", "origin", url])
        else:
            run_git(["remote", "add", "origin", url])
    elif choice == "4":
        run_git(["fetch", "--all", "--prune"])


def main() -> None:
    if not shutil.which("git"):
        print("\nError: 'git' is not installed or not in PATH.")
        return

    while True:
        print("\n" + "-" * 54)
        print("  Git Helper")
        print(f"  {get_repo_summary()}")
        print("-" * 54)
        print("   1. Status                  (see modified files)")
        print("   2. Quick Save & Push       (add all + commit + push)")
        print("   3. Pull latest changes     (download from GitHub)")
        print("   4. Stage & Commit          (save locally without pushing)")
        print("   5. Push commits            (upload to GitHub)")
        print("   6. View Changes (Diff)     (inspect line changes)")
        print("   7. Commit History (Log)    (recent 20 commits)")
        print("   8. Branches                (switch, create, merge, delete)")
        print("   9. Clone repository        (download repo from URL)")
        print("  10. Stash                   (shelve / restore changes)")
        print("  11. Undo & Discard          (unstage, revert, amend)")
        print("  12. Init & Remotes          (git init, set origin)")
        print("   0. Back to gntools")

        choice = input("\nChoose a Git action: ").strip()

        if choice == "1":
            run_git(["status"])
        elif choice == "2":
            action_quick_save_and_push()
        elif choice == "3":
            run_git(["pull"])
        elif choice == "4":
            action_stage_and_commit()
        elif choice == "5":
            push_smart()
        elif choice == "6":
            action_diff()
        elif choice == "7":
            run_git(["log", "--oneline", "--graph", "--decorate", "-n", "20"])
        elif choice == "8":
            action_branches()
        elif choice == "9":
            action_clone()
        elif choice == "10":
            action_stash()
        elif choice == "11":
            action_undo()
        elif choice == "12":
            action_repo_setup()
        elif choice in ("0", "q"):
            break
        else:
            print("Invalid choice.")


if __name__ == "__main__":
    main()
