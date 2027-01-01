# Copyright (C) 2025-2026 baudco — Tyler Goodlet and contributors.
# Licensed under the GNU Affero General Public License v3.0.
# See LICENSE and LICENSING.md for terms and commercial licensing.

'''
Offline readers for harness-owned session metadata.

'''

from contextlib import closing
import json
import math
from os import stat_result
from typing import BinaryIO
from pathlib import Path
import re
import sqlite3


# SQLite readers wait briefly for an index writer, never for a model
# turn.
_SQLITE_BUSY_TIMEOUT_SECONDS: int = 2
_MILLISECONDS_PER_SECOND: int = 1000
# Only the untitled-dialog fallback uses prompt text, bounded for
# display.
_CLAUDE_PROMPT_FALLBACK_LENGTH: int = 120


def codex_sessions(
    home: Path,
    cwd: str|None,
    all_sources: bool = False,
    include_archived: bool = False,
) -> list[dict]:
    '''
    Read Codex saved-dialog metadata from its local SQLite index.

    - Isolate the private `state_5.sqlite`/threads schema in this
      reader.
    - Prefer a saved name; older schemas fall back to title.
    - Filter exact saved cwd, source and archive state in SQL.
    - `include_archived` supports explicit historical WKT recording.
    - Use a read-only connection with a bounded busy timeout; close
      it before returning. Missing/unsupported indexes raise visibly.

    '''
    database: Path = home / 'state_5.sqlite'
    if not database.is_file():
        raise ValueError(
            f'Codex session index not found: {database}',
        )
    connection: sqlite3.Connection
    with closing(
        sqlite3.connect(
            database.as_uri() + '?mode=ro',
            uri=True,
            timeout=_SQLITE_BUSY_TIMEOUT_SECONDS,
        )
    ) as connection:
        connection.row_factory = sqlite3.Row
        row: sqlite3.Row
        columns: set[str] = {
            row['name']
            for row in connection.execute(
                'PRAGMA table_info(threads)',
            )
        }
        required: set[str] = {
            'id',
            'cwd',
            'title',
            'source',
            'updated_at',
            'archived',
        }
        if not required.issubset(columns):
            missing: list[str] = sorted(required - columns)
            database_text: str = str(database)
            raise ValueError(
                f'Unsupported Codex threads schema: '
                f'database={database_text!r}, missing={missing!r}'
            )
        name: str = "COALESCE(NULLIF(title, ''), '(untitled)')"
        if 'name' in columns:
            name = (
                "COALESCE(NULLIF(name, ''), NULLIF(title, ''), "
                "'(untitled)')"
            )
        query: str = (
            f'SELECT id, {name} AS name, cwd, source, updated_at, '
            f'archived '
            f'FROM threads WHERE 1 = 1'
        )
        if not include_archived:
            query += ' AND archived = 0'
        parameters: list[str] = []
        if cwd is not None:
            query += ' AND cwd = ?'
            parameters.append(cwd)
        if not all_sources:
            query += " AND source IN ('cli', 'vscode')"
        query += ' ORDER BY updated_at DESC, id DESC'
        row: sqlite3.Row
        return [
            {
                'harness': 'codex',
                **dict(row),
                'archived': bool(row['archived']),
            }
            for row in connection.execute(query, parameters)
        ]


