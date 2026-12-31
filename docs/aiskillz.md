# aiskillz: preliminary harness utilities

`aiskillz` provides offline discovery of saved Codex, OpenCode, and
Claude Code dialogs. `ai.resume` launches the selected harness with
a saved dialog; listing and indexing do not modify harness logs.
The Python API needs only the standard library; the Xontrib requires
Xonsh in the environment loading it.

## Shell support

Shell integration targets Xonsh first. The installed CLI also
supports Bash and other POSIX shells. `ai.dlogs`, `ai.dlogs index`,
and `ai.resume` share the same arguments across shells.

## Install and load

The package requires **Python 3.13 or newer**. Keep the minimum
compatible with supported consuming projects rather than advancing
it automatically with each Python release. CI covers every stable
minor release from that minimum through the latest, currently 3.15.
Review consumer requirements before raising the minimum, and update
the package requirement and CI matrix together.

### Xonsh

Install into the Python environment running Xonsh. Use a permanent
source checkout for the editable installation:

```xsh
import sys
uv pip install --python @(sys.executable) -e /path/to/ai.skillz
```

Start a fresh Xonsh after installing, then load the extension:

```xsh
xontrib load aiskillz
ai.dlogs
ai.dlogs --did
ai.dlogs --harness codex
ai.dlogs --harness oc
ai.dlogs --harness claude
ai.dlogs --harness all /path/to/repo
ai.dlogs --all
ai.resume 'dialog name' --dry-run
```

### Bash

Activate an existing Python environment and install the commands:

```bash
source /path/to/venv/bin/activate
uv pip install --python "$VIRTUAL_ENV/bin/python" -e /path/to/ai.skillz
ai.dlogs
ai.dlogs --did
ai.dlogs --harness oc
ai.dlogs --all
ai.dlogs index
ai.resume 'dialog name' --dry-run
```

Xonsh is not required for these installed commands. Bash completion
is not currently provided. Printed resume/apply commands include
POSIX-compatible quoting, with separate shell forms where needed.

### Xonsh completion

`ai.resume` offers saved dialog names when you press Tab at its
first argument. Completion uses the current directory by default;
put `-a`, `-b cx` (backend), or `--repo PATH` before the name to
change the search. Full names are inserted with shell-safe quoting,
and the completion menu describes their harness, ID and saved cwd.
Duplicate names still require a backend or ID to resume uniquely.
Completion reads local metadata afresh without launching a harness.
Both `xontrib load aiskillz` and sourcing `aliases.xsh` enable it.

Names default to newest first using the harness's saved last-update
time, the same recency metric as `ai.dlogs`. Set the completion order
in your Xonsh setup or running shell:

```xsh
$AI_RESUME_COMPLETION_SORT = 'last-update-time'  # default
$AI_RESUME_COMPLETION_SORT = 'name'  # alphabetical
```

Ties use alphabetical order. Duplicate names use their newest
matching dialog's timestamp. Other commands keep Xonsh's normal
completion ordering; unloading the Xontrib restores its prior sorter.

Editable installs register import hooks at Python startup. A shell
already running during installation may report the Xontrib missing.
Activating a virtualenv can also change subprocess lookup without
changing the Python interpreter hosting Xonsh. Check `sys.executable`
and `importlib.util.find_spec('aiskillz')` inside the failing shell
before attributing a load failure to either cause.
For immediate use in that shell, run
`source /path/to/ai.skillz/aliases.xsh`; this registers the alias
without requiring the installed package to be discoverable.

Install into the interpreter running your application as well. If
that is the same virtualenv as Xonsh, one install covers both. Import
the installed package normally.
Use a permanent checkout for editable installs.

Add `xontrib load aiskillz` to your Xonsh setup. Installation in one
virtualenv does not install the package in other Xonsh interpreters.
Repeated loads preserve the prior `ai.dlogs` and `ai.resume` aliases.
`xontrib unload aiskillz` restores those bindings, or removes the
aliases if they had no prior bindings. An alias you replace while
the extension is loaded survives unload; if you load again after
replacing it, that replacement becomes the binding restored later.
The package also exports the `ai.dlogs` executable and
`python -m aiskillz`. Without installation, the original
`source /path/to/ai.skillz/aliases.xsh` entrypoint remains available.

If a development-shell hook runs `uv sync`, it can remove manually
installed packages absent from the project's dependencies. Include
this checkout explicitly when launching:

