# Copyright (C) 2025-2026 baudco — Tyler Goodlet and contributors.
# Licensed under the GNU Affero General Public License v3.0.
# See LICENSE and LICENSING.md for terms and commercial licensing.

'''
Check name and ID resume selection without starting real harnesses.

'''

import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from aiskillz import (
    ResumeTarget,
    _resume,
)
from aiskillz.cli import (
    format_dialog_table,
    resume_main,
)


@pytest.mark.parametrize(
    'selector', [
        'Build feature',
        'dialog-id',
    ],
)
@pytest.mark.parametrize(
    (
        'harness',
        'argv',
    ),
    [
        ('codex', [
            'codex',
            'resume',
            'dialog-id',
        ]),
        ('opencode', [
            'opencode',
            '--session',
            'dialog-id',
        ]),
        ('claude', [
            'claude',
            '--resume',
            'dialog-id',
        ]),
    ],
)
def test_resume_name_routes_to_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    harness: str,
    argv: list[str],
    selector: str,
) -> None:
    '''
    Names and IDs must resolve to the same harness command.

    - Feed one dialog from a temporary directory and select it by
      either name or ID.

    - Assert each CLI receives its ID and that both selectors
      preserve cwd filtering and all-repo opt-in.

    '''
    record: dict = {
        'name': 'Build feature',
        'id': 'dialog-id',
        'harness': harness,
        'cwd': str(tmp_path),
    }
    listing: Mock = Mock(return_value=[record])
    monkeypatch.setattr(_resume.dialogs, 'list_dialogs', listing)
    probe: Mock = Mock(return_value=False)
    monkeypatch.setattr(
        _resume, 'codex_supports_no_daemon', probe,
    )
    target: ResumeTarget = _resume.resume_target(
        name=selector, repo=str(tmp_path),
    )
    assert target['argv'] == argv
    assert target['cwd'] == str(tmp_path)
    assert listing.call_args.kwargs['path'] == str(tmp_path)
    _resume.resume_target(name=selector)
    assert listing.call_args.kwargs['path'] == '.'
    _resume.resume_target(name=selector, all_repos=True)
    assert listing.call_args.kwargs['path'] is None
    probe.assert_not_called()


def test_resume_id_precedes_name_and_refuses_id_collisions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    '''
    Treating every selector as a name could launch the wrong dialog.

    - Give one dialog an ID that another uses as its name. The CLI
      dry run must select the exact ID.

    - A conflicting `--id` must fail rather than fall back to a name.

    - Add a cross-harness ID collision: refuse it until a harness
      filter narrows the result.

    '''
    rows: list[dict] = [
        {
            'name': 'Actual dialog',
            'id': 'shared-id',
            'harness': 'opencode',
            'cwd': str(tmp_path),
        },
        {
            'name': 'shared-id',
            'id': 'other-id',
            'harness': 'claude',
            'cwd': str(tmp_path),
        },
    ]

    def listing(**kwargs) -> list[dict]:
        '''
        Supply the requested harness scope to resume selection.

        '''
        return [
            row for row in rows
            if kwargs['harness'] in (
                None,
                row['harness'],
            )
        ]

    monkeypatch.setattr(_resume.dialogs, 'list_dialogs', listing)
    monkeypatch.setattr(
        _resume.WktLookup, 'roots', Mock(return_value=set()),
    )
    assert resume_main([
        'shared-id',
        '--dry-run',
    ]) == 0
    target: dict = json.loads(capsys.readouterr().out)
    assert target['name'] == 'Actual dialog'
    assert target['argv'] == [
        'opencode',
        '--session',
        'shared-id',
    ]
    with pytest.raises(ValueError, match='No dialog matching'):
        _resume.resume_target('shared-id', dialog_id='other-id')

    rows.append({
        'name': 'Collision',
        'id': 'shared-id',
        'harness': 'claude',
        'cwd': str(tmp_path),
    })
    with pytest.raises(ValueError, match='ambiguous'):
        _resume.resume_target('shared-id')
    target = _resume.resume_target('shared-id', harness='claude')
    assert target['argv'] == [
        'claude',
        '--resume',
        'shared-id',
    ]


