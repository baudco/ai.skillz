# Deploying `/open-wkt`

The canonical skill and its root-level `wkts/` runtime layout are
provider-neutral.

## Deployment

```bash
# Ignored local source anchor.
bash /path/to/ai.skillz/scripts/deploy.sh init <repo> --method symlink
# Or portable, version-pinned source anchor.
bash /path/to/ai.skillz/scripts/deploy.sh init <repo> --method submodule

bash /path/to/ai.skillz/scripts/deploy.sh resolve-conflicts <repo> \
  --harness <claude|opencode|agents|codex|all>
bash /path/to/ai.skillz/scripts/deploy.sh git-mgmt <repo> \
  --harness <claude|opencode|agents|codex|all>
bash /path/to/ai.skillz/scripts/deploy.sh open-wkt <repo> \
  --harness <claude|opencode|agents|codex|all>
```

Shared deployment (`agents` or its `codex` alias) creates a whole
directory link at `.agents/skills/open-wkt`. Use the same selector
for its companions. Legacy selectors use `.claude/skills/open-wkt`
and/or `.opencode/skills/open-wkt`; `all` retains its Claude plus
OpenCode meaning. `--provider` remains an alias for `--harness`.
Local mode uses ignored absolute links;
submodule mode uses trackable relative links through `.ai/ai.skillz`.

Track provider links, `.gitmodules`, and the anchor gitlink only in submodule
mode. Local provider links remain ignored. The script stages only when
`--stage` is explicitly supplied. Quit and
restart OpenCode after deployment or update; no `opencode.json` or
`opencode.jsonc` mutation is required or performed.

### What gets gitignored

- `/wkts/`

## Post-deploy setup

### Ensure .gitignore entries

Add to the target repo's `.gitignore`:

```
/wkts/
```

## What stays local (per-repo)

- `wkts/` — linked worktree checkouts
- each linked worktree's private Git directory — lifecycle metadata
- `refs/ai-skillz/wkt-guards/` — short-lived guard refs

## Upgrading from directory guards

Earlier versions kept each guard as a directory under
`<common-git-dir>/ai-skillz-wkt-locks/`. This version keeps it as a
Git ref and never deletes such a directory.

- Finish or close every session which loaded the earlier skill text
  before using this version in the same repository. A session on the
  earlier version does not see guard refs.
- This version stops on a leftover `<name>.guard` directory. After
  inspecting its record and the state of the worktree, remove it by
  hand; no skill removes it.
- An empty `ai-skillz-wkt-locks/` directory is inert and may stay.

## What gets symlinked (from ai.skillz)

- `SKILL.md` — the generic workflow definition

Source deployment and migration preserve `wkts/` and never place the
worktree root beneath a harness-specific directory.

## Maintenance

```bash
bash /path/to/ai.skillz/scripts/deploy.sh status <repo> --provider all
bash /path/to/ai.skillz/scripts/deploy.sh migrate <repo> --dry-run
bash /path/to/ai.skillz/scripts/deploy.sh migrate <repo>
bash /path/to/ai.skillz/scripts/deploy.sh update <repo> [--ref <ref>]
bash /path/to/ai.skillz/scripts/validate-deployment.sh <repo>
```

Preview migration before applying it. `update` advances a submodule;
local anchors follow updates to their source checkout.

## Prerequisites

- `git` CLI
- Deployed `/git-mgmt` skill for local existing-work discovery
- Optional: `uv` (for `--fixturize` venv creation)

## Companion skill

Deploy `/close-wkt` alongside this skill — they form
a lifecycle pair.