```xsh
nix develop -c uv run --with-editable /path/to/ai.skillz xonsh
```

For persistent application imports, declare `aiskillz` as an editable
local dependency in that application's project. Installing it with
`uv pip install` alone does not update the project's dependency list.

If this environment previously installed the `pyskillz` distribution,
remove that old installation and install this checkout under its new
name in the same interpreter:

```xsh
import sys
uv pip uninstall --python @(sys.executable) pyskillz
uv pip install --python @(sys.executable) -e /path/to/ai.skillz
```

Change imports to `from aiskillz import ...`, change Xonsh setup to
`xontrib load aiskillz`, and restart Xonsh. A `uv sync`-managed app
must also replace its dependency declaration. The `ai.dlogs` and
`ai.resume` command names stay the same.

## Terminology

- **Dialog:** a persisted AI conversation with an ID. It includes
  prompts, replies, tool calls, and any stored branches, beyond the
  visible transcript alone.
- **Harness instance:** a running process interacting with a dialog.
  Resuming a dialog in a new instance does not create a new identity.
- **Session:** the upstream harness's term, used when discussing its
  storage formats or APIs. It is not our public API's umbrella term
  for both dialogs and running processes.

## Python API

### List dialogs

Read saved dialog metadata for a directory:

```python
from pprint import pprint

from aiskillz import list_dialogs

records: list[dict] = list_dialogs(
    path='/repos/demo',
    harness='codex',
)
row: dict
for row in records:
    pprint(row, sort_dicts=False)
```

Illustrative output for one saved dialog:

```text
{
    'harness': 'codex',
    'id': 'opaque-id',
    'name': 'Original saved title',
    'cwd': '/repos/demo',
    'source': 'cli',
    'updated_at': 1234567890,
    'provider': None,
    'model': None,
    'archived': False,
}
```

- `harness`: canonical harness name; paired with `id` for identity.
- `id`: opaque, harness-owned dialog ID.
- `name`: exact saved name or untitled fallback; tables may truncate.
- `cwd`: saved directory; may differ from the dialog's recorded WKT.
- `source`: the harness reader's source label.
- `updated_at`: Unix timestamp in seconds.
- `provider`: unknown (`None`); not inferred from the harness.
- `model`: unknown (`None`); not inferred from the harness.
- `archived`: boolean for Codex/OpenCode; `None` for Claude.

### Find a dialog by ID

Use the pair `(harness, id)` to identify a dialog:

```python
from aiskillz import get_dialog

dialog_id: str = 'opaque-id'
dialog: dict|None = get_dialog(dialog_id, harness='cx')
```

The result is the record shown above, or `None` if no eligible dialog
matches. IDs are opaque strings; OpenCode IDs need not be UUIDs.

### Map names to IDs

For a simple name-to-ID mapping:

```python
from aiskillz import name2id

names: dict[str, str] = name2id(
    path='/repos/demo',
    harness='codex',
)
print(names)
```

Illustrative output:

```text
{'Original saved title': 'opaque-id'}
```

Duplicate names gain a `[harness:id]` suffix rather than overwriting
one another. Use `list_dialogs()` records when you also need the
harness; do not parse these display labels for identity.

### Filter options

- `path`: exact saved cwd; defaults to the current directory.
  `None` searches all directories. Relative paths and `~` expand.
- `harness`: one harness or a list; `None` selects every harness.
  Aliases: `cx` → Codex, `oc` → OpenCode, `cld` → Claude.
- `all=True`: overrides directory/harness filters and includes
  secondary source kinds.
- `include_archived=True`: includes archived records where supported.
- `all_sources=True`: includes secondary source kinds.
- `environ`: caller-provided store-location settings; otherwise use
  process settings. Xonsh completion supplies its shell environment.

