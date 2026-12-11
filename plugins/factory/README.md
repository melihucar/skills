# 🏭 factory

**Label a GitHub issue. Get a reviewed pull request.**

[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
![Claude Code](https://img.shields.io/badge/Claude_Code-plugin-d97757)
![Platform](https://img.shields.io/badge/platform-macOS_%7C_Linux-lightgrey)

A software factory for Claude Code. One session works through your queue of
issues: it decides what is worth building, writes a spec, builds it, runs your
tests, has AI reviewers look at it and hands you a pull request.

> A modified version of [Software Factory for Claude Code (v2)](https://github.com/zazencodes/zazencodes-season-3/tree/main/src/software-factory-claude-code-v2)
> by Alexander Galea ([ZazenCodes](https://zazencodes.com/)), under the same
> GPL-3.0 license. [What we changed](#where-this-comes-from).

![The factory board: jobs move from triage through build and review to done](assets/board.png)

<sub>Screenshots show invented demo data.</sub>

## How it works

```mermaid
flowchart LR
    I([GitHub issue]) --> A[Intake] --> S[Spec] --> B[Build] --> C{Your checks<br/>+ CI}
    C -- pass --> R[AI review] --> P[Approve] --> PR([Pull request])
    C -- fail --> B
    R -- findings --> T[Triage] -- valid --> B
```

| Step | What happens |
|---|---|
| **Intake** | Decides whether the issue is worth building, at what scope and risk. |
| **Spec** | Writes testable acceptance criteria. |
| **Build** | Implements them in a separate git worktree and opens a draft PR. |
| **Checks** | Runs your repo's tests and lint, then waits for GitHub CI. |
| **Review** | Code, security, UX and UI reviewers, depending on what changed. |
| **Triage** | Judges every finding before the builder acts on it. |
| **Approve** | Hands the PR to you, or merges it if you turned on `auto_merge`. |

State lives in files, so a new session resumes where the last one stopped.

## Quick start

**1. Install**

```
/plugin marketplace add melihucar/skills
/plugin install factory@melihucar-skills
```

**2. Set up a repository** (once). It asks you about each setting and writes your
checks script.

```
/factory init
```

**3. Label a small issue `factory`, then run it**

```
/factory run
```

## Before you run it

> [!WARNING]
> - **It runs shell commands on your machine, pushes branches and opens PRs**,
>   with your `git` and `gh` credentials.
> - **The queue label is the trust boundary.** Anyone who can label an issue
>   (and, if you set `assignees`, assign it) can make the factory work on it.
>   Issue text reaches agents as quoted data, which lowers the risk of prompt
>   injection but does not remove it. Read an issue before you label it.
> - **It is expensive.** Each job starts several agents, mostly on strong
>   models, for up to three build rounds. Start with `concurrency: 1` and one
>   small issue.
>
> Merging is off by default: you merge.

## Commands

| Command | What it does |
|---|---|
| `/factory init` | Set up the current repo. |
| `/factory run` | Work through the queue, and resume unfinished jobs. |
| `/factory run <n>` | Run issue `n` now. |
| `/factory merge <n>...` | Merge PRs in order. Never bypasses branch protection. |
| `/factory dashboard` | Open the dashboard. |
| `/factory <anything>` | Ask about a job, give feedback, or file a feature. |

If another command already uses the name, call it as `/factory:factory`.

## Dashboard

One local server (`localhost:47100`) for every repository on your machine. The
home page shows which projects are waiting on you; each project has a board like
the one above, with every job's files and what it cost.

<img src="assets/home.png" alt="Dashboard home page listing four projects with how many jobs are waiting and running" width="620">

## Requirements

- Claude Code
- `git`, and `gh` signed in with permission to push and manage labels
- Python 3.10 or later
- macOS or Linux (developed on macOS; Windows is not supported)
- Access to the `opus` and `sonnet` models. High-risk code review uses `fable`
  by default; [change it](#settings) if your plan doesn't include it.

Optional. The agents work without these, and do better with them:

| Add-on | Used by |
|---|---|
| `superpowers` plugin | builder, triager |
| [`slop-hunt`](../../skills/slop-hunt/README.md) | code reviewer |
| `design` plugin (`accessibility-review`) | UX reviewer |
| `agent-browser` CLI | builder, UX and UI reviewers, to look at pages. Without it they review the code only. |

## Settings

Three layers, each overriding the one before:

1. [`config.json`](skills/factory/config.json), shipped with the skill. Don't
   edit it: an update replaces it.
2. `~/.claude/factory/config.json`, your defaults for every repo.
3. `<repo>/.factory/config.json`, one repo's settings.

You only write the keys you change. For example, to review high-risk changes on
`opus` instead of `fable`:

```json
{ "routing": { "high": { "code": "opus" } } }
```

`<repo>/.factory/notes/<agent>.md` tailors one agent to your repo: its hot
spots, conventions and users. `init` writes a first version from your docs.

In your repository, `init` writes only to `.factory/` and `.git/info/exclude`, so
nothing is added to its history. It also creates the factory's labels on GitHub.

## Install

As a plugin (recommended), see [Quick start](#quick-start). Or copy it by hand,
which gives you the short agent names:

```bash
git clone https://github.com/melihucar/skills.git
cp -R skills/plugins/factory/skills/factory ~/.claude/skills/
cp skills/plugins/factory/agents/*.md ~/.claude/agents/
```

Use one way, not both.

## Where this comes from

The factory started as
[Software Factory for Claude Code (v2)](https://github.com/zazencodes/zazencodes-season-3/tree/main/src/software-factory-claude-code-v2)
by Alexander Galea ([ZazenCodes](https://zazencodes.com/)). We took it at commit
`de4598a` and have been modifying it since 1 December 2026.

**From the original:** the heart of it. One Claude Code session that takes
labelled issues through intake, spec, build, a script-run gate, parallel
reviewers and an approver; a git worktree per job; state in files, so a dead
session can be resumed; scripts that refuse illegal stage changes; the job board
and the cost of each job.

**What we changed:**

| | Original | This version |
|---|---|---|
| Install | Copied into each project | Installed once as a plugin. Each repo gets a git-ignored `.factory/`, set up by `/factory init`. |
| Settings | One file per project | Shipped defaults, then yours, then the repo's |
| Merging | The approver merges what it approves | Off by default; you merge |
| Review findings | Go straight to the builder | A triager first judges which ones are right |
| Models | Haiku or Sonnet review code; Opus always builds | Stronger reviewers; the builder's model follows the issue's risk and steps up after a failed round |
| Dashboard | One board per project | One server for every repo, with a projects home page |

**What we added:**

- **Issue triage:** for issues labelled `needs-triage`, check the bug or request
  against the code and wait for your approval before building.
- **GitHub reviews:** act on the comments people and bots leave on the PR, reply
  on each thread and ask for review again.
- **CI in the gate:** a red GitHub check goes back to the builder.
- **Merge queue:** `/factory merge` merges the PRs you name, in order. On a
  branch with a GitHub merge queue, it adds them to that queue and watches them.
- **Blocked jobs:** a job that waits on another issue is parked and resumes when
  that issue closes.
- **Stacked PRs** for work that builds on an open PR.
- **Merge conflicts:** the safe ones are resolved by script, the rest by the
  builder.
- **Assignee filter:** only work on issues assigned to the people you list.

Questions and bugs about this version belong in this repository, not with the
original author.

## License

[GPL-3.0](LICENSE), like the original. If you distribute a modified version, it
has to be GPL-3.0 too.