@pytest.mark.parametrize(
    (
        'help_text',
        'returncode',
        'expected',
    ),
    [
        (
            '      --no-daemon\n',
            0,
            True,
        ),
        (
            '      --last\n',
            0,
            False,
        ),
        (
            '      --no-daemon\n',
            1,
            False,
        ),
    ],
)
def test_explicit_probe_checks_codex_help_for_no_daemon(
    monkeypatch: pytest.MonkeyPatch,
    help_text: str,
    returncode: int,
    expected: bool,
) -> None:
    '''
    Recognize standalone mode only when Codex advertises it.

    - Stub resume help with and without the option, including a
      failed help command that mentions it.
    - A library caller's explicit probe reports support only when
      a successful help response lists the option.

    '''
    probe: Mock = Mock(return_value=SimpleNamespace(
        returncode=returncode,
        stdout=help_text,
        stderr='',
    ))
    monkeypatch.setattr(_resume.subprocess, 'run', probe)

    assert _resume.codex_supports_no_daemon() is expected
    probe.assert_called_once_with(
        [
            'codex',
            'resume',
            '--help',
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )


def test_codex_resume_keeps_native_server_policy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    '''
    Keep Codex's own server policy when resuming by dialog name.

    - Previously, merely advertising `--no-daemon` caused the CLI
      to force standalone mode, which could hit the thread lock
      instead of resuming through Codex's shared server.

    - Give the resolver a named dialog with a distinct UUID and
      saved cwd. Stub subprocess calls to return successful help
      advertising the flag if the obsolete probe runs.

    - Dry-run must make no child calls. The simulated launch must
      start only `codex resume UUID` in the same cwd it previewed.

    '''
    dialog_id: str = '12345678-abcd-4abc-abcd-123456789abc'
    saved_cwd: str = str(tmp_path)
    record: dict[str, str] = {
        'name': 'Feature',
        'id': dialog_id,
        'harness': 'codex',
        'cwd': saved_cwd,
    }
    listing: Mock = Mock(return_value=[record])
    monkeypatch.setattr(_resume.dialogs, 'list_dialogs', listing)
    monkeypatch.setattr(
        _resume.WktLookup, 'roots',
        Mock(return_value=set()),
    )
    process: Mock = Mock(return_value=SimpleNamespace(
        returncode=0,
        stdout='      --no-daemon\n',
        stderr='',
    ))
    monkeypatch.setattr('aiskillz.cli.subprocess.run', process)
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which', Mock(return_value='/bin/codex'),
    )
    expected_argv: list[str] = ['codex', 'resume', dialog_id]

    assert resume_main(argv=['Feature', '--dry-run']) == 0
    preview: dict[str, object] = json.loads(capsys.readouterr().out)
    assert preview['argv'] == expected_argv
    assert preview['cwd'] == saved_cwd
    process.assert_not_called()

    assert resume_main(argv=['Feature']) == 0
    process.assert_called_once_with(
        expected_argv,
        cwd=saved_cwd,
        check=False,
    )