`get_dialog()` also accepts `include_archived`, `all_sources` and
`environ`. See [harness notes](#harness-notes) for archive/source
limitations and missing-store behavior.

## Table output

The CLI orders columns as harness, name, WKT, then CWD. Pass
`--did` to add the full dialog ID after WKT when copying an ID
or resolving duplicate names. `ai.resume NAME` can use the name
directly; JSON and Python records always include the ID.
It shows `sort-by: "last-update-time" (newest first)` above the
table. Pass `-t` / `--timestamps` to add an `UPDATED (UTC)` column
after WKT, showing harness metadata update time to the minute.
The flag changes only display: results always sort newest first
using the full `updated_at` value. When every displayed dialog has
the same CWD or harness, it shows that value once above the table
and drops the repeated column. `CWD` uses `~` for your home
directory; `HARNESS` uses the canonical name even when filtered
with `cx`, `oc`, or `cld`. JSON and Python records keep all fields.
Codex/OpenCode timestamps come from their stores; Claude uses log
modification time, which is a proxy for activity.
`WKT` shows a linked worktree used by the dialog. For example,
a harness may remember that a dialog started in `/repos/demo`, while
the agent later used `/open-wkt feature` to work in
`/repos/demo/wkts/feature`. The table can show `feature` even though
the harness's saved `cwd` still says `/repos/demo`.

The column checks these sources in order:

1. A relation written to `relations.json` by `/open-wkt`,
   `ai.dlogs index --record`, or a user-reviewed `index --apply`.
2. A dialog ID recorded in an older worktree `owner.json`, when that
   dialog has no relation in `relations.json`. Several matching old
   owner files produce `(multiple)`.
3. The linked Git worktree containing the dialog's saved `cwd`.

These are records of worktree use (for example, from a prior
`/open-wkt` invocation by the agent). Only worktrees that still exist
and remain registered with Git appear as active WKTs. Recorded paths
that no longer pass those checks show `NAME (unavailable)` instead.
A removed/deleted
saved `cwd` can prevent finding the repository at all; that row's
worktree column stays blank. The main checkout also has a blank WKT
column when no linked WKT relation is known.

During one `ai.dlogs` invocation, Git discovery and relation-file
reads are reused across rows in the same repository. The next
invocation reads them again. This is what the code's lookup cache
means; it is an in-memory dictionary lasting for one listing.

## Read WKT relations from Python

`list_wkt_relations()` reads the dialog-to-WKT relations saved in
`relations.json`. You can call it from any checkout of the repo:

```python
from aiskillz import list_dialogs, list_wkt_relations

relations: list[dict] = list_wkt_relations(
    path='~/repos/demo',
    harness='oc',  # omit to include every harness
    dialog_id='ses_example',  # omit to include every dialog
)
```

An example returned record is:

```python
relation: dict = {
    'harness': 'opencode',
    'id': 'ses_example',
    'worktree': '/repos/demo/wkts/feature',
    'git_dir': '/repos/demo/.git/worktrees/feature',
    'source': 'explicit-record',
    'git_active': True,
}
```

`git_active=True` means Git still registers this worktree and its
directory exists. It says nothing about whether an agent is running.
Removed worktrees remain in the result with `git_active=False`.
Missing `relations.json` returns `[]`; invalid JSON or an invalid
repository raises an error.
Attach each dialog's recorded WKT using `(harness, id)`:

```python
from pprint import pprint

from aiskillz import (
    list_dialogs,
    list_wkt_relations,
)

repo: str = '/repos/demo'
relations: list[dict] = list_wkt_relations(repo)
relation: dict
by_dialog: dict[tuple[str, str], dict] = {
    (relation['harness'], relation['id']): relation
    for relation in relations
}

dialog: dict
joined: list[dict] = [
    {
        **dialog,  # retain the original metadata fields
        'wkt_relation': by_dialog.get(
            (dialog['harness'], dialog['id']),
        ),
    }
    for dialog in list_dialogs(repo)
]
pprint(joined, sort_dicts=False)
```

Illustrative output, with other metadata fields omitted:

```text
[
    {
        'harness': 'opencode',
        'id': 'ses_feature',
        'name': 'Feature work',
        'wkt_relation': {
            'worktree': '/repos/demo/wkts/feature',
            'git_active': True,
        },
    },
    {
        'harness': 'codex',
        'id': 'older-dialog',
        'name': 'Earlier work',
        'wkt_relation': {
            'worktree': '/repos/demo/wkts/removed',
            'git_active': False,
        },
    },
    {
        'harness': 'claude',
        'id': 'unlinked-dialog',
        'name': 'Planning',
        'wkt_relation': None,
    },
]
```

- `wkt_relation`: the saved relation, or `None` if none is recorded.
- `git_active=True`: Git registers the WKT and its directory exists.
- `git_active=False`: unavailable WKT; its recorded path stays.
- `**dialog`: dictionary unpacking preserves the dialog fields.

Only `list_wkt_relations()` reads the relation file and checks Git;
`list_dialogs()` reads harness metadata.

Displayed names are capped at 36 characters, with an ellipsis for
truncation. Python and JSON retain full names.
The table abbreviates the current user's home directory as `~`;
Python and JSON retain full directory paths.
Terminal output uses grey column headers and context keys; values
keep the terminal's normal color. Pipes, JSON, `TERM=dumb`, and
a nonempty `NO_COLOR` environment variable disable coloring.
`--json` emits these records;
`-b` (backend) selects `--harness`; `-h` and `--help` show help.
`-a` / `--all-repos` disables cwd filtering for the selected harness,
while `--all` corresponds to Python's `all=True`. Tables neutralize
terminal control characters; JSON/Python keep the original names.

## Resume a dialog by name or ID

`ai.resume NAME_OR_ID` accepts either a dialog name or its exact ID
and launches the matching harness. Exact IDs take precedence over
names when both match. Otherwise the selector matches full names and
copied NAME cells from `ai.dlogs`. The table replaces controls and
collapses whitespace before shortening long names to 36 characters.
A literal name can look identical to another row's shortened label,
including its final `…`. In that case, narrow the search or use the
exact ID; resume never chooses between matching names by recency.
Inspect the choice first:

```xsh
ai.resume 'xharness_w_codex' --dry-run
ai.resume 'xharness_w_codex'
ai.resume 01a06e03-e304-7052-876c-ee4556c68174 --dry-run
```

`--dry-run` prints JSON with the selected harness, ID, launch cwd,
and exact argv without starting an instance. The installed package
provides an `ai.resume` executable and Xontrib alias; sourcing
`aliases.xsh` provides a no-install Xonsh alias too.

The default search uses the current directory, just like `ai.dlogs`.
Use `--repo PATH` for another saved cwd or `-a` / `--all-repos` to
search all saved directories for either names or IDs. Duplicates
report matching harnesses, IDs and saved directories; narrow with
`-b` / `--harness`, `--repo`, or `--id`:

```xsh
ai.resume 'Quick availability check' -b oc
ai.resume 'shared name' -a --id ses_example
```

**The harness starts in the dialog's saved cwd unless you supply
`--cwd PATH`.** This is the directory reported by the harness, not
necessarily the last directory an agent used. `--repo` and `-a`
only change which dialogs are searched. Your shell stays put.

For example, from another checkout, compare the saved directory
with an explicit request to resume here:

```xsh
ai.resume ses_example -a --dry-run
ai.resume ses_example -a --cwd . --dry-run
```

Compare `saved_cwd` and `cwd` in the JSON. Remove `--dry-run` to
launch. If the saved cwd is missing or unusable, resume stops and
asks for `--cwd` rather than guessing another directory. A relative
override starts from the directory where you invoked `ai.resume`.
It changes only the launch, not the saved WKT relation.

**WKT associations are advisory.** A recorded worktree describes
where a dialog has worked, not where it must resume. Without an
override, `ai.resume` warns if a recorded WKT differs from the
saved cwd, several WKTs match, or metadata is unreadable. A removed
WKT remains in `relations.json`: the WKT column shows
`NAME (unavailable)` and the warning names the recorded path.
An enclosing checkout inferred for display does not cause a
warning or move the child out of its saved subdirectory.

The wrapper passes an argv list directly to `codex resume ID`,
`opencode --session ID`, or `claude --resume ID`; it does not
interpret the dialog name as a shell command.

### Construct a resume command from Python

`resume_target()` constructs argv without probing or starting a
harness. Calling applications execute it separately; they choose
the intended directory and manage process lifecycle.

```python
from pprint import pprint

from aiskillz import (
    ResumeTarget,
    resume_target,
)

launch: ResumeTarget = resume_target(
    name='opaque-id',
    harness='codex',
    all_repos=True,
    cwd='/repos/demo/wkts/feature',
)
pprint(launch, sort_dicts=False)
```

Illustrative output, with an existing explicit launch directory:

```text
{
    'name': 'Original saved title',
    'id': 'opaque-id',
    'harness': 'codex',
    'cwd': '/repos/demo/wkts/feature',
    'saved_cwd': '/repos/demo',
    'argv': ['codex', 'resume', 'opaque-id'],
}
```

- `saved_cwd`: directory stored by the harness for this dialog.
- `cwd`: resolved launch directory.
- `argv`: argument list to execute directly, not shell source text.
- `warnings`: optional diagnostics about recorded WKTs and lookup
  failures. An explicit `cwd` bypasses WKT lookup.

`resume_target()` resolves the saved directory unless you pass
`cwd`. Calling applications that require a particular repo must
validate and pass an explicit directory; a matching dialog does not
authorize work elsewhere. `environ` selects the same harness stores
as the discovery APIs.

## Harness notes

### Codex

- Storage: read-only `CODEX_HOME/state_5.sqlite`; default `~/.codex`.
- Missing index: skipped during all-harness discovery. Selecting
  Codex explicitly, alone or in a harness list, reports an error.
- Default scope: CLI/editor dialogs; non-interactive sources require
  `all_sources=True`. Archived rows require `include_archived=True`.
- Schema: required columns are checked; title-only indexes work.

<details>
<summary>Implementation detail: Codex resume compatibility</summary>

- `ai.resume` resolves the dialog to its exact ID and launches
  `codex resume ID`, leaving server selection to Codex. It does not
  force standalone mode or probe Codex help, even for `--dry-run`.
- Library callers that explicitly need standalone mode can check
  `codex_supports_no_daemon()` before choosing
  `resume_target(codex_no_daemon=True)`. The resolver never probes.

</details>

### OpenCode

- Storage: read-only `opencode.db` or `opencode-stable.db` under
  `$XDG_DATA_HOME/opencode`; default `~/.local/share/opencode`.
  `OPENCODE_DATA_DIR` overrides this location.
- When both databases contain the same ID, the newest `time_updated`
  wins before cwd, child and archive filters. On a tie, prefer
  `opencode-stable.db`. Filtering never revives an older copy.
- Without a DB: read legacy `storage/session/*/*.json` files.
  When SQLite exists, do not merge old JSON copies into it.
- Legacy JSON scalars and arrays: skip these non-record values.
- Truncated or invalid legacy JSON: skip the file and continue.
- Missing, empty or non-string titles: use `(untitled)` in both
  SQLite and legacy JSON records.
- Legacy records with missing/non-string/empty IDs or directories,
  non-object `time`, or non-numeric `time.updated`: skip the
  malformed record.
- Missing or empty storage: no records returned.
- Default scope: parent dialogs; child sessions require
  `all_sources=True`. Archived rows require `include_archived=True`.
- IDs: opaque strings, commonly `ses_...`; not necessarily UUIDs.

### Claude

- Storage: `$CLAUDE_CONFIG_DIR/projects`; default `~/.claude/projects`.
- Discovery: use fresh index entries, otherwise read top-level logs.
  Scanning large log histories can be slower than SQLite discovery.
- Titles: custom/AI title, last-prompt metadata, summary, then a
  first-prompt excerpt.
- Malformed log events: skip partial JSON and invalid field values.
  Invalid IDs keep the filename fallback; valid later metadata wins.
- A fresh `isSidechain: true` excludes a child even if `projectPath`
  is empty. Ignore stale entries. Otherwise read the log if the
  cached cwd is empty or not a string, or `isSidechain` is not a
  boolean. Only boolean `true` in a log marks a subagent; a string
  such as `"false"` does not.
- Missing or empty storage: no records returned.
- Scope: subagent logs are excluded; their IDs are not independent
  interactive resume targets. Archive status is unknown (`None`).

### Lookup errors and limitations

- An ID shared across harnesses needs an explicit harness filter;
  unqualified `get_dialog()` raises `ValueError`.
- Invalid databases/indexes report errors rather than a missing ID.
- A metadata record does not prove the harness can still resume it;
  its transcript may have been removed.
- These storage formats are harness-private and can change upstream.

## Record WKT relations with /open-wkt

Deploy the `open-wkt` skill from this repo (the `ai.skillz`
native way). After creating or entering a worktree and checking its
owner, the agent records its dialog ID and WKT path in
`relations.json`. If the Python package or Xonsh alias is not
available yet, see [Install and load](#install-and-load) near the
top of this guide.

ID here means the harness's session ID (what `ai.skillz` calls a
**dialog ID**). Some harnesses use UUIDs; OpenCode uses `ses_...` IDs.
If no session ID can be found, the agent skips relation recording
and explains that in its reply to you. The opened worktree remains
usable. Supply the ID later with `--record`, or recover it with
`ai.dlogs index` when the logs contain enough information.

The skill calls `aiskillz.record_wkt_relation()` when Python can import
this package. Otherwise, it runs the `aiskillz/cli.py` script from
this repo's source files. Both paths use the same relation writer.

To associate a worktree to a dialog explicitly, use:

```xsh
ai.dlogs index --record oc ses_example --worktree /repos/demo/wkts/feature
```

The CLI accepts an exact dialog ID or a unique saved name after the
harness. It searches that harness across directories, including
archived Codex/OpenCode dialogs, and saves the resolved ID. An ID
match takes precedence over a name match. Missing names/IDs and duplicate names
produce an error before changing any relation; use the correct
harness or an exact ID to resolve it. `0` means the resolved relation
was already saved unchanged.

Or from Python:

```python
from aiskillz import record_wkt_relation

changed: int = record_wkt_relation(
    repo='~/repos/demo',
    harness='oc',
    dialog_id='ses_example',
    wkt='/repos/demo/wkts/feature',
)  # 0 = unchanged, 1 = relation written
```

The Python writer takes an explicit ID without searching saved
dialogs, so skills can record a current ID before it is discoverable.

`--record` can replace this dialog's previously recorded WKT.
`--apply` only fills missing relations. Other dialogs' relations
remain intact. The separate `owner.json` token controls who may
manage or remove a worktree under `/open-wkt`; recording a dialog's
WKT relation does not transfer that lifecycle ownership.

## Recover WKT relations for existing dialogs

An existing dialog may have no WKT relation because its worktree
was opened before relation recording existed, or without this repo's
`/open-wkt` skill. Recovery has two steps: inspect possible
dialog/WKT pairs, then save the pairs you accept.

### 1. Inspect possible dialog/WKT pairs

From any checkout of the repository, run:

```xsh
ai.dlogs index
```

`ai.dlogs index` compares directories recorded in existing dialogs
with Git's registered worktrees. It prints possible pairs and writes
a **preview file** under `.ai/state/dialogs/previews/`. That JSON
file records the dialog IDs, matching WKT paths, the evidence for
each match, and the checksum of `relations.json` at this point.
The file pins what you review for the later `--apply` command.
For example, one printed pair might be:

```text
STATUS     HARNESS:DIALOG ID / NAME
READY      "opencode:ses_example implement_feature"
Resume (xonsh/POSIX sh): ai.resume ses_example -a -b opencode --id ses_example
  "/repos/demo/wkts/feature" [saved-cwd]
```

`READY` means the command found one WKT for this dialog.
`AMBIGUOUS` means it found several; choose one before saving a
relation. In the preview JSON, the `candidates` field lists those
WKT paths and the evidence next to each path.
The terminal preview leaves a blank line between dialog blocks. It
dims status and field labels, highlights dialog identities in cyan
and WKT paths in blue when color is enabled. It omits the repeated
`legacy-owner-matching-dialog-id` marker from human-readable paths;
the preview JSON retains that evidence. Other evidence labels remain
visible next to their paths.

The preview offers a resume command only for named dialogs with an
eligible ID. If the ID starts with a hyphen or contains nonprintable
characters, the preview shows `Resume unavailable` instead and keeps
the escaped dialog identity and WKT evidence visible. For eligible
IDs, `Resume (xonsh/POSIX sh):` appears above the WKT paths when one
command works in both shells. Apostrophes, backslashes, dollar signs
and tildes need separate `Resume (xonsh):`
and `Resume (POSIX sh):` commands. Copy the one for your shell so
the ID stays literal. The title is never an argument: it could be an
option such as `--help`. The ID appears twice so `--id` prevents a
fallback to a different dialog named after a missing ID. `-b` pins
the harness; `-a` finds dialogs whose saved cwd is inside a WKT
rather than the repository root.

Resuming lets you ask the dialog which WKTs it used before choosing
a relation; it does not save that relation. The printed command
uses the harness's saved cwd, not a recorded or proposed WKT.
Append `--cwd PATH` to launch in a directory you choose.

The command then prints the preview path, its SHA-256 checksum, and
an `Apply (xonsh/POSIX sh):` command. Paths with the same special
characters get separate commands too. Run the one for your shell
only after reviewing the pairs. The preview command creates the
preview file; the apply command saves the selected relations in
`relations.json`, which `ai.dlogs` and `list_wkt_relations()` read.

### 2. Save the reviewed relations

For example, a printed shared-shell apply command could be:

```xsh
ai.dlogs index /repos/demo --apply /repos/demo/.ai/state/dialogs/previews/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.json --sha256 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
```

That digest is illustrative; use the exact apply command printed by
your own preview. Python callers can use JSON output to keep the
actual path and digest together:

```xsh
import json
proposal = json.loads($(ai.dlogs index --json))
print(json.dumps(proposal['data'], indent=2))
# Review the printed dialog/WKT pairs before running this line.
ai.dlogs index --apply @(proposal['path']) --sha256 @(proposal['sha256'])
```

For a dialog with several proposed worktrees, add the exact path you
want to save. For example, if `ses_example` matched both `feature`
and `experiment`, choose `feature` with:

```xsh
ai.dlogs index --apply @(proposal['path']) --sha256 @(proposal['sha256']) --choose 'oc:ses_example=/repos/demo/wkts/feature'
```

The chosen WKT must be an absolute path to one of that dialog's
candidates in the preview JSON. Empty and relative choices never
use the caller's working directory. `--apply` checks the preview
checksum and current Git WKT registrations before saving relations.
If `relations.json` changed since the preview was generated, create
and review a new preview. Reapplying an already-saved pair changes
nothing. Later `index` runs skip dialogs already recorded in
`relations.json`.

The current file format saves one worktree per dialog. Supporting
`dialog -> set[WKT]` is a planned extension, including supervisor
dialogs coordinating several worktrees. Multiple historical matches
can be valid; today's `--choose` requirement reflects the current
one-WKT-per-dialog file format.

### How the command finds possible WKT paths

- The dialog's saved `cwd` (the directory remembered by its harness).
- Older `owner.json` files (the worktree lifecycle record written by
  `/open-wkt`). A `dialog` field explicitly records harness and ID;
  an older `session` value is accepted only if it exactly matches a
  known dialog ID from the same harness.
- Codex JSONL logs (`cwd` metadata and `cwd`/`workdir` arguments sent
  to shell tools, which identify the requested command directory).
- Claude JSONL logs (`cwd` fields recorded on dialog events).
- OpenCode message rows (`path.cwd` inside the message's JSON data,
  recording the directory associated with that message).

History inspection skips dialogs already recorded in this repo.
Invalid UTF-8 or JSON in one log line does not hide other lines.
`--no-logs` uses only saved `cwd` and old owner files for evidence;
Claude discovery may still need its logs to read metadata. Unreadable
harness files are listed under `Warning:`. Missing logs or removed
worktrees can leave dialogs under `Unresolved`; those have no
recoverable WKT relation in this run. Existing archive/source filters
from dialog listing still apply.

## Relation files

The relation files live beneath the **main checkout's**
`.ai/state/dialogs`, even when invoked from a linked worktree:

```text
.ai/state/dialogs/
  relations.json       saved dialog/worktree pairs
  previews/<sha256>.json   proposed pairs from ai.dlogs index
  write.guard/            exists only while a writer holds the lock
    writer.json           PID of that Python writer
```

Git identifies the main checkout. A separate Git directory needs
`core.worktree` configured to identify that checkout; without it,
creating a new relation file reports an error. For a bare
repository, `.ai/state/dialogs` is beneath the bare repository
directory. All linked checkouts use the same location.

`write.guard` is acquired with an exclusive directory creation. A
crashed writer can leave it behind and block later writes. Inspect
`writer.json` and the process before removing a stale guard; PID
reuse means the number alone is insufficient to identify the writer.

An earlier local prototype wrote
`.git/ai-skillz-dialogs/associations.json`. This version does not
import that file or its saved previews. If you used that prototype,
inspect its dialog/WKT pairs and record each one with `--record`, or
review a fresh `ai.dlogs index` preview. Leave the old file intact
until you have verified the new `relations.json` records.

## Python package layers

See [the package layout](../aiskillz/README.md) for the entry points,
dependency direction, and how the CLI, dialog readers, WKT indexer,
and Git discovery work together.

## Verification

Install the `test` extra in your development environment for pytest.
The existing unittest suites run under pytest without a rewrite;
new tests can use pytest fixtures as shared setup evolves. Xontrib
integration tests also require Xonsh in that environment.

The `Tests` GitHub Actions workflow runs on pull requests and pushes
to `main`, and supports manual dispatch. Each job prints its tested
commit and Python version:

- Package: Python 3.13, 3.14 and 3.15, including installed Xontrib loading,
  completion, dialog readers, resume and WKT indexing.
- Deployment: Python 3.15, skill validation and the full deployment
  suite, including commit-plan's real-terminal pager/editor tests.
  Separate steps cover workflow-state migration and benchmark capture.
  Optional OpenCode CLI checks skip when that executable is absent.

Run the same package selection locally:

```xsh
python -m pytest -p no:xonsh -q \
    tests/test_dialog_index.py tests/test_dlogs.py \
    tests/test_harness_stores.py tests/test_worktree_dialogs.py \
    tests/test_resume.py tests/test_resume_completion.py \
    tests/test_dialog_timestamps.py tests/test_git_discovery.py \
    tests/test_aiskillz_layers.py
```

Deployment checks run separately; package building is optional:

```xsh
bash scripts/validate-skills.sh
bash tests/deploy/test-deploy.sh
uv build
```

## Handoff for the next package session

TODO: evaluate KDL 2 for association metadata and previews. Start
with [kdl-py](https://github.com/tabatkins/kdlpy): its Python parser
and serializer support KDL 2 without requiring a native build.
Before switching formats, define the schema, deterministic encoding
for preview hashes, and regenerate previews when their format
changes. JSON remains the current on-disk format.

TODO: qualify [dulwich worktree discovery](https://dulwich.io/api/dulwich.worktree.WorkTreeContainer.html)
([source](https://github.com/dulwich/dulwich)) as the shared backend
for repository and linked-worktree queries.
Measure it against the cached Git CLI path using many dialogs in one
repo and dialogs across repos. Cover bare repositories, relocated
checkouts, stale registrations, symlinks and conflicting `GIT_*`
environment variables before replacing the current queries. `dulwich`
can remove discovery subprocesses; it cannot interpret our owner
files or decide which dialog association takes precedence.

Keep the initial API small until it has been exercised by a calling
application. Confirm duplicate-name labels and directory filtering with the
caller before stabilizing them as a public API. Add typed session
records when launch integration needs a stronger contract.

Qualify native SDK or ACP adapters when we need resume, live events,
interrupts, or other control operations. Preserve a distinct offline
listing path and explicit per-harness capabilities. Do not assume that
a shared model-provider API can resume another harness's dialogs.

Measure Claude log discovery on larger synthetic histories before
adding caching. If needed, use file metadata to invalidate caches and
retain a complete uncached path. Extend fixtures for storage versions,
platform-specific roots, stale indexes, and source kinds as encountered.

Package CI covers the supported Python versions and Xonsh loading.
Before publishing, decide the release/version policy, qualify Xonsh
versions and check distribution contents. `ai.resume` launches an
existing harness CLI; native SDK control remains follow-up work.

## Coordination with ai.reply

The sibling `ai.reply` project already has discovery in
`python/ai_reply_codex.py`, `python/ai_reply_extract.py`, and
`lua/ai/reply/providers/claude.lua`. The intended shared boundary is
session discovery in `aiskillz`; reply extraction and picker behavior
remain consumer responsibilities. Do not import sibling checkout
files through ad hoc Python path modifications.

Before moving those callers, provide an explicit adapter for these
existing differences:

- Fields: `name` becomes `title`, `harness` becomes `provider`, and
  `cwd` becomes `directory`; `updated_at` is seconds, while the
  Python consumers use milliseconds. Claude also needs a transcript
  path, which the current shared records do not expose.
- Scope: the OpenCode consumer includes descendant directories and
  legacy worktree-owner scopes. `aiskillz` currently matches exact cwd.
- Sources: the Codex consumer selects CLI roots, while this package
  also includes editor sessions. Preserve consumer filtering.
- Titles: Claude now shares the latest custom/AI title and last-prompt
  precedence. This package additionally supports summary/first-prompt
  fallback and fresh session indexes.
- Limits: Claude's picker caps all-scope results at 30; the shared
  reader must remain complete. Apply picker limits in the consumer.

A follow-up should move representative synthetic fixtures alongside
the shared readers, test those adapters against the existing picker
contracts, and then remove duplicated discovery. SDK/control work
can proceed independently when launching or streaming is required.
