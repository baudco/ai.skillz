---
name: commit-msg
description: >
  Generate git commit messages and local-merge plans following project style.
  Use when the user wants to create a commit, asks for a commit message, or
  says "merge plan". Delegate multi-commit planning to `commit-plan`.
compatibility: >
  Requires git CLI. Publishing approved review-comment edits uses gish.
metadata:
  author: goodboy
  version: "0.7"
argument-hint: "[merge plan|optional-scope-or-description]"
allowed-tools:
  - Bash(git *)
  - Bash(date *)
  - Bash(cp *)
  - Bash(mkdir *)
  - Bash(sha256sum *)
  - Read
  - Grep
  - Glob
  - Write
---

## Repository configuration and runtime paths

Before accessing project guidance or workflow state, read and apply
[the shared runtime contract](../../docs/runtime-state.md#workflow-integration).
Resolve this link from the canonical `SKILL.md` location after
following its symlink. Reuse the resolved paths across composed skills.

## XXX NEVER auto-commit!

This skill (and agents working in any repo deploying
it) must NOT run `git commit` (nor amend/rebase) by
default: ONLY generate + write the msg file(s) per the
process below and leave staging/committing to the
human, who normally reviews and/or live-tests changes
before blessing them. Run `git commit` ONLY when the
human explicitly requests it (eg. "commit this", an
approved commit-plan execution).

## ALWAYS render commit cmds with `--edit`

Any `git commit` command you render for the human to run
— in a chat reply, plan, or handoff; single commit or a
multi-commit sequence — MUST include `--edit` so the message
opens in their editor for review/tweak BEFORE the commit
submits. NEVER emit a bare `git commit -F <file>` /
`--file <file>` (those commit immediately, unreviewed).
Always use:

    git commit --edit -F <commit_messages>/<generated-file>

(equivalently `--edit --file <file>`). Non-negotiable: the
human reviews every message at the editor step.

## Repository credit-footer preference

Before writing any commit message, including through `/commit-plan`,
read the preference from the target worktree's shared local Git config:

```sh
git -C <repo-root> config --local --type=bool --get aiskillz.commitCreditFooter
```

`true` enables the harness/model footer in step 5. If the key is
unset (exit status 1), keep the default of including the footer.
`false` omits both the patch and the commit-message credit variants.
For a config read error or invalid boolean, stop and report the
problem rather than assuming a value. Do not infer the preference
from recent commit messages or a style guide.

To opt out in a repository and all its linked worktrees:

```sh
git config --local aiskillz.commitCreditFooter false
```

This controls only the generated credit footer. Keep `Review:` and
`Prompt-IO:` trailers and independent provenance requirements. Do not
alter existing commits or archived messages.

## "MERGE PLAN": make a local non-FF merge

The literal phrase **"merge plan"** (case-insensitive) is a mandatory
trigger for this section. Use it to prepare a real merge commit locally,
without relying on a git service PR/MR merge button. This section takes
precedence over the ordinary staged-change workflow below: a merge plan
normally starts with an empty index.

Before returning a merge plan:

1. Confirm the currently checked-out branch is the intended destination
   branch and identify the local source branch or commit to merge. Ask if
   either side is ambiguous.
2. Record the destination and source commit IDs, then inspect their log,
   diff, and merge base.
3. Require a clean tracked worktree and index. Untracked files may remain,
   but warn if the source tree would overwrite any of them. NEVER add
   `reset --hard`, `clean`, or an automatic stash to a merge plan unless
   the human explicitly requests that destructive/stateful step.
4. Generate and archive a merge message using the normal message-file
   locations in step 4. Prefer the service-independent subject:

       Merge branch '<source>' into <destination>

   Include a review URL or PR/MR number only when the human supplies one
   or asks to preserve that provenance.
5. Return this command sequence, with the concrete branch names, message
   path, and required checks/tests filled in:

       git merge --no-ff --no-commit <source>
       git diff --cached --check
       git diff --cached --stat
       <required lint/test commands>
       git commit --edit --file <generated-message-file>

The `--no-commit` pause is mandatory: it lets the human inspect and test
the exact merge result. The final `--edit` is also mandatory so the merge
message is reviewed before submission. If the merge reports conflicts,
stop before the checks/commit, resolve and stage every conflict, then
resume the sequence. Do not include a push unless the human requests it.

A request for a "merge plan" asks for the ready-to-run plan and message,
not execution. Run the merge or commit only when the human explicitly
asks to execute it.

## "COMMIT PLAN" compatibility redirect

The literal phrase **"commit plan"** (case-insensitive) belongs to the
provider-neutral `/commit-plan` skill. The same redirect applies when a direct
`/commit-msg` request asks to split changes into multiple commits or when the
agent proposes a logical multi-commit plan. Load `/commit-plan` and transfer
the request once. Do not continue the single-message workflow and do not
re-enter this redirect after `/commit-plan` loads this file as its dependency.

If `/commit-plan` is unavailable, stop and report the missing deployment. Do
not reproduce a partial multi-commit workflow from memory.

## Scope: commit messages only

The formatting rules in this skill apply ONLY to commit
message content generated by `/commit-msg` and written to
the files in step 4. Do NOT apply this skill's subject/body
format, commit-style summary format, or credit footer to:

- ordinary chat replies
- completed-work summaries
- task handoffs
- plans or plan summaries
- PR/MR descriptions (`/pr-msg` owns those)
- review replies or issue comments

When finishing a `/commit-msg` run, the chat response should
briefly report the written file paths and show the exact
`git commit --edit --file ...` command. It should NOT append
or repeat the credit footer unless the user explicitly asks
to see the full commit message body inline.

When generating commit messages, always follow this process:

0. **Detect working context**: run
   `git rev-parse --show-toplevel` to find the repo
   root, then run both `git rev-parse --git-common-dir`
   and `git rev-parse --git-dir` to check if the cwd
   is inside a worktree. If the common-dir differs
   from the git-dir, you are in a worktree.
   Tell the user which tree you're operating on
   (e.g. "generating commit msg for worktree
   `remote-exc-registry-tests`").

   Then check for staged changes: if
   `git diff --staged` is empty, STOP and tell the
   user "nothing is staged!" with a reminder to
   `git add` before invoking this skill.

1. **Gather context** from the staged diff and recent
   history:

   - Staged changes: !`git diff --staged --stat`
   - Recent commits: !`git log --oneline -5`

2. **Analyze the diff**: understand what files changed and
   the nature of the changes (new feature, bug fix, refactor,
   etc.)

   **Check for regression context**: look for
   `<review_regression>` (written by the
   `/code-review-changes` skill when a self-caused
   regression was found and fixed). If present, read
   it and incorporate its fields into the commit
   message body (see step 3). Delete the file after
   the message is written — it's single-use context.

   **Check for review context**: look for
   `<review_context>` (written by the
   `/code-review-changes` skill after applying
   review fixes). If present, read it and extract
   `pr`, `reviewer`, `review_url`, optionally
   `commit_repo`, and optionally `reply_ids` and `reply_files`. These
   are used in step 3 to add a `Review:` trailer and
   in step 6 to construct commit links. Delete the file after the
   message is written unless reply candidates still need the real commit hash.
   If the file is absent, this is not a
   review-motivated commit; skip the trailer.

   **Check for prompt-io provenance** (chained from
   the `/prompt-io` skill):

   Inspect `git diff --cached --name-only -z` paths under
   `ai/prompt-io/`, including
   direct new records and historical service subdirectories.
   If any structured logs are found:

   a) Collect staged `.md` structured log paths. Exclude
      `.raw.md` partners and README files; neither is a
      provenance log. Use each exact repository-relative path;
      do not synthesize a directory from metadata.
   b) In step 3, emit a `Prompt-IO:` trailer for
      each log entry at the end of the body (before
      the credit footer, if enabled):

      ```
      Prompt-IO: ai/prompt-io/<file>.md
      Prompt-IO: ai/prompt-io/<historical-service>/<file>.md
      ```

   If **no** structured `ai/prompt-io/` logs are staged but
   the patch contains a substantive AI contribution, remind
   the user that `/prompt-io` logging may be needed per NLNet
   policy, regardless of the footer setting. Do not block the commit.

