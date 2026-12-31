# Copyright (C) 2025-2026 baudco — Tyler Goodlet and contributors.
# Licensed under the GNU Affero General Public License v3.0.
# See LICENSE and LICENSING.md for terms and commercial licensing.

'''
Resolve a dialog name or ID to a harness command and directory.

`cli.resume_main()` calls `resume_target()` to select a record from
`dialogs.list_dialogs()` and construct a launch. Resolution never
starts or probes a harness. The CLI owns the child process; library
callers may probe capabilities separately.

The harness's saved cwd determines where to start unless the caller
supplies `--cwd`. `WktLookup` provides context for warnings and the
`ai.dlogs` WKT column, never a replacement launch directory.

'''

from pathlib import Path
from collections.abc import Mapping
import os
import re
import subprocess
from typing import (
    NotRequired,
    TypedDict,
)

from . import dialogs
from ._display import display_name
from .wkt import WktLookup


# Help is a local capability probe, not a model turn. Bound a stuck
# CLI so an explicit library probe can return promptly without
# requiring the caller to wait for an unresponsive installation.
_CODEX_HELP_TIMEOUT_SECONDS: int = 5


class ResumeTarget(TypedDict):
    '''
    Describe a resolved launch without starting a harness.

    - `resume_target()` returns the exact saved name and identity
      (`harness`, `id`), not a shortened table label.

    - `argv` holds literal process arguments. `cwd` is the absolute
      launch directory; `saved_cwd` preserves the harness value.

    - Optional `warnings` describe WKT metadata, not instructions
      to change directory. The caller decides whether to launch.

    '''

    name: str
    id: str
    harness: str
    cwd: str
    saved_cwd: str
    argv: list[str]
    warnings: NotRequired[list[str]]


