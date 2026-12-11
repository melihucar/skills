"""Where the factory is, for whichever repo it runs in.

The skill, agents and scripts are installed once per machine. Settings are
deep-merged (lists replace) from the skill's config.json, then
~/.claude/factory/config.json (yours, for every repo; survives updates), then
the repo's .factory/config.json. Each repo keeps its own state in
`<repo>/.factory/` (gitignored through .git/info/exclude):

  .factory/config.json   this repo's overrides
  .factory/checks.sh     the repo's checks; the gate runs it
  .factory/notes/        optional per-agent tailoring, <agent-name>.md
  .factory/jobs/         runtime state
  .factory/worktrees/    one git worktree per job

The repo is the main checkout of the git repository the current directory is
in (a job worktree resolves to its main checkout), or FACTORY_REPO when set.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
BIN = SKILL / "bin"
# Machine-wide state shared by every repo's factory: the repo registry and the
# user's settings. Kept outside the skill so updating the skill doesn't wipe it.
HOME_STATE = Path(os.environ.get("FACTORY_HOME") or Path.home() / ".claude" / "factory")
REGISTRY = HOME_STATE / "repos.json"
USER_CONFIG = HOME_STATE / "config.json"


def _fail(msg):
    print(f"factory: {msg}", file=sys.stderr)
    sys.exit(2)


def _main_checkout():
    if os.environ.get("FACTORY_REPO"):
        return Path(os.environ["FACTORY_REPO"]).resolve()
    for start in (os.getcwd(), os.environ.get("CLAUDE_PROJECT_DIR")):
        if not start:
            continue
        res = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             cwd=start, capture_output=True, text=True)
        if res.returncode == 0:
            return Path(res.stdout.strip()).resolve().parent
    _fail("not inside a git repository")


def _merge(base, over):
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


REPO = _main_checkout()
FACTORY = REPO / ".factory"
JOBS = FACTORY / "jobs"
WORKTREES = FACTORY / "worktrees"
CHECKS = FACTORY / "checks.sh"
DEFAULTS = json.loads((SKILL / "config.json").read_text())
if USER_CONFIG.exists():
    DEFAULTS = _merge(DEFAULTS, json.loads(USER_CONFIG.read_text()))


def load_config(require_init=True):
    local = FACTORY / "config.json"
    if not local.exists():
        if require_init:
            _fail(f"{REPO} has no .factory/config.json; run {BIN / 'init'} from the repo first")
        return dict(DEFAULTS)
    cfg = _merge(DEFAULTS, json.loads(local.read_text()))
    cfg["base_branch"] = cfg.get("base_branch") or resolve_base(cfg)
    register(REPO)
    return cfg


def registered_repos():
    """{name: path} of every repo whose factory ran on this machine and still exists."""
    try:
        repos = json.loads(REGISTRY.read_text())
    except (OSError, ValueError):
        return {}
    return {n: p for n, p in repos.items() if (Path(p) / ".factory" / "config.json").exists()}


def register(repo):
    """Add `repo` to the registry under its folder name (suffixed when two repos share one)."""
    repos = registered_repos()
    if str(repo) in repos.values():
        return
    name, k = repo.name, 2
    while name in repos:
        name, k = f"{repo.name}-{k}", k + 1
    repos[name] = str(repo)
    HOME_STATE.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY.with_suffix(".tmp")
    tmp.write_text(json.dumps(repos, indent=2) + "\n")
    tmp.replace(REGISTRY)


def repo_name(repo=None):
    repo = str(repo or REPO)
    return next((n for n, p in registered_repos().items() if p == repo), Path(repo).name)


def resolve_base(cfg):
    """The first of `base_branch_preference` that origin has, else the GitHub default branch."""
    for branch in cfg.get("base_branch_preference", []):
        res = subprocess.run(["git", "ls-remote", "--exit-code", "--heads", "origin", branch],
                             cwd=REPO, capture_output=True, text=True)
        if res.returncode == 0:
            return branch
    res = subprocess.run(["gh", "repo", "view", "--json", "defaultBranchRef", "--jq", ".defaultBranchRef.name"],
                         cwd=REPO, capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        _fail(f"can't resolve the base branch: {res.stderr.strip()}")
    return res.stdout.strip()