3. **Write the commit message** following these rules:

**Repo-specific style guide**: look for the
`commit_style` path returned by the runtime resolver. If present,
use it as the primary style reference for that
repo's conventions (subject patterns, abbreviations,
domain terms). If absent, fall back to the defaults
below and the global `py-codestyle` conventions.

**Subject Line Format:**
- Present tense verbs: Add, Drop, Fix, Use, Move,
  Adjust, etc.
- Target 50 chars (hard max: 67)
- Backticks around ALL code elements (classes,
  functions, modules, vars)
- Specific about what changed

**Body line length: 67 display-columns max** — this
is a **fill width**: pack each line as close to 67
columns as possible without exceeding it (like `gq`
in vim). The column count includes any leading
indentation (2-space bullet continuation, 4-space
sub-bullet continuation, etc.). Only raw URLs (e.g.
review links) may exceed this.

**Body Format (optional - keep simple if warranted):**
- Use `-` bullets for lists
- Section markers: `Also,` `Deats,` `Other,`
  `Further,`
- Abbreviations: msg, bg, ctx, impl, mod, obvi, tn,
  fn, bc, var, prolly
- Casual yet technically precise tone
- Never write lines with only whitespace

**Common Opening Patterns:**
- New features: "Add `feature` to `module`"
- Removals: "Drop `attr` from `class`"
- Bug fixes: "Fix `issue` in `function`"
- Code moves: "Move `thing` to `new_location`"
- Adoption: "Use `new_tool` for `task`"
- Minor tweaks: "Adjust `behavior` in `component`"