def test_public_resolution_never_probes_a_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    Workspace previews must not spawn a harness capability probe.

    - The old resolver executed `codex resume --help` as part of
      argv construction.

    - Resolve an exact ID with the task's explicit cwd while
      `subprocess.run` raises on any invocation.

    - Assert the saved cwd remains distinct and capabilities affect
      argv only when supplied explicitly by the caller.

    '''
    from aiskillz import resume_target

    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs',
        Mock(return_value=[{
            'name': 'Exact title',
            'id': 'dialog-id',
            'harness': 'codex',
            'cwd': str(tmp_path / 'old-directory'),
        }]),
    )
    process: Mock = Mock(side_effect=AssertionError('spawned'))
    monkeypatch.setattr(_resume.subprocess, 'run', process)
    target: ResumeTarget = resume_target(
        name='dialog-id', harness='codex', cwd=str(tmp_path),
    )
    assert target['cwd'] == str(tmp_path)
    assert target['saved_cwd'] == str(tmp_path / 'old-directory')
    assert target['argv'] == [
        'codex',
        'resume',
        'dialog-id',
    ]
    target = resume_target(
        name='dialog-id', harness='codex', cwd=str(tmp_path),
        codex_no_daemon=True,
    )
    assert '--no-daemon' in target['argv']
    process.assert_not_called()


def test_duplicate_name_requires_explicit_selection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    Two harnesses can assign the same name to different dialogs.

    - Return both records for one directory.
    - The resolver must not pick the newest or first result, and an
      ID can select one.

    '''
    rows: list[dict] = [
        {
            'name': 'Shared',
            'id': 'one',
            'harness': 'codex',
            'cwd': str(tmp_path),
        },
        {
            'name': 'Shared',
            'id': 'two',
            'harness': 'opencode',
            'cwd': str(tmp_path),
        },
    ]
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs',
        lambda **kwargs: rows,
    )
    with pytest.raises(ValueError, match='ambiguous'):
        _resume.resume_target('Shared')
    target: ResumeTarget = _resume.resume_target(
        name='Shared', dialog_id='two',
    )
    assert target['argv'] == [
        'opencode',
        '--session',
        'two',
    ]


