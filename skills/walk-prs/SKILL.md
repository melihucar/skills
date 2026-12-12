---
name: walk-prs
description: Use when the user wants to go through their own open pull requests together, one at a time, to understand what was built, question it, decide and merge. Triggers on /walk-prs, "let's review my PRs", "go through my open PRs one by one", "walk me through what's ready to merge", "help me understand this PR so I can decide", in any language. Not for hunting bugs in a diff (that's /code-review).
---

# Walk PRs

A guided, conversational pass over the user's own open PRs. The user is the decision maker; your job is to make them understand what was built well enough to decide, and to do the waiting for them.

Talk to the user in their language, headings included.

## 1. Build the agenda

```bash
gh pr list --state open --author @me \
  --json number,title,isDraft,baseRefName,reviewDecision,mergeStateStatus,statusCheckRollup
```

Present a numbered list, one short plain-language label per PR, plus any open decisions as the last item. Order: ready to merge first, parents before the PRs stacked on them, drafts and unfinished work last. If PRs are stacked, draw the stack (`main ◀── #12 schema ◀── #14 API`). Mark where you are, and label every later step with progress (`3/9`).

Then start item 1. Small steps; don't dump all PRs at once.

## 2. One PR per step

### Read before you write

- PR body, linked issue, reviews (including nits and change requests), whether a human or a bot reviewed, current checks.
- The diff itself, against the PR's actual base (the parent branch if stacked). The file list and description are not enough to explain what was built.
- The repo's architecture or design doc for the area touched, if there is one.
- The issue the PR closes or is part of (`Closes #N`, `Part of …#N`), its acceptance criteria, its comments, and the parent story or epic above it, with *its* acceptance criteria. If a factory or spec file exists for the job, its assumptions and how it differs from the intake.

If the diff is too large to read in one pass, have subagents read it by area and return components and connections with `file:line`. Say which areas nobody read.

### The brief

In this order:

1. **Header**: progress, PR number, plain-language title. One line of state: size, approvals, CI, behind or conflicting, what it depends on.
2. **My call**: merge, merge and follow up, or fix first, with the reason in one sentence.
3. **Before → after**: one concrete scenario in words someone who hasn't seen the code understands. For a refactor: what behaves the same, and which responsibility moved.
4. **How it's built**: the diagrams the diff calls for (next table), then a table with one row per responsibility, not per file: name, what it owns, new or changed. At most 7 rows.
5. **Decisions baked in**: the 2–4 choices that would be expensive to undo. For each: what was chosen, what it rules out, why.
6. **Risk**: what changes for existing users, data and clients; manual deploy steps; whether it can be rolled back.
7. **Acceptance criteria**: a list, one row per criterion, from the linked issue and then, separately, from its parent story or epic. Each row says met, partly or not met, with the evidence (test name or `file:line`) and which kind of evidence it is (read, CI, ran). Then three short lists: criteria the PR does not touch because they belong to a later slice (name the slice), places where the issue and the parent story disagree, and where the diff or its spec departs from the issue (with the stated reason, or "not stated"). No linked issue: say so in one line.
8. **Proof**: what the tests cover, and the most important thing they don't.
9. **Needs your attention**: only what the user must judge. Include anything they asked earlier to be reminded of, and anything outside the PR's stated scope.
10. **One question** (merge? look closer? change something?), then wait.

### What the diff calls for

| If the diff | Show |
|---|---|
| adds or reroutes an endpoint, job, event or command | **Flow**: from the entry point to the observable result |
| changes the database schema | **Schema**: affected tables and their direct neighbours, then one line on existing rows (backfill, locks, rollback) |
| makes one module depend on another, or adds an external service or package | **Dependencies**: who now depends on whom |
| changes anything a separately deployed client sends or reads | **Contract**: old and new shape, and what a client that hasn't updated will do |

### Scale to the PR

| PR | Brief |
|---|---|
| No row above applies and it's a handful of files | Parts 1, 2, 3, 6, 7 (one line per criterion) and 10, plus 9 if there is something. About ten lines. |
| Fits in one screen or two | All parts. At most two diagrams; offer the rest. |
| Too big for that | All parts, with a map as part 4: 3–6 areas, one line each, where the design lives versus what is mechanical ("the design is in a handful of the files"), one diagram of how the areas connect, and the schema diagram if the schema changed. Every merge blocker appears. Part 10 asks which area to open. |

No file-by-file tour and no pasted diffs unless asked. Offer to open the riskiest file together.

### Drawing

Unicode box drawing inside a fenced code block (Mermaid doesn't render in a terminal). Double lines are new, single lines already exist, `*` marks an existing box this PR changes, and a dashed box with `✕` is removed. Put that legend above the first diagram.

Removed things stay in the drawing: a box turns dashed, a column or field keeps its row with `✕` in front, a dropped connection gets `✕` on its line. Under the diagram, say what still used it and what happens to its data.

```
╔═╗ new    ┌─┐ existing    * changed    ┌╌┐ ✕ removed

              ┌───────────────────┐
              │ NoteController  * │
              └─────────┬─────────┘
            ┌───────────┴╌╌╌╌╌╌╌╌╌╌╌┐
            ▼                       ✕
  ╔═══════════════════╗   ┌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┐
  ║ AddNoteHandler    ║   ╎ ✕ NoteService     ╎
  ╚═══════════════════╝   └╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌┘

 ┌──────────────────────┐
 │ saved_orders       * │
 ├──────────────────────┤
 │ id                PK │
 │ order_id          FK │
 │ ✕ note          text │
 └──────────────────────┘
```

Example, for a PR that lets a user attach a note to an order:

```
╔═╗ new    ┌─┐ existing    * changed

FLOW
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

SCHEMA
 ┌──────────────┐       ╔═════════════════════╗       ┌──────────────┐
 │ orders       │       ║ order_notes         ║       │ users        │
 ├──────────────┤       ╠═════════════════════╣       ├──────────────┤
 │ id        PK ├─1───N─╢ order_id         FK ║       │              │
 │              │       ║ user_id          FK ╟─N───1─┤ id        PK │
 │              │       ║ body           text ║       │              │
 └──────────────┘       ╚═════════════════════╝       └──────────────┘
                          unique (order_id, user_id)
 Existing rows: untouched. Rollback: drop the table, notes are lost.

DEPENDENCIES
              ╔═════════════╗
              ║  OrderNote  ║
              ╚══════╤══════╝
            ┌────────┴────────┐
            ▼                 ▼
      ┌───────────┐     ┌───────────┐
      │   Order   │     │   User    │
      └───────────┘     └───────────┘
```

- At most 80 columns and 6 boxes per diagram. Split rather than shrink.
- Code identifiers inside boxes, explanations outside them. No emoji: they break alignment.
- Draw what the PR touches and one step around it, never the whole system.
- Every box is something you opened; every arrow is a call, import, registration or foreign key you read. Draw a link you couldn't confirm as `┄┄▶` and label it unverified.

### Say only what you can back

- **Why**: attribute it to the PR body, issue, design doc or code comment. With no source, write "not stated; my reading is …".
- **Description vs diff**: when they disagree, say so. A description can claim work that isn't there.
- **Evidence**: "a test covers it", "CI is green" and "I ran it" are three different claims. Say which one you mean.

## 3. When the user pushes back or asks why

This is the valuable part. Expect "why did we build this?", "will this break existing users?", "isn't this over-engineered?", "what if we didn't do this at all?".

- **Check before answering**: read the code, the issue, the design doc, the client repos. Say what you read and what you did not verify ("read the code, didn't run it").
- Answer the question first, then show it with a concrete scenario ("A does X, then B…"). A small diagram often settles it faster than prose.
- Give an honest opinion and a recommendation, including "yes, this part is heavier than it needs to be". Don't defend work just because it's built.
- If an earlier explanation of yours was incomplete or wrong, say so.
- Stay on the topic until the user moves on. Don't re-ask a pending merge question under every reply once they're clearly discussing something else for a while.
- Legal or privacy questions: give a preliminary view, say you're not a lawyer, name what to ask.

## 4. Turn decisions into artifacts

When a discussion ends in a decision, record it where the next person will look:

- Update the affected issues and design docs, including acceptance criteria that no longer hold.
- Follow-up work: open an issue. If the user asks to see names or contents first (columns, fields, titles), show them and wait.
- A concern before merge: fix it first (push it back to whoever or whatever builds the PR), then ask for merge approval again.
- A question for someone else: offer a short, ready-to-paste Slack/PM message in the user's language.

Check whether an issue already exists before creating one. Don't add labels or assignees that weren't asked for.

## 5. Merging

**Every merge needs the user's explicit yes for that PR.** A yes for one PR is not a yes for the next.

After the yes, run the merge in the background and move straight to the next item.

Branch protection that requires an up-to-date branch means each merge leaves the others behind, so merge **one at a time**: queue the next one behind the previous, never in parallel. For each:

1. If the repo requires approval, confirm the PR still has it. If it doesn't require one, the user's yes is enough (GitHub never lets authors approve their own PRs).
2. If behind: `gh pr update-branch <n>`, then wait for the head SHA to change.
3. Wait until the required checks have *appeared* on the new head, then `gh pr checks <n> --watch`.
4. `gh pr merge <n> --squash --match-head-commit <sha>` (use the repo's merge method).
5. If it fails because the base moved or a required check isn't reported yet, retry from 2, a few times at most.

Stop and report on a failed check, a conflict or a lost approval. Never use `--admin` or otherwise bypass protection.

**Stacked PRs:** after the parent is squash-merged, rebase only the child's own commits (`git rebase --onto origin/<base> <old-parent-head> <child-branch>`), confirm the diff stat is unchanged, push with `--force-with-lease`, and make sure the PR targets the base. Tell the user if this dropped approvals.

## 6. Background work

CI waits, merges, fixes and review requests run in the background (background shell tasks or subagents) while the conversation continues. When one finishes, report it in a line or two and return to where you were. Never report a result you haven't seen.

If the repo uses an automated build pipeline for its PRs (for example a `factory` skill), send fixes and feedback through it; otherwise fix them directly or with a subagent. The walkthrough doesn't depend on it.

## Common mistakes

| Mistake | Instead |
|---|---|
| Summarising every PR in one message | One PR, one question |
| A status report that never shows what was built | The diff decides which diagrams are in the brief |
| Opening with class names | Behaviour first, code names in "How it's built" |
| Judging a PR only against its own description | Check it against the linked issue's and the parent story's acceptance criteria, and list where those two disagree |
| Several questions at the end | One, clearly separated |
| Guessing how the system behaves | Read it, or say it's unverified |
| Merging the next PR because the last one was approved | Ask again |
| Blocking the chat on CI | Background it |
| Losing a decision in chat | Write it into the issue or doc |