**Regression fix messages** (when
`<review_regression>` exists):

The subject line should describe the actual fix,
not the regression itself. In the body, add a
terse `Regressed-by:` + `Found-via:` block, e.g.:

```
Coerce `addr` to `tuple` in `delete_addr()`

Msgpack deserializes tuples as lists; the
`bidict.inverse.pop()` lookup needs a hashable
key.

Regressed-by: 85457cb (`registry_addrs` change)
Found-via: `/run-tests` test_stale_entry_is_deleted
```

Keep it minimal - one line each for
`Regressed-by` and `Found-via`. The commit hash
and test name(s) are the essential signal.

When `guilty: pending` records a regression caught
before the review fix was committed, do not invent a
hash. Replace `Regressed-by:` with:

```
Caught-during: review remediation
Found-via: `/run-tests` <test-name>
```

**Review trailer** (when
`<review_context>` exists):

Add a `Review:` block at the end of the body,
before the credit footer if enabled. Format:

```
Review: PR #<N> (<reviewer>)
<review_url>
```

Example:

```
Tighten `uid` and `addr` type annotations

Broaden `addr` param to accept `list` from IPC;
narrow `uid` from bare `tuple` to
`tuple[str, str]`.

Review: PR #366 (copilot-pull-request-reviewer)
https://github.com/goodboy/tractor/pull/366#pullrequestreview-4004156812

(this patch was generated in some part by ...)
```

The `Review:` line is terse — PR number +
reviewer login. The URL goes on the next line
for click-through. Keeps the 67-col line limit.

If the context file contains `reply_ids`, hold off on deleting it; step 6 will
prepare exact local comment-edit candidates after the user commits. If no
`reply_ids` are present, delete
`<review_context>` right after the
message is written (single-use, same lifecycle
as `review_regression.md`).

4. **Write to TWO files** relative to the repo root
   detected in step 0 (i.e. `git rev-parse
   --show-toplevel`; in a worktree this is the
   *worktree* root, NOT the main repo):

   > **Worktrees:** ALWAYS write both files under the
   > *active worktree's* own selected runtime directory — the
   > `git rev-parse --show-toplevel` path from step 0,
   > which for a worktree is the worktree root. Do NOT
   > redirect them to the main checkout's runtime directory.
   > Each worktree keeps its own commit-msg state so
   > `git commit --edit --file <commit_latest>`
   > resolves locally without any cross-tree copying.

   - `<commit_messages>/<timestamp>_<hash>_commit_msg.md`
     * with `<timestamp>` from `date -u +%Y%m%dT%H%M%SZ`
       or similar filesystem-safe format.
     * and `<hash>` from `git log -1 --format=%h`
       first 7 chars.
     * `/commit-plan` appends a zero-padded boundary ordinal before
       `_commit_msg.md` when one timestamp/hash pair would otherwise collide.
     * `mkdir -p` the `msgs/` dir if it doesn't exist.
   - `<commit_latest>` (overwrite)

   This ensures
   `git commit --edit --file <commit_latest>`
   always works regardless of whether we're in the
   main checkout or a worktree. The `msgs/` backups
   are nice-to-have; if a worktree gets cleaned up
   they're not critical.

