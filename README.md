# Skills

**Agent skills for shipping software: build it, understand it, keep it clean.**

[![Claude Code plugins](https://img.shields.io/badge/Claude_Code-plugin_marketplace-d97757)](#install)
[![Agent Skills](https://img.shields.io/badge/format-Agent_Skills-blue)](https://agentskills.io)
[![License](https://img.shields.io/badge/license-MIT_%2F_GPL--3.0-lightgrey)](#license)

| | Skill | What it does |
|---|---|---|
| 🏭 | [**factory**](plugins/factory/README.md) | Label a GitHub issue, get a reviewed pull request. |
| 🧭 | [**walk-prs**](skills/walk-prs/README.md) | Go through your open PRs one at a time until you understand them well enough to merge. |
| 🔍 | [**slop-hunt**](skills/slop-hunt/README.md) | Find the low-value code careless or AI-assisted work leaves behind, ranked by harm. |

The three fit together: **factory** writes the pull requests, **walk-prs** helps
you decide on them, and **slop-hunt** keeps the codebase from rotting.

## Install

In Claude Code, add the marketplace once:

```
/plugin marketplace add melihucar/skills
```

Then install what you want:

```
/plugin install factory@melihucar-skills
/plugin install walk-prs@melihucar-skills
/plugin install slop-hunt@melihucar-skills
```

<details>
<summary>Install by hand, or use with another agent</summary>

`walk-prs` and `slop-hunt` are plain
[Agent Skills](https://agentskills.io): copy the folder wherever your agent
loads skills from.

```bash
git clone https://github.com/melihucar/skills.git
cp -R skills/skills/walk-prs skills/skills/slop-hunt ~/.claude/skills/
```

`factory` is for Claude Code only, and has agents to copy too:
[see its install notes](plugins/factory/README.md#install).

</details>

## 🏭 factory

A software factory for your GitHub issues. Intake decides whether an issue is
worth building, a spec is written, a builder implements it in its own worktree,
your tests run, AI reviewers look at it, and you get a pull request to merge.

![The factory board: jobs move from triage through build and review to done](plugins/factory/assets/board.png)

```
/factory init      # once per repository
/factory run       # work through every issue labelled `factory`
```

It runs commands on your machine and spends real tokens, so read
[**its README**](plugins/factory/README.md) first. It is a modified version of
[ZazenCodes' Software Factory](https://github.com/zazencodes/zazencodes-season-3/tree/main/src/software-factory-claude-code-v2)
by Alexander Galea.

## 🧭 walk-prs

For when pull requests pile up faster than you can understand them.

```
/walk-prs
```

For each PR you get: what changes in plain words, a diagram of what it touches,
the decisions that would be expensive to undo, the risk, a recommendation and
one question. Argue with it as long as you like. It merges only when you say yes
to that PR. [**Read more →**](skills/walk-prs/README.md)

## 🔍 slop-hunt

Copied helpers, swallowed errors, silenced type checks, invented APIs, tests that
cannot fail, docs that say something the code does not do. `slop-hunt` finds it,
proves it and ranks it, judged against your repository's own conventions.

```
/slop-hunt              # the whole repository
/slop-hunt --diff       # only what this branch changes
```

It reads and reports; it fixes only when you ask.
[**Read more →**](skills/slop-hunt/README.md)

## License

[MIT](LICENSE), except `factory` (everything under `plugins/factory/`), which is
[GPL-3.0](plugins/factory/LICENSE) because it is a modified version of GPL-3.0
code.