def test_copied_short_name_must_identify_one_dialog(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    The table shortens long names that users may copy verbatim.

    - Give two dialogs the same 35-character prefix.
    - The visible label must be accepted for a unique record, then
      refused once another dialog shares that label.

    '''
    prefix: str = 'x' * 35
    rows: list[dict] = [{
        'name': prefix + ' first',
        'id': 'one',
        'harness': 'codex',
        'cwd': str(tmp_path),
    }]
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs',
        lambda **kwargs: rows,
    )
    label: str = prefix + '…'
    assert _resume.resume_target(label)['id'] == 'one'
    rows.append({
        'name': prefix + ' second',
        'id': 'two',
        'harness': 'claude',
        'cwd': str(tmp_path),
    })
    with pytest.raises(ValueError, match='ambiguous'):
        _resume.resume_target(label)


@pytest.mark.parametrize(
    'suffix', ['', 'x' * 30], ids=['normalized', 'truncated'],
)
def test_rendered_selector_ignores_raw_prefix_lookalikes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    suffix: str,
) -> None:
    '''
    Resolve the actual NAME cell after whitespace normalization.

    - A tab and a newline used to hide the saved title from raw
      prefix matching. With a long suffix, the shorter lookalike
      alone matched the retained 35 characters and won instead.

    - Render one row so its final line is just the name. Check the
      short label and the 36-character truncated label separately.

    - Add the lookalike only for the truncated case. Both the full
      saved name and the copied label must keep the original ID.

    '''
    original: str = ' Build\t\n plan' + suffix
    row: dict[str, str] = {
        'name': original,
        'id': 'saved',
        'harness': 'claude',
        'cwd': str(tmp_path),
    }
    rows: list[dict[str, str]] = [row]
    label: str = format_dialog_table(sessions=rows).splitlines()[-1]
    if suffix:
        assert label == 'Build plan' + 'x' * 25 + '…'
        rows.append({
            **row,
            'id': 'shorter',
            'name': label[:-1],
        })

    else:
        assert label == 'Build plan'

    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=rows),
    )
    assert _resume.resume_target(name=label)['id'] == 'saved'
    assert _resume.resume_target(name=original)['id'] == 'saved'
    assert row['name'] == original


@pytest.mark.parametrize(
    'length', [10, 35], ids=['normalized', 'literal-ellipsis'],
)
def test_rendered_collision_never_launches_a_name_match(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    length: int,
) -> None:
    '''
    Refuse ambiguous table labels unless an exact ID wins.

    - The short title loses a tab; the long title loses its tail
      after 35 characters. Another dialog literally owns that label,
      including the ellipsis in the long case. Exact name priority
      used to silently choose the second dialog.

    - Copy the first row's label. The CLI must fail before launch,
      but an explicit ID filter can select either name match.

    - Add a dialog whose ID equals the label. That ID wins even
      over the literal name. A conflicting filter must not fall
      through to a name match.

    '''
    prefix: str = 'x' * length
    first: dict[str, str] = {
        'name': prefix + '\tmore',
        'id': 'first',
        'harness': 'claude',
        'cwd': str(tmp_path),
    }
    label: str = format_dialog_table(
        sessions=[first],
    ).splitlines()[-1]
    rows: list[dict[str, str]] = [first, {
        **first,
        'name': label,
        'id': 'literal',
    }]
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=rows),
    )
    monkeypatch.setattr(
        _resume.WktLookup, 'roots', Mock(return_value=set()),
    )
    launch: Mock = Mock()
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which',
        Mock(return_value='/bin/claude'),
    )
    failure: pytest.ExceptionInfo[SystemExit]
    with pytest.raises(SystemExit) as failure:
        resume_main(argv=[label])

    assert failure.value.code == 1
    assert 'ambiguous' in capsys.readouterr().err
    launch.assert_not_called()
    dialog_id: str
    for dialog_id in ('first', 'literal'):
        assert _resume.resume_target(
            name=label, dialog_id=dialog_id,
        )['id'] == dialog_id

    rows.append({
        **first,
        'name': 'ID match',
        'id': label,
    })
    assert _resume.resume_target(name=label)['name'] == 'ID match'
    with pytest.raises(ValueError, match='No dialog matching'):
        _resume.resume_target(name=label, dialog_id='first')


@pytest.mark.parametrize(
    'all_repos', [False, True], ids=['repo', 'all-repos'],
)
def test_search_scope_does_not_choose_launch_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    all_repos: bool,
) -> None:
    '''
    Resume in the saved cwd even when a recorded WKT differs.

    - A single live WKT used to redirect the child. Give the CLI
      three distinct paths: invocation cwd, saved cwd and WKT.

    - Select the same dialog with `--repo` and `-a`. Verify the
      discovery filter, the dry run and the simulated child cwd.
      The WKT belongs in a warning, not in the launch command.

    - Only `--cwd .` requests the invocation directory. It must
      bypass WKT lookup and leave the saved path intact.

    '''
    monkeypatch.chdir(tmp_path)
    saved: Path = tmp_path / 'saved'
    saved.mkdir()
    wkt: Path = tmp_path / 'feature'
    wkt.mkdir()
    row: dict[str, str] = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'codex',
        'cwd': str(saved),
    }
    listing: Mock = Mock(return_value=[row])
    monkeypatch.setattr(_resume.dialogs, 'list_dialogs', listing)
    lookup: Mock = Mock(return_value={str(wkt)})
    monkeypatch.setattr(_resume.WktLookup, 'roots', lookup)
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which', Mock(return_value='/bin/codex'),
    )
    launch: Mock = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    argv: list[str] = ['Feature']
    if all_repos:
        argv.append('-a')

    else:
        argv.extend(['--repo', str(saved)])

    assert resume_main(argv=[*argv, '--dry-run']) == 0
    scope: str|None = None if all_repos else str(saved)
    assert listing.call_args.kwargs['path'] == scope
    preview: ResumeTarget = json.loads(capsys.readouterr().out)
    assert preview['cwd'] == preview['saved_cwd'] == str(saved)
    assert str(wkt) in preview['warnings'][0]
    launch.assert_not_called()

    assert resume_main(argv=argv) == 0
    launch.assert_called_once_with(
        ['codex', 'resume', 'id'], cwd=str(saved), check=False,
    )
    diagnostic: str = capsys.readouterr().err
    assert str(wkt) in diagnostic
    assert str(saved) in diagnostic
    lookup.reset_mock()
    assert resume_main(argv=[*argv, '--cwd', '.', '--dry-run']) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview['cwd'] == str(tmp_path)
    assert preview['saved_cwd'] == str(saved)
    assert 'warnings' not in preview
    lookup.assert_not_called()


def test_multiple_wkts_are_advisory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    Keep the saved cwd when several owner records match a dialog.

    - A live association previously authorized a redirect. Neither
      lookup order nor ambiguity should decide where to launch.

    - Return two live paths and check that `resume_target()` warns
      without choosing either. An explicit choice still wins.

    '''
    wkt: Path = tmp_path / 'feature'
    wkt.mkdir()
    other: Path = tmp_path / 'other'
    other.mkdir()
    row: dict[str, str] = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'codex',
        'cwd': str(tmp_path),
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=[row]),
    )
    lookup: Mock = Mock(return_value={str(wkt), str(other)})
    monkeypatch.setattr(_resume.WktLookup, 'roots', lookup)
    target: ResumeTarget = _resume.resume_target(name='Feature')
    assert target['cwd'] == str(tmp_path)
    assert 'Several WKTs' in target['warnings'][0]
    assert _resume.resume_target(
        name='Feature', cwd=str(other),
    )['cwd'] == str(other)


