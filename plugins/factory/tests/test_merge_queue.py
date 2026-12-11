"""The factory's merge paths (`job mergeq run`, `job merge`) against a fake GitHub.

    python3 -m unittest discover -s plugins/factory/tests

Real git repositories, a fake `gh` on PATH, nothing leaves the machine."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import warnings
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
BIN = TESTS.parent / "skills" / "factory" / "bin"
SEARCH, FILTERS = "factory/001-search", "factory/002-filters"


class Factory(unittest.TestCase):
    """A repo with its origin, two pull requests (#8 stacked on #7) and their factory jobs."""

    queue = True

    def setUp(self):
        # The script holds its lock files open until the process exits.
        warnings.simplefilter("ignore", ResourceWarning)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.origin, self.repo = self.tmp / "origin.git", self.tmp / "shop"
        self.state = self.tmp / "github.json"
        fake_bin = self.tmp / "bin"
        fake_bin.mkdir()
        (fake_bin / "gh").write_text(f"#!/bin/sh\nexec {sys.executable} {TESTS / 'fake_gh.py'} \"$@\"\n")
        (fake_bin / "gh").chmod(0o755)
        env = mock.patch.dict(os.environ, {
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_GH_STATE": str(self.state),
            "FACTORY_REPO": str(self.repo),
            "FACTORY_HOME": str(self.tmp / "home"),
            "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        })
        env.start()
        self.addCleanup(env.stop)

        self.git("init", "-q", "--bare", "-b", "main", str(self.origin), cwd=self.tmp)
        self.git("clone", "-q", str(self.origin), str(self.repo), cwd=self.tmp)
        self.commit("README.md", "shop\n")
        self.git("push", "-q", "origin", "HEAD:main")
        for branch, start, file in ((SEARCH, "main", "search.txt"), (FILTERS, SEARCH, "filters.txt")):
            self.git("checkout", "-q", "-b", branch, start)
            self.commit(file, file + "\n")
            self.git("push", "-q", "origin", branch)
        self.git("push", "-q", "origin", f"{SEARCH}:refs/pull/7/head", f"{FILTERS}:refs/pull/8/head")
        self.git("checkout", "-q", "main")

        factory = self.repo / ".factory"
        (factory / "jobs").mkdir(parents=True)
        (self.repo / ".git" / "info" / "exclude").write_text(".factory/\n")
        (factory / "config.json").write_text(json.dumps(
            {"base_branch": "main", "merge_poll_seconds": 0, "auto_merge": True, "github_ci": False,
             "pr_reviewers": [], "merge_method": "squash"}))
        (factory / "checks.sh").write_text("exit 0\n")

        pr = {"state": "OPEN", "reviewDecision": "", "mergeStateStatus": "CLEAN"}
        self.write_github({"queue": self.queue, "origin": str(self.origin), "calls": [], "prs": {
            "7": {**pr, "headRefName": SEARCH, "baseRefName": "main"},
            "8": {**pr, "headRefName": FILTERS, "baseRefName": SEARCH}}})
        self.job = self.load_job_script()

    # -- helpers -------------------------------------------------------------

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        (self.repo / name).write_text(text)
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def load_job_script(self):
        sys.modules.pop("factory_env", None)
        loader = SourceFileLoader("job_under_test", str(BIN / "job"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        return module

    def github(self):
        return json.loads(self.state.read_text())

    def write_github(self, data):
        self.state.write_text(json.dumps(data, indent=2))

    def set_pr(self, number, **changes):
        data = self.github()
        data["prs"][str(number)].update(changes)
        self.write_github(data)

    def merge_on_github(self, number):
        """What GitHub's queue does when the checks pass: squash the branch into main."""
        branch = self.github()["prs"][str(number)]["headRefName"]
        scratch = self.tmp / f"merge-{number}"
        self.git("clone", "-q", str(self.origin), str(scratch), cwd=self.tmp)
        self.git("merge", "-q", "--squash", f"origin/{branch}", cwd=scratch)
        self.git("commit", "-q", "-m", f"squash #{number}", cwd=scratch)
        self.git("push", "-q", "origin", "main", cwd=scratch)
        head = self.git("rev-parse", f"origin/{branch}", cwd=scratch)
        self.set_pr(number, state="MERGED", inQueue=False, headRefOid=head)

    def set_github(self, **changes):
        self.write_github({**self.github(), **changes})

    def push_commit(self, branch, name):
        """Someone else pushes to a PR's branch."""
        scratch = self.tmp / f"push-{name}"
        self.git("clone", "-q", "-b", branch, str(self.origin), str(scratch), cwd=self.tmp)
        (scratch / name).write_text("more\n")
        self.git("add", name, cwd=scratch)
        self.git("commit", "-q", "-m", name, cwd=scratch)
        self.git("push", "-q", "origin", branch, cwd=scratch)

    def comments(self):
        return [c[c.index("--body") + 1] for c in self.calls("pr", "comment")]

    def approve_with_auto_merge(self):
        self.set_pr(8, state="CLOSED")  # nothing else needs the branch
        self.add_job(stage="approve")
        out = self.quiet(self.job.cmd_merge, self.job.load("001-search"))
        self.job.release_locks()
        return out

    def drop_from_queue(self, number, reason):
        self.set_pr(number, inQueue=False, removalReason=reason)

    def add_job(self, number=7, job_id="001-search", branch=SEARCH, stage="needs-human", **extra):
        d = self.repo / ".factory" / "jobs" / job_id
        (d / "round-1").mkdir(parents=True)
        (d / "decision.md").write_text("APPROVE\n")
        worktree = self.repo / ".factory" / "worktrees" / job_id
        self.git("worktree", "add", "-q", str(worktree), branch)
        (d / "job.json").write_text(json.dumps({
            "id": job_id, "issue": number - 4, "title": job_id, "issue_url": "", "pr": number, "pr_url": "",
            "branch": branch, "worktree": str(worktree), "stage": stage, "round": 1, "round_limit": 3,
            "intake": None, "agents": None, "gate": None, "reviews": {}, "cost_usd": 0.0,
            "started": "2020-01-01T00:00:00Z", "ended": None, **extra}))

    def stage(self, job_id="001-search"):
        return json.loads((self.repo / ".factory" / "jobs" / job_id / "job.json").read_text())["stage"]

    def entry(self, number):
        return next((e for e in self.job.read_merge_queue() if e["pr"] == number), None)

    def branches(self):
        return self.git("for-each-ref", "--format=%(refname:short)", "refs/heads", cwd=self.origin).split()

    def calls(self, *prefix):
        return [c for c in self.github()["calls"] if c[:len(prefix)] == list(prefix)]

    def mutations(self, name):
        return [c for c in self.calls("api", "graphql") if any(name in a for a in c)]

    def quiet(self, fn, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fn(*args)
        return out.getvalue()

    def run_queue(self, *between_polls):
        """`job mergeq run` until it exits; the nth callable happens during the nth wait."""
        events, polls = list(between_polls), []

        def sleep(_seconds):
            polls.append(1)
            if len(polls) > 12:
                raise AssertionError(f"still waiting after 12 polls: {self.job.read_merge_queue()}")
            if events:
                events.pop(0)()

        with mock.patch.object(self.job.time, "sleep", sleep):
            return self.quiet(self.job.cmd_mergeq_run)


class MergeQueueRepo(Factory):
    def test_a_queued_pr_is_waited_for_then_cleaned_up(self):
        self.set_pr(8, state="CLOSED")  # nothing else needs the branch
        self.add_job()
        self.quiet(self.job.cmd_mergeq_add, [7])
        wait = lambda: None
        out = self.run_queue(wait, wait, wait, wait, lambda: self.merge_on_github(7))

        self.assertEqual(self.entry(7)["state"], "merged", out)
        self.assertEqual(self.github()["prs"]["7"]["everQueued"], 1)
        self.assertEqual(self.calls("pr", "merge"), [])
        self.assertIn("position 1", out)
        self.assertEqual(self.stage(), "merged")
        self.assertNotIn("factory/001-search", self.branches())

    def test_a_pr_dropped_from_the_queue_stops_with_the_reason(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        out = self.run_queue(lambda: self.drop_from_queue(7, "failed status checks"))

        self.assertEqual(self.entry(7)["state"], "stopped", out)
        self.assertIn("failed status checks", self.entry(7)["note"])
        self.assertNotIn("still in GitHub's merge queue", self.entry(7)["note"])
        self.assertEqual(self.github()["prs"]["7"]["everQueued"], 1, "it must not be queued again")

    def test_one_poll_outside_the_queue_before_the_merge_shows_is_not_a_drop(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        out = self.run_queue(lambda: self.set_pr(7, inQueue=False), lambda: self.merge_on_github(7))

        self.assertEqual(self.entry(7)["state"], "merged", out)

    def test_a_stacked_child_waits_for_its_queued_parent_then_moves_onto_main(self):
        self.add_job()
        self.quiet(self.job.cmd_mergeq_add, [7, 8])
        wait = lambda: None
        self.run_queue(wait, wait, wait, wait, lambda: self.merge_on_github(7))
        self.assertEqual(self.entry(7)["state"], "merged")
        self.assertEqual(self.entry(8)["state"], "queued", self.entry(8)["note"])

        out = self.run_queue(wait, wait, lambda: self.merge_on_github(8))
        self.assertEqual(self.entry(8)["state"], "merged", out)
        self.assertEqual(self.github()["prs"]["8"]["baseRefName"], "main")

    def test_a_branch_behind_main_is_queued_without_being_updated(self):
        data = self.github()
        data.update(strict=True, behind_by=3)
        data["prs"]["7"]["mergeStateStatus"] = "BEHIND"
        self.write_github(data)
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue(lambda: self.merge_on_github(7))

        self.assertEqual(self.calls("pr", "update-branch"), [])
        self.assertEqual(self.entry(7)["state"], "merged")

    def test_a_queue_that_refuses_the_pr_stops_it_after_three_tries(self):
        data = self.github()
        data["enqueue_error"] = "Pull request is not mergeable"
        self.write_github(data)
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue()

        self.assertEqual(self.entry(7)["state"], "stopped")
        self.assertIn("not mergeable", self.entry(7)["note"])
        self.assertEqual(len(self.mutations("enqueuePullRequest")), 3)

    def test_removing_a_pr_takes_it_out_of_githubs_queue(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.set_pr(7, inQueue=True)
        out = self.quiet(self.job.cmd_mergeq_remove, [7])

        self.assertIsNone(self.entry(7))
        self.assertFalse(self.github()["prs"]["7"]["inQueue"], out)

    def test_changes_requested_while_queued_takes_it_out_and_stops(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue(lambda: self.set_pr(7, reviewDecision="CHANGES_REQUESTED"))

        self.assertEqual(self.entry(7)["state"], "stopped")
        self.assertIn("requested changes", self.entry(7)["note"])
        self.assertFalse(self.github()["prs"]["7"]["inQueue"])

    def test_giving_up_says_the_pr_is_still_in_githubs_queue(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.job.CONFIG["merge_wait_hours"] = 0
        self.run_queue()

        self.assertEqual(self.entry(7)["state"], "stopped")
        self.assertIn("still in GitHub's merge queue", self.entry(7)["note"])

    def test_a_failed_removal_keeps_the_entry_so_it_can_be_retried(self):
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.set_pr(7, inQueue=True)
        self.set_github(dequeue_error="HTTP 502")
        with self.assertRaises(SystemExit):
            self.quiet(self.job.cmd_mergeq_remove, [7])
        self.assertEqual(self.entry(7)["state"], "stopped", "the processor must not queue it again")
        self.assertIn("may still merge", self.entry(7)["note"])

        self.set_github(dequeue_error=None)
        self.quiet(self.job.cmd_mergeq_remove, [7])
        self.assertIsNone(self.entry(7))
        self.assertFalse(self.github()["prs"]["7"]["inQueue"])

    def test_a_pr_that_cannot_be_held_back_is_reported_as_still_queued(self):
        self.quiet(self.job.cmd_mergeq_add, [7])

        def reviewer_objects_while_github_is_failing():
            self.set_pr(7, reviewDecision="CHANGES_REQUESTED")
            self.set_github(dequeue_error="HTTP 502")

        self.run_queue(reviewer_objects_while_github_is_failing)
        self.assertEqual(self.entry(7)["state"], "stopped")
        self.assertIn("still in GitHub's merge queue", self.entry(7)["note"])

    def test_a_blocked_status_is_left_to_github_to_judge(self):
        self.set_pr(7, mergeStateStatus="BLOCKED")
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue(lambda: self.merge_on_github(7))
        self.assertEqual(len(self.mutations("enqueuePullRequest")), 1)
        self.assertEqual(self.entry(7)["state"], "merged")

    def test_a_blocked_pr_that_github_refuses_is_waited_for(self):
        self.set_pr(7, mergeStateStatus="BLOCKED")
        self.set_github(enqueue_error="A conversation must be resolved")
        self.quiet(self.job.cmd_mergeq_add, [7])
        entry = self.entry(7)
        for _ in range(5):
            result, note = self.job.merge_step(entry)
        self.assertEqual(result, "wait")
        self.assertIn("conversation must be resolved", note)

    def test_auto_merge_does_not_ask_a_human_to_merge(self):
        self.approve_with_auto_merge()
        said = "\n".join(self.comments())
        self.assertNotIn("ready for your review and merge", said)
        self.assertIn("merge queue", said)
        self.assertFalse([c for c in self.calls("issue", "edit") if "--add-label" in c])

    def test_auto_merge_does_not_queue_commits_pushed_after_approval(self):
        self.approve_with_auto_merge()
        self.push_commit(SEARCH, "late.txt")
        self.run_queue()
        self.assertEqual(self.entry(7)["state"], "stopped")
        self.assertIn("after the factory approved it", self.entry(7)["note"])
        self.assertEqual(self.mutations("enqueuePullRequest"), [])

        # Asking for the merge by hand covers what is on the branch now.
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue(lambda: self.merge_on_github(7))
        self.assertEqual(self.entry(7)["state"], "merged")

    def test_the_factorys_own_branch_update_keeps_the_approval(self):
        self.approve_with_auto_merge()
        self.push_commit("main", "other.txt")  # main moved, and GitHub reports a conflict
        self.set_pr(7, mergeable="CONFLICTING")
        wait = lambda: None
        out = self.run_queue(lambda: self.set_pr(7, mergeable="MERGEABLE"), wait, lambda: self.merge_on_github(7))
        self.assertEqual(self.entry(7)["state"], "merged", out)

    def test_a_new_approval_replaces_the_one_still_queued(self):
        self.approve_with_auto_merge()
        self.push_commit(SEARCH, "fix.txt")
        head = self.git("rev-parse", SEARCH, cwd=self.origin)
        self.quiet(self.job.cmd_mergeq_add, [7], head)  # what `job merge` does after approving again
        out = self.run_queue(lambda: self.merge_on_github(7))
        self.assertEqual(self.entry(7)["state"], "merged", out)

    def test_an_approval_that_arrives_during_a_poll_is_not_overwritten(self):
        self.approve_with_auto_merge()
        real_step = self.job.merge_step

        def step_that_loses_the_race(entry):
            self.job.merge_step = real_step
            self.push_commit(SEARCH, "fix.txt")
            self.quiet(self.job.cmd_mergeq_add, [7], self.git("rev-parse", SEARCH, cwd=self.origin))
            raise self.job.Stop("judged against the old approval")

        self.job.merge_step = step_that_loses_the_race
        wait = lambda: None
        out = self.run_queue(wait, wait, lambda: self.merge_on_github(7))
        self.assertEqual(self.entry(7)["state"], "merged", out)
        self.assertNotIn("old approval", out)

    def test_a_child_keeps_waiting_while_its_parent_is_being_removed(self):
        self.quiet(self.job.cmd_mergeq_add, [7, 8])
        self.set_pr(7, inQueue=True)
        self.set_github(dequeue_error="HTTP 502")
        with self.assertRaises(SystemExit):
            self.quiet(self.job.cmd_mergeq_remove, [7])
        result, note = self.job.merge_step(self.entry(8))
        self.assertEqual(result, "orphan", note)

    def test_auto_merge_asks_a_person_when_the_pr_cannot_be_queued(self):
        def unreachable(_number):
            raise self.job.Refused("HTTP 502")

        self.job.find_pr = unreachable
        self.approve_with_auto_merge()
        self.assertIsNone(self.entry(7))
        self.assertIn("ready for your review and merge", "\n".join(self.comments()))
        self.assertTrue([c for c in self.calls("issue", "edit") if "--add-label" in c])

    def test_auto_merge_hands_the_pr_to_the_queue_and_keeps_its_branch(self):
        out = self.approve_with_auto_merge()

        self.assertIn(SEARCH, self.branches(), out)
        self.assertEqual(self.calls("pr", "merge"), [])
        self.assertEqual(self.stage(), "needs-human")
        self.assertEqual(self.entry(7)["state"], "queued")

        self.run_queue(lambda: self.merge_on_github(7))
        self.assertEqual(self.stage(), "merged")
        self.assertNotIn(SEARCH, self.branches())


class RepoWithoutQueue(Factory):
    queue = False

    def test_the_queue_merges_the_pr_directly(self):
        self.add_job()
        self.quiet(self.job.cmd_mergeq_add, [7])
        self.run_queue()

        merge = self.calls("pr", "merge")
        self.assertEqual(len(merge), 1)
        self.assertEqual(merge[0][:4], ["pr", "merge", "7", "--squash"])
        self.assertIn("--match-head-commit", merge[0])
        self.assertEqual(self.mutations("enqueuePullRequest"), [])
        self.assertEqual(self.entry(7)["state"], "merged")
        self.assertEqual(self.stage(), "merged")

    def test_a_branch_behind_a_strict_base_is_still_updated(self):
        data = self.github()
        data.update(strict=True, behind_by=3)
        self.write_github(data)
        self.quiet(self.job.cmd_mergeq_add, [7])

        entry = self.entry(7)
        result, note = self.job.merge_step(entry)
        self.assertEqual((result, len(self.calls("pr", "update-branch"))), ("wait", 1), note)

    def test_a_blocked_pr_is_not_merged(self):
        self.set_pr(7, mergeStateStatus="BLOCKED")
        self.quiet(self.job.cmd_mergeq_add, [7])
        result, note = self.job.merge_step(self.entry(7))
        self.assertEqual((result, self.calls("pr", "merge")), ("wait", []), note)

    def test_auto_merge_merges_at_once_and_deletes_the_branch(self):
        self.set_pr(8, state="CLOSED")  # nothing else needs the branch
        self.add_job(stage="approve")
        self.quiet(self.job.cmd_merge, self.job.load("001-search"))

        self.assertEqual(len(self.calls("pr", "merge")), 1)
        self.assertEqual(self.stage(), "merged")
        self.assertNotIn(SEARCH, self.branches())
        self.assertIsNone(self.entry(7))


if __name__ == "__main__":
    unittest.main()