def codex_supports_no_daemon() -> bool:
    '''
    Check whether this Codex CLI accepts --no-daemon on resume.

    Library callers that need standalone mode can probe installed
    help rather than a version string because packaging can differ.
    Missing, failed, or unresponsive help means support was not
    established. `ai.resume` does not perform this probe.

    '''
    try:
        result: subprocess.CompletedProcess[str] = subprocess.run(
            [
                'codex',
                'resume',
                '--help',
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=_CODEX_HELP_TIMEOUT_SECONDS,
        )

    except (
        OSError,
        subprocess.TimeoutExpired,
    ):
        return False

    return (
        result.returncode == 0
        and
        re.search(
            pattern=r'(?m)^\s*--no-daemon(?:\s|$)',
            string=result.stdout + '\n' + result.stderr,
        ) is not None
    )


def valid_resume_id(dialog_id: object) -> bool:
    '''
    Check whether a saved ID can be passed to a harness CLI.

    `index_main()` must check before printing a command: an ID such
    as `--help` reaches argparse before `resume_target()` can reject
    it. Neither caller should emit control characters as arguments.

    '''
    return (
        isinstance(dialog_id, str)
        and
        bool(dialog_id)
        and
        not dialog_id.startswith('-')
        and
        dialog_id.isprintable()
    )


def resume_target(
    name: str,
    repo: str = '.',
    harness: str|None = None,
    all_repos: bool = False,
    dialog_id: str|None = None,
    cwd: str|None = None,
    *,
    codex_no_daemon: bool = False,
    environ: Mapping[str, str]|None = None,
) -> ResumeTarget:
    '''
    Return one dialog's harness argv and launch directory.

    Selection:
    - Search saved cwd in `repo`; `all_repos=True` widens that scope.

    - Match an exact ID first. Otherwise match exact saved names and
      normalized, possibly shortened `ai.dlogs` NAME cells together.

    - Never break ties by recency. `harness` and `dialog_id` narrow
      ambiguous names or cross-harness IDs.

    Launch directory:
    - Use the harness's saved cwd, not the search scope or a WKT.
      This is not necessarily the last directory an agent used.

    - Explicit `cwd` overrides the saved directory and bypasses WKT
      lookup. Resolve relative overrides from the invocation cwd.

    - Require a directory the child can enter, even for a dry run.
      Conflicting or unavailable WKT metadata only adds warnings.

    - Orchestrating callers must validate and supply their intended
      launch directory; a dialog match does not authorize it.

    Process boundary:
    - Return argv, saved cwd, launch cwd and optional warning
      strings.

    - Never probe or launch a harness. `codex_no_daemon` is a
      capability observation supplied by the caller; `environ`
      selects metadata directories just as it does for
      `list_dialogs()`.

    '''
    if (
        not isinstance(name, str)
        or
        not name
    ):
        raise ValueError(
            f'NAME_OR_ID must be a nonempty string; got {name!r}'
        )

    scope: str|None = repo
    if all_repos:
        scope = None

    records: list[dict] = dialogs.list_dialogs(
        path=scope,
        harness=harness,
        environ=environ,
    )
    record: dict
    matches: list[dict] = [
        record for record in records
        if record['id'] == name
    ]
    if not matches:
        # A literal name can also be another row's displayed label.
        # Count both instead of guessing which one was copied.
        matches = [
            record for record in records
            if (
                record['name'] == name
                or
                display_name(name=record['name']) == name
            )
        ]

    if dialog_id is not None:
        matches = [
            record for record in matches
            if record['id'] == dialog_id
        ]

    if not matches:
        raise ValueError(
            f'No dialog matching {name!r} in the selected scope; '
            f'harness={harness!r}, repo={scope!r}, '
            f'dialog_id={dialog_id!r}'
        )

    if len(matches) > 1:
        options: list[str] = []
        row: dict
        for row in matches:
            backend: str = row['harness']
            matched_id: str = row['id']
            saved_cwd: str = row['cwd']
            options.append(
                f'{backend}:{matched_id!r} @ {saved_cwd!r}',
            )

        choices: str = ', '.join(options)
        raise ValueError(
            f'Dialog selector {name!r} is ambiguous; '
            f'use --id, -b, or --repo: {choices}'
        )

    selected: dict = matches[0]
    did: str = selected['id']
    provider: str = selected['harness']
    dialog_name: str = selected['name']
    if not valid_resume_id(dialog_id=did):
        raise ValueError(
            f'Dialog ID is invalid for a harness CLI: {did!r}; '
            f'harness={provider!r}, name={dialog_name!r}'
        )

    commands: dict[str, list[str]] = {
        'codex': [
            'codex',
            'resume',
            did,
        ],
        'opencode': [
            'opencode',
            '--session',
            did,
        ],
        'claude': [
            'claude',
            '--resume',
            did,
        ],
    }

    if provider not in commands:
        raise ValueError(
            f'Unsupported harness: {provider!r}; '
            f'dialog={dialog_name!r}, id={did!r}'
        )

    if (
        provider == 'codex'
        and
        codex_no_daemon
    ):
        commands['codex'] = [
            'codex',
            'resume',
            '--no-daemon',
            did,
        ]

    raw_cwd: object = selected.get('cwd')
    saved: str = raw_cwd if isinstance(raw_cwd, str) else ''
    requested: str = saved if cwd is None else cwd
    try:
        # Path('') means the invocation cwd. Only an explicit
        # relative override such as --cwd . may use that base.
        if not requested:
            raise ValueError('empty directory')

        directory: Path = Path(requested).expanduser()
        if (
            cwd is None
            and
            not directory.is_absolute()
        ):
            raise ValueError('saved cwd must be absolute')

        directory = directory.resolve(strict=True)
        if not directory.is_dir():
            raise NotADirectoryError(requested)

        # Stat can succeed without permission to enter the final
        # directory. Check search access before preview or launch.
        if not os.access(path=directory, mode=os.X_OK):
            raise PermissionError('no search permission')
    except (
        OSError,
        RuntimeError,
        ValueError,
    ) as error:
        source: str = 'saved cwd' if cwd is None else '--cwd'
        raise ValueError(
            f'Cannot use {source} {requested!r}: {error!r}; '
            f'dialog={dialog_name!r}, id={did!r}, '
            f'harness={provider!r}\n'
            f'Use --cwd to choose an existing directory.'
        ) from error

    target: ResumeTarget = {
        'name': dialog_name,
        'id': did,
        'harness': provider,
        'cwd': str(directory),
        'saved_cwd': saved,
        'argv': commands[provider],
    }

    if cwd is None:
        warning: str|None = _wkt_warning(target)
        if warning:
            launch_cwd: str = str(directory)
            target['warnings'] = [
                warning,
                f'Resuming in saved cwd: {launch_cwd!r}',
            ]

    return target


def _wkt_warning(target: ResumeTarget) -> str|None:
    '''
    Explain recorded WKT evidence after choosing the saved cwd.

    - A relation records work in a checkout, not the last cwd of
      the harness. Report a different root without launching there.

    - Ignore enclosing checkouts inferred for `ai.dlogs` display.
      Only recorded paths and lookup failures merit a warning.

    '''
    cwd: str = target['cwd']
    harness: str = target['harness']
    dialog_id: str = target['id']
    name: str = target['name']
    context: str = (
        f'dialog={name!r}, id={dialog_id!r}, harness={harness!r}'
    )
    lookup: WktLookup = WktLookup()
    try:
        roots: set[str] = lookup.roots(
            cwd, harness, dialog_id, infer_from_cwd=False,
        )
        if len(roots) == 1:
            root: str = next(iter(roots))
            # A registered WKT can disappear after lookup.
            if not Path(root).is_dir():
                return (
                    f'Recorded WKT directory is missing: {root!r}; '
                    f'{context}'
                )

            if root != cwd:
                return (
                    f'Recorded WKT differs from saved cwd: '
                    f'{root!r}; {context}'
                )

        elif len(roots) > 1:
            return (
                f'Several WKTs match this dialog: {roots!r}; '
                f'{context}'
            )

        elif lookup.has_relation(cwd, harness, dialog_id):
            recorded: set[str] = lookup.recorded_roots(
                cwd, harness, dialog_id,
            )
            path: str
            paths: str = ', '.join(
                repr(path) for path in sorted(recorded)
            )
            return (
                f'Recorded WKT is no longer available: {paths}; '
                f'{context}'
            )
    except (
        OSError,
        ValueError,
    ) as error:
        return f'Cannot read WKT metadata: {error!r}; {context}'

    return None