def test_missing_saved_cwd_requires_explicit_choice(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    '''
    Never substitute a live WKT for an unusable saved directory.

    - A dialog with a missing saved cwd could launch elsewhere
      because `resume_target()` checked the WKT instead. Supply
      a live match and a deleted path while searching with `-a`.

    - Check the CLI error identifies the missing path and requires
      `--cwd` before any launch. Choosing the WKT explicitly works
      without replacing the saved path in the returned record.

    '''
    missing: Path = tmp_path / 'gone'
    row: dict[str, str] = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'claude',
        'cwd': str(missing),
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=[row]),
    )
    lookup: Mock = Mock(return_value={str(tmp_path)})
    monkeypatch.setattr(_resume.WktLookup, 'roots', lookup)
    launch: Mock = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which',
        Mock(return_value='/bin/claude'),
    )
    failure: pytest.ExceptionInfo[SystemExit]
    with pytest.raises(SystemExit) as failure:
        resume_main(argv=['Feature', '-a'])

    assert failure.value.code == 1
    diagnostic: str = capsys.readouterr().err
    assert str(missing) in diagnostic
    assert '--cwd' in diagnostic
    launch.assert_not_called()
    target: ResumeTarget = _resume.resume_target(
        name='Feature', all_repos=True, cwd=str(tmp_path),
    )
    assert target['cwd'] == str(tmp_path)
    assert target['saved_cwd'] == str(missing)
    lookup.assert_not_called()


@pytest.mark.parametrize(
    'dry_run', [True, False], ids=['preview', 'launch'],
)
def test_resume_requires_directory_search_permission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    dry_run: bool,
) -> None:
    '''
    Reject a saved cwd the child cannot enter, even in a dry run.

    - Mode 0600 permits reading the directory but not searching it.
      `Path.is_dir()` still succeeded, so preview accepted a cwd
      that failed at launch without suggesting `--cwd`.

    - Exercise both CLI paths with a real permission denial. Check
      the diagnostic and that neither path reaches the child runner.
      An explicit `--cwd .` must still launch from the caller's cwd.

    '''
    monkeypatch.chdir(tmp_path)
    closed: Path = tmp_path / 'closed'
    closed.mkdir()
    row: dict[str, str] = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'claude',
        'cwd': str(closed),
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=[row]),
    )
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which',
        Mock(return_value='/bin/claude'),
    )
    launch: Mock = Mock(return_value=SimpleNamespace(returncode=0))
    # Replace only the CLI runner, not Git's subprocess calls.
    monkeypatch.setattr(
        'aiskillz.cli.subprocess', SimpleNamespace(run=launch),
    )
    argv: list[str] = ['Feature', '-a']
    if dry_run:
        argv.append('--dry-run')

    closed.chmod(mode=0o600)
    try:
        if os.access(path=closed, mode=os.X_OK):
            pytest.skip('This user can still search mode 0600')

        assert closed.is_dir()
        failure: pytest.ExceptionInfo[SystemExit]
        with pytest.raises(SystemExit) as failure:
            resume_main(argv)

        assert failure.value.code == 1
        diagnostic: str = capsys.readouterr().err
        assert str(closed) in diagnostic
        assert 'search permission' in diagnostic
        assert 'Use --cwd' in diagnostic
        launch.assert_not_called()
        assert resume_main(argv=['Feature', '-a', '--cwd', '.']) == 0
        launch.assert_called_once_with(
            ['claude', '--resume', 'id'],
            cwd=str(tmp_path),
            check=False,
        )
    finally:
        closed.chmod(mode=0o700)


