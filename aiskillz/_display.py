# Copyright (C) 2025-2026 baudco — Tyler Goodlet and contributors.
# Licensed under the GNU Affero General Public License v3.0.
# See LICENSE and LICENSING.md for terms and commercial licensing.

'''
Render table cells consistently for listing and resume selection.

`cli.format_dialog_table()` and `resume_target()` use the same NAME
spelling. Metadata and completion insertions keep the original name.

'''

DIALOG_NAME_WIDTH: int = 36
DIALOG_NAME_ELLIPSIS: str = '…'


def display_text(value: object) -> str:
    '''
    Replace terminal controls and collapse whitespace in one cell.

    '''
    printable: list[str] = []
    char: str
    for char in str(value):
        if char.isprintable():
            printable.append(char)

        else:
            printable.append(' ')

    return ' '.join(''.join(printable).split())


def display_name(name: str) -> str:
    '''
    Normalize a NAME cell before measuring its visible prefix.

    A copied label may match multiple dialogs, including one with a
    literal ellipsis. Only `resume_target()` decides uniqueness.

    '''
    label: str = display_text(value=name)
    if len(label) <= DIALOG_NAME_WIDTH:
        return label

    prefix_width: int = DIALOG_NAME_WIDTH - len(DIALOG_NAME_ELLIPSIS)
    return label[:prefix_width] + DIALOG_NAME_ELLIPSIS