def opencode_sessions(
    home: Path,
    cwd: str|None,
    all_sources: bool = False,
    include_archived: bool = False,
) -> list[dict]:
    '''
    Read OpenCode dialogs from SQLite or its older JSON layout.

    - Keep the newest `session` row per ID across `opencode.db` and
      `opencode-stable.db`. The latter wins equal timestamps.

    - Require finite numeric `session.time_updated` values before
      comparing or filtering SQLite rows. Raise `ValueError` rather
      than guessing which copy is current. `preview_wkt_relations()`
      reports this store failure and continues with other harnesses.

    - Use `storage/session` JSON only when neither database exists.

    - Filter exact saved cwd, child sources and archive state in both
      formats. `include_archived` widens manual WKT recording.

    - Convert millisecond timestamps to seconds for the public API.

    - Skip malformed legacy records; database and file-read errors
      propagate rather than pretending a store is empty.

    - All connections are read only and bounded by the busy timeout.

    '''
    latest: dict[str, sqlite3.Row] = {}
    p: Path
    databases: list[Path] = [
        p
        for p in (
            home / 'opencode.db',
            home / 'opencode-stable.db',
        )
        if p.is_file()
    ]
    database: Path
    for database in databases:
        connection: sqlite3.Connection
        with closing(
            sqlite3.connect(
                database.as_uri() + '?mode=ro',
                uri=True,
                timeout=_SQLITE_BUSY_TIMEOUT_SECONDS,
            )
        ) as connection:
            connection.row_factory = sqlite3.Row
            query: str = (
                'SELECT id, title, directory, time_updated, '
                'time_archived, parent_id FROM session'
            )
            row: sqlite3.Row
            for row in connection.execute(query):
                session_id: str = row['id']
                updated_ms: object = row['time_updated']
                if (
                    not isinstance(updated_ms, (
                        int,
                        float,
                    ))
                    or
                    not math.isfinite(updated_ms)
                ):
                    database_text: str = str(database)
                    raise ValueError(
                        f'Invalid OpenCode session.time_updated: '
                        f'{updated_ms!r}; expected finite '
                        f'milliseconds, database={database_text!r}, '
                        f'id={session_id!r}'
                    )

                # Filtering either database first can resurrect an
                # old copy when the newer row is no longer eligible.
                previous: sqlite3.Row|None = latest.get(session_id)
                if (
                    previous is None
                    or
                    updated_ms >= previous['time_updated']
                ):
                    latest[session_id] = row

    dialogs: dict[str, dict[str, str|float|bool]] = {}
    row: sqlite3.Row
    for row in latest.values():
        archived: bool = row['time_archived'] is not None
        if (
            not include_archived
            and
            archived
        ):
            continue

        if (
            cwd is not None
            and
            row['directory'] != cwd
        ):
            continue

        if (
            not all_sources
            and
            row['parent_id'] is not None
        ):
            continue

        title: object = row['title']
        if (
            not isinstance(title, str)
            or
            not title
        ):
            title = '(untitled)'

        dialogs[row['id']] = {
            'harness': 'opencode',
            'id': row['id'],
            'name': title,
            'cwd': row['directory'],
            'source': 'opencode',
            'updated_at': (
                row['time_updated'] / _MILLISECONDS_PER_SECOND
            ),
            'archived': archived,
        }

    if not databases:
        path: Path
        for path in (home / 'storage/session').glob('*/*.json'):
            try:
                entry: object = json.loads(
                    path.read_text(encoding='utf-8'),
                )

            except (
                json.JSONDecodeError,
                UnicodeDecodeError,
            ):
                continue

            if not isinstance(entry, dict):
                continue

            dialog_id: object = entry.get('id')
            directory: object = entry.get('directory')
            timing: object = entry.get('time', {})
            if (
                not isinstance(dialog_id, str)
                or
                not dialog_id
                or
                not isinstance(directory, str)
                or
                not directory
                or
                not isinstance(timing, dict)
            ):
                continue

            updated: object = timing.get('updated', 0)
            if (
                not isinstance(updated, (
                    int,
                    float,
                ))
                or
                isinstance(updated, bool)
            ):
                continue

            if (
                cwd is not None
                and
                directory != cwd
            ):
                continue

            if (
                not all_sources
                and
                entry.get('parentID')
            ):
                continue

            if (
                not include_archived
                and
                timing.get('archived')
            ):
                continue

            title = entry.get('title')
            if (
                not isinstance(title, str)
                or
                not title
            ):
                title = '(untitled)'

            dialogs[dialog_id] = {
                'harness': 'opencode',
                'id': dialog_id,
                'name': title,
                'cwd': directory,
                'source': 'opencode',
                'updated_at': updated / _MILLISECONDS_PER_SECOND,
                'archived': bool(timing.get('archived')),
            }

    return list(dialogs.values())


