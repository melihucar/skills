# 🧭 walk-prs

**Understand your pull requests well enough to merge them.**

Agents open pull requests faster than anyone can read them. `walk-prs` goes
through your open PRs with you, one at a time: it reads the diff, explains what
was built, answers your questions, records what you decide and does the merging
and waiting.

## Install

```
/plugin marketplace add melihucar/skills
/plugin install walk-prs@melihucar-skills
```

Or copy this folder into your agent's skills directory. It needs the
[`gh`](https://cli.github.com/) CLI, signed in.

## Use

```
/walk-prs
```

Plain words work too, in any language: "let's review my PRs", "walk me through
what's ready to merge".

## What you get

First an agenda: every open PR you authored, ready ones first, parents before the
PRs stacked on them. Then one brief per PR:

1. **State:** size, approvals, CI, conflicts, dependencies.
2. **Recommendation:** merge, merge and follow up, or fix first.
3. **Before → after:** one concrete scenario, no code knowledge needed.
4. **How it's built:** diagrams of the flow, schema and dependencies it touches.
5. **Decisions baked in:** the choices that would be expensive to undo.
6. **Risk:** what changes for existing users and data, and how to roll back.
7. **Proof:** what the tests cover, and the most important thing they don't.
8. **One question**, and then it waits for you.

A diagram in the terminal looks like this:

```
╔═╗ new    ┌─┐ existing    * changed

  POST /orders/{id}/notes
              │
              ▼
  ╔═══════════════════════╗
  ║ NoteController        ║   validates input
  ╚═══════════╤═══════════╝
              ▼
  ╔═══════════════════════╗
  ║ AddOrderNoteHandler   ║   one note per user per order
  ╚═══════════╤═══════════╝
              ▼
  ╔═══════════════════════╗
  ║ order_notes           ║
  ╚═══════════════════════╝
```

Small PRs get about ten lines. Large ones get a map, and you pick which area to
open.

## Rules it keeps

- **Every merge needs your yes for that PR.** A yes for one is not a yes for the
  next.
- It never bypasses branch protection.
- It says what it read and what it did not verify.
- A decision made in the conversation is written into the issue or doc, not left
  in the chat.

It is not a bug hunt. For that, use a code review.

## License

[MIT](../../LICENSE)