def test_resume_here_requires_a_deliberate_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    Do not mistake incomplete cwd metadata for a request to run here.

    - Resolving a saved `.` or an empty `--cwd` used to select the
      invocation directory. Give both paths an existing base so
      checking directory existence alone cannot pass this test.

    - Reject both implicit choices. A matching recorded WKT should
      add no warning and a missing override must not fall back to
      that valid saved cwd.

    '''
    monkeypatch.chdir(tmp_path)
    row: dict[str, str] = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'opencode',
        'cwd': '.',
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs', Mock(return_value=[row]),
    )
    lookup: Mock = Mock(return_value={str(tmp_path)})
    monkeypatch.setattr(_resume.WktLookup, 'roots', lookup)
    with pytest.raises(ValueError, match='Use --cwd'):
        _resume.resume_target(name='Feature', all_repos=True)

    row['cwd'] = str(tmp_path)
    target: ResumeTarget = _resume.resume_target(name='Feature')
    assert target['cwd'] == str(tmp_path)
    assert 'warnings' not in target
    override: str
    for override in ('', 'missing'):
        with pytest.raises(ValueError, match='Use --cwd'):
            _resume.resume_target(name='Feature', cwd=override)


@pytest.mark.parametrize(
    'failure',
    [
        ValueError('Malformed relation file'),
        OSError('Cannot read relation file'),
    ],
)
def test_wkt_metadata_failure_cannot_block_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    failure: Exception,
) -> None:
    '''
    Optional WKT lookup used to prevent an otherwise valid resume.

    - Make `WktLookup.roots()` raise for corrupt or unreadable
      relation metadata while the dialog's saved cwd still exists.
    - The CLI must launch the selected harness there, report the
      metadata warning and return its exit status.
    - An explicit --cwd bypasses lookup entirely and does not emit a
      metadata warning.

    '''
    row: dict = {
        'name': 'Feature',
        'id': 'dialog-id',
        'harness': 'claude',
        'cwd': str(tmp_path),
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs',
        Mock(return_value=[row]),
    )
    lookup: Mock = Mock(side_effect=failure)
    monkeypatch.setattr(_resume.WktLookup, 'roots', lookup)
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which',
        Mock(return_value='/bin/claude'),
    )
    launch: Mock = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    assert resume_main(['Feature']) == 0
    launch.assert_called_once_with(
        [
            'claude',
            '--resume',
            'dialog-id',
        ],
        cwd=str(tmp_path),
        check=False,
    )
    assert str(failure) in capsys.readouterr().err
    lookup.reset_mock()
    target: ResumeTarget = _resume.resume_target(
        name='Feature', cwd=str(tmp_path),
    )
    assert 'warnings' not in target
    lookup.assert_not_called()


def test_missing_recorded_directory_uses_saved_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    A recorded directory can disappear after Git lookup verifies it.

    - Return a nonexistent WKT from `WktLookup.roots()` with an
      existing saved cwd.
    - The resolver must warn and use saved cwd, preserving optional
      indexing even when metadata checks race with worktree teardown.
    - If saved cwd is also gone, the remaining failure concerns the
      launch directory and suggests --cwd.

    '''
    missing: Path = tmp_path / 'gone'
    row: dict = {
        'name': 'Feature',
        'id': 'dialog-id',
        'harness': 'claude',
        'cwd': str(tmp_path),
    }
    monkeypatch.setattr(
        _resume.dialogs, 'list_dialogs',
        Mock(return_value=[row]),
    )
    monkeypatch.setattr(
        _resume.WktLookup, 'roots',
        Mock(return_value={str(missing)}),
    )
    target: ResumeTarget = _resume.resume_target(name='Feature')
    assert target['cwd'] == str(tmp_path)
    assert str(missing) in target['warnings'][0]
    row['cwd'] = str(missing)
    with pytest.raises(ValueError, match='Use --cwd'):
        _resume.resume_target('Feature')