5. **Append the harness/model footer when enabled**:

If `aiskillz.commitCreditFooter` is false, skip this step. Do not
substitute another AI credit line, even if the style guide shows one.
Otherwise the footer belongs inside the generated commit message body
written in step 4. It is NOT a general-purpose assistant
response footer and MUST NOT be appended to normal chat
responses, task summaries, or handoffs.

Populate `<harness>` from the active coding harness/tool
reported in system context (`opencode`, `claude-code`, etc.).
Populate `<model>` and `<provider>` from the exact model ID
when available. For example, `openai/gpt-5.5` renders as
`gpt-5.5` (`openai`). Do NOT use stale hardcoded
`claude-code` link-reference footers.

Example for an OpenCode run using `openai/gpt-5.5`:

```
(this patch was generated in some part by `opencode` using `gpt-5.5` (`openai`))
```

When no part of the patch was written by the AI coding harness,
```
(this commit msg was generated in some part by `<harness>` using `<model>` (`<provider>`))
```

when some or all of the patch was written by the AI coding harness
instead use,

```
(this patch was generated in some part by `<harness>` using `<model>` (`<provider>`))
```

Keep it concise. Match the tone of recent commits. For simple
changes, use subject line only.

6. **Prepare review-reply edits locally** (only when `reply_ids` was present
   in `review_context.md`):

   After writing the commit message files, tell the
   user to commit:
   ```
   git commit --edit --file \
     <commit_latest>
   ```

   Once the user confirms the commit (or a new HEAD is detected), the real
   commit hash is known. For each reply ID, read its exact local source body
   from the corresponding `reply_files` entry written by
   `/code-review-changes`. If an entry is missing, stop for that reply; do not
   fetch remote content or reconstruct it from memory.

   - Replace `> 📎 commit pending` in the local body with:
     ```
     > 📎 fixed in [`<hash>`](<commit-url>)
     ```
     where `<commit-url>` =
     `https://github.com/<repo>/commit/<hash>`
      (derive `<repo>` from `commit_repo` in
      `review_context.md`, falling back to `repo` for
      same-repository fixes).
   - Write a separate candidate file under
     `<review_replies>/<id>_commit_edit.md`.
   - Show the complete rendered candidate, comment ID, backend, repository,
     and SHA-256 digest. Commit authorization and detection of a new HEAD do
     not authorize publication.

   Publish only after a separate current human message approves that exact
   candidate body, digest, backend, repository, comment ID, and edit action.
   Delegate the write to `/gish comment-edit`; never call a provider CLI
   directly. Delete `<review_context>` and the candidate/source reply
   files only after every separately approved edit succeeds. If approval is
   absent or publication fails, preserve them for a follow-up session.

   If the user declines to commit now (e.g. wants
   to review further), remind them that the
   `reply_ids` are saved in `<review_context>`
   and can be prepared and published in a follow-up session.

7. **Propose tracking issue updates** (when the commit
   addresses a task bullet from a tracking issue):

   If the current work was motivated by a task item
   in a tracking issue, show the exact proposed issue
   patch after the user commits. Never change a
   checkbox or task state without the user's explicit
   authorization for that exact transition.

   Only after that authorization:

   - **Check off** the bullet: `- [ ]` → `- [x]`
   - **Prefix** with a commit-hash ref-link:
     `([<hash>][<hash>])` — same style as
     `/pr-msg` "Summary of changes" bullets
   - **Add the ref-link def** at the bottom of
     the issue body
   - **Sync** the exact approved issue body via `/gish sync <backend> issue
     <num> --repo <owner/name> --body-file <path> --sha256 <digest>`

   If authorization is not given, leave the issue
   untouched and report the proposed update.
