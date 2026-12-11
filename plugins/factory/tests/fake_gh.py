#!/usr/bin/env python3
"""A stand-in for the `gh` CLI: the few calls the factory's merge code makes, answered from a JSON
file (FAKE_GH_STATE). Branch heads come from the real bare repository the tests push to.

With `queue` on, the base branch has a merge queue: `gh pr merge` only adds the PR to it and
succeeds, and the PR stays open until the test merges or drops it."""

import json
import os
import subprocess
import sys

PATH = os.environ["FAKE_GH_STATE"]
state = json.loads(open(PATH).read())
args = sys.argv[1:]
state["calls"].append(args)


def done(out="", err="", code=0):
    with open(PATH, "w") as f:
        json.dump(state, f, indent=2)
    if out != "":
        print(out if isinstance(out, str) else json.dumps(out))
    if err:
        print(err, file=sys.stderr)
    sys.exit(code)


def option(name):
    return args[args.index(name) + 1] if name in args else None


def fields():
    """The -f/-F key=value pairs of an `api graphql` call."""
    return dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a in {"-f", "-F"})


def head_of(branch):
    res = subprocess.run(["git", "-C", state["origin"], "rev-parse", f"refs/heads/{branch}"],
                         capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else None


def view(number):
    pr = state["prs"][str(number)]
    if pr["state"] == "OPEN":
        pr["headRefOid"] = head_of(pr["headRefName"]) or pr.get("headRefOid")
    return {"number": int(number), "isDraft": False, "isCrossRepository": False, "mergeable": "MERGEABLE",
            "statusCheckRollup": [{"name": "ci", "status": "COMPLETED", "conclusion": "SUCCESS"}],
            "body": "", "closingIssuesReferences": [], **pr}


def pr_by_id(node_id):
    return state["prs"][node_id.removeprefix("PR_")]


def enqueue(pr):
    pr["inQueue"] = True
    pr["everQueued"] = pr.get("everQueued", 0) + 1


if args[:2] == ["pr", "view"]:
    if args[2] not in state["prs"]:
        done(err="no pull requests found", code=1)
    done(view(args[2]))

if args[:2] == ["pr", "list"]:
    found = [view(n) for n in list(state["prs"])]
    if option("--base"):
        found = [p for p in found if p["baseRefName"] == option("--base")]
    if option("--head"):
        found = [p for p in found if p["headRefName"] == option("--head")]
    if option("--state") == "open":
        found = [p for p in found if p["state"] == "OPEN"]
    done(found)

if args[:2] == ["pr", "merge"]:
    pr = state["prs"][args[2]]
    if not state["queue"]:
        pr["headRefOid"] = head_of(pr["headRefName"])
        pr["state"] = "MERGED"
        done()
    if pr.get("inQueue"):
        done(err=f"! Pull request acme/shop#{args[2]} is already queued to merge")
    enqueue(pr)
    done(err=f"! The merge strategy for {pr['baseRefName']} is set by the merge queue")

if args[:2] == ["pr", "edit"]:
    if option("--base"):
        state["prs"][args[2]]["baseRefName"] = option("--base")
    done()

if args[:2] == ["repo", "view"]:
    done("acme/shop")

if args[:2] == ["api", "graphql"]:
    sent = fields()
    query = sent["query"]
    if "enqueuePullRequest" in query:
        pr = pr_by_id(sent["id"])
        if state.get("enqueue_error"):
            done(err=f"gh: {state['enqueue_error']}", code=1)
        if sent["head"] != head_of(pr["headRefName"]):
            done(err="gh: Head sha didn't match expected head", code=1)
        enqueue(pr)
        done({"data": {"enqueuePullRequest": {"mergeQueueEntry": {"position": 1}}}})
    if "dequeuePullRequest" in query:
        if state.get("dequeue_error"):
            done(err=f"gh: {state['dequeue_error']}", code=1)
        pr_by_id(sent["id"])["inQueue"] = False
        done({"data": {"dequeuePullRequest": {"clientMutationId": None}}})
    number = sent["number"]
    pr = view(number)
    queued = pr.get("inQueue", False) and pr["state"] == "OPEN"
    removed = [{"reason": pr["removalReason"]}] if pr.get("removalReason") else []
    done({"data": {"repository": {"pullRequest": {
        "id": f"PR_{number}", "state": pr["state"],
        "isMergeQueueEnabled": state["queue"] and pr["baseRefName"] == "main",
        "isInMergeQueue": queued,
        "mergeQueueEntry": {"state": "AWAITING_CHECKS", "position": 1} if queued else None,
        "timelineItems": {"nodes": removed}}}}})

if args[0] == "api":
    path = args[1]
    if path == "user":
        done("operator")
    if path == "repos/acme/shop/rules/branches/main":
        rules = [{"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "ci"}],
            "strict_required_status_checks_policy": state.get("strict", False)}}]
        if state["queue"]:
            rules.append({"type": "merge_queue", "parameters": {"merge_method": "SQUASH"}})
        done(rules)
    if path == "repos/acme/shop/branches/main":
        done({})
    if path == "repos/acme/shop/branches/main/protection":
        done(err="Not Found", code=1)
    if "/compare/" in path:
        done(str(state.get("behind_by", 0)))
    done(err=f"fake gh: unknown api path {path}", code=1)

if args[:2] in (["pr", "ready"], ["pr", "comment"], ["pr", "update-branch"], ["issue", "edit"],
                ["issue", "comment"]):
    done()

done(err=f"fake gh: unknown command {' '.join(args)}", code=1)