def claude_sessions(
    home: Path,
    cwd: str|None,
    all_sources: bool = False,
    include_archived: bool = False,
) -> list[dict]:
    '''
    Read Claude dialog names and original cwd from indexes or logs.

    - Restrict folders by encoded cwd when requested, then verify
      each record's actual original directory before returning it.

    - Ignore entries in `sessions-index.json` older than the log.
      A fresh `isSidechain: true` excludes a child even if its
      cached `projectPath` is unusable.

    - Otherwise use a cached title and cwd only with a nonempty
      `projectPath` string and a boolean `isSidechain` if present.
      Fall back to the log when either field is malformed.

    - Prefer custom/AI title, last prompt, summary, then a bounded
      first prompt fallback. Returned metadata does not contain
      transcripts.

    - Decode JSONL one record at a time; skip malformed/non-object
      rows so one corrupt event cannot hide later metadata.

    - Read only top-level project logs. Nested subagent logs and
      dialogs marked as sidechains are not standalone resume IDs.

    - Archive state is unknown in this format. The shared
      archive/source parameters do not broaden Claude's
      standalone-dialog selection.

    '''
    projects: Path = home / 'projects'
    folders: list[Path] = list(projects.glob('*'))
    if cwd is not None:
        folders = [projects / re.sub(r'[^a-zA-Z0-9]', '-', cwd)]

    result: list[dict] = []
    folder: Path
    for folder in folders:
        index: Path = folder / 'sessions-index.json'
        index_text: str = str(index)
        entries: dict[str, dict] = {}
        if index.is_file():
            indexed: object = json.loads(index.read_text())
            if (
                not isinstance(indexed, dict)
                or
                not isinstance(indexed.get('entries'), list)
            ):
                raise ValueError(
                    f'Unsupported Claude sessions index: '
                    f'{index_text!r}'
                )

            item: object
            for item in indexed['entries']:
                if not isinstance(item, dict):
                    continue

                indexed_id: object = item.get('sessionId')
                if (
                    isinstance(indexed_id, str)
                    and
                    indexed_id
                ):
                    entries[indexed_id] = item

        # The nonrecursive glob already excludes the session's
        # subagents directory. Store ancestors can share that name.
        paths: list[Path] = list(folder.glob('*.jsonl'))
        path: Path
        for path in paths:
            stat: stat_result = path.stat()
            entry: dict = entries.get(path.stem, {})
            if (
                entry
                and
                index.stat().st_mtime < stat.st_mtime
            ):
                entry = {}

            # An unusable cached cwd does not make a known child
            # resumable. Its log need not repeat the index flag.
            indexed_sidechain: object = entry.get(
                'isSidechain', False,
            )
            if indexed_sidechain is True:
                continue

            name: str = ''
            owner: str = ''
            did: str = path.stem
            sidechain: bool = False
            project: object = entry.get('projectPath')
            if (
                isinstance(project, str)
                and
                project
                and
                indexed_sidechain is False
            ):
                owner = project
                field: str
                for field in (
                    'customTitle',
                    'aiTitle',
                    'lastPrompt',
                    'summary',
                    'firstPrompt',
                ):
                    title: object = entry.get(field)
                    if (
                        isinstance(title, str)
                        and
                        title
                    ):
                        name = title
                        break

            else:
                custom: str = ''
                summary: str = ''
                prompt: str = ''
                last_prompt: str = ''
                stream: BinaryIO
                with path.open(mode='rb') as stream:
                    line: bytes
                    for line in stream:
                        try:
                            event: object = json.loads(
                                line.decode('utf-8'),
                            )

                        except (
                            json.JSONDecodeError,
                            UnicodeDecodeError,
                        ):
                            # Isolate corrupt or partial log records.
                            continue

                        if not isinstance(event, dict):
                            continue

                        if not owner:
                            directory: object = event.get('cwd')
                            if isinstance(directory, str):
                                owner = directory

                        identity: object = event.get('sessionId')
                        if (
                            isinstance(identity, str)
                            and
                            identity
                        ):
                            did = identity

                        # Only JSON true marks a sidechain. A later
                        # false event cannot undo an earlier marker.
                        if event.get('isSidechain') is True:
                            sidechain = True

                        kind: object = event.get('type')
                        if kind == 'custom-title':
                            title: object = event.get('customTitle')
                            if isinstance(title, str):
                                custom = title

                        elif kind == 'ai-title':
                            title = event.get('aiTitle')
                            if isinstance(title, str):
                                custom = title

                        elif kind == 'last-prompt':
                            title = event.get('lastPrompt')
                            if isinstance(title, str):
                                last_prompt = title

                        elif kind == 'summary':
                            title = event.get('summary')
                            if isinstance(title, str):
                                summary = title

                        elif (
                            kind == 'user'
                            and
                            not prompt
                        ):
                            message: object = event.get('message')
                            content: object = ''
                            if isinstance(message, dict):
                                content = message.get('content', '')

                            if isinstance(content, str):
                                prompt = content[
                                    :_CLAUDE_PROMPT_FALLBACK_LENGTH
                                ]

                name = (
                    custom
                    or last_prompt
                    or summary
                    or prompt
                )

            if (
                cwd is not None
                and
                owner != cwd
            ):
                continue

            if sidechain:
                # Claude subagent logs are not standalone resume IDs.
                continue

            result.append(
                {
                    'harness': 'claude',
                    'id': did,
                    'name': name or '(untitled)',
                    'cwd': owner,
                    'source': 'claude',
                    'updated_at': stat.st_mtime,
                }
            )

    return result