def test_dry_run_previews_without_starting_process(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    '''
    A name lookup can be reviewed before launching a harness.

    - Supply a fixed target and run the CLI in dry-run mode.

    - The printed JSON must contain its cwd and argv, while no child
      process is created.

    '''
    target: ResumeTarget = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'codex',
        'cwd': str(tmp_path),
        'saved_cwd': str(tmp_path),
        'argv': [
            'codex',
            'resume',
            'id',
        ],
    }
    resolver: Mock = Mock(return_value=target)
    monkeypatch.setattr('aiskillz.cli.resume_target', resolver)
    launch: Mock = Mock()
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    assert resume_main([
        'Feature',
        '--dry-run',
    ]) == 0
    assert json.loads(capsys.readouterr().out) == target
    assert resolver.call_args.kwargs['repo'] == '.'
    assert resolver.call_args.kwargs['all_repos'] is False
    assert resume_main([
        'Feature',
        '-a',
        '--dry-run',
    ]) == 0
    assert json.loads(capsys.readouterr().out) == target
    assert resolver.call_args.kwargs['all_repos'] is True
    launch.assert_not_called()


def test_resume_launches_exact_argv_and_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    '''
    A named dialog must spawn only its selected harness process.

    - Mock the executable lookup and child runner.

    - The CLI passes a list of arguments without shell interpolation
      and returns the harness exit status to the caller.

    '''
    target: ResumeTarget = {
        'name': 'Feature',
        'id': 'id',
        'harness': 'claude',
        'cwd': str(tmp_path),
        'saved_cwd': str(tmp_path),
        'argv': [
            'claude',
            '--resume',
            'id',
        ],
    }
    monkeypatch.setattr(
        'aiskillz.cli.resume_target',
        lambda *args, **kwargs: target,
    )
    monkeypatch.setattr(
        'aiskillz.cli.shutil.which', lambda name: '/bin/claude',
    )
    launch: Mock = Mock(return_value=SimpleNamespace(returncode=7))
    monkeypatch.setattr('aiskillz.cli.subprocess.run', launch)
    assert resume_main(['Feature']) == 7
    launch.assert_called_once_with(
        [
            'claude',
            '--resume',
            'id',
        ],
        cwd=str(tmp_path),
        check=False,
    )


@pytest.mark.parametrize(
    'record',
    [
        {
            'name': 'Broken metadata',
            'id': '-not-a-dialog',
            'harness': 'codex',
            'cwd': '/unused',
        },
        {
            'name': 'Broken metadata',
            'id': 'saved-dialog',
            'harness': 'claude',
            'cwd': '',
        },
    ],
)
def test_resume_errors_identify_rejected_dialog(
    record: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    '''
    Generic resume errors hid the record a person needed to repair.

    - Supply an option-shaped ID and a dialog with no saved
      directory.
    - Both fail before probing or launching.
    - The public CLI diagnostic must include the saved name, harness
      and opaque ID, so users can distinguish malformed metadata from
      a worktree override problem.

    '''
    listing: Mock = Mock(return_value=[record])
    monkeypatch.setattr(_resume.dialogs, 'list_dialogs', listing)
    process: Mock = Mock()
    monkeypatch.setattr(_resume.subprocess, 'run', process)

    with pytest.raises(SystemExit) as caught:
        resume_main([
            'Broken metadata',
            '--dry-run',
        ])

    assert caught.value.code == 1
    diagnostic: str = capsys.readouterr().err
    assert repr(record['name']) in diagnostic
    assert repr(record['harness']) in diagnostic
    assert repr(record['id']) in diagnostic
    process.assert_not_called()
