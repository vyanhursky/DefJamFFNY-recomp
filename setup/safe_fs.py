"""Path admission for user-selected roots and their managed contents."""
import os
from pathlib import Path
import stat


class ModError(ValueError):
    pass


def linked(path):
    """Check the leaf itself, including a Windows junction or a dangling link."""
    try:
        info = Path(path).lstat()
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return False
    return redirected(info)


def redirected(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, 'st_reparse_tag', 0) == getattr(
        stat, 'IO_REPARSE_TAG_MOUNT_POINT', -1)


def trusted_root(path):
    """Resolve a user-selected root before admitting paths inside it."""
    return Path(path).resolve()


def ordinary_path(path, *, root=None):
    """Reject traversals and redirects through a managed path.

    A supplied root has already been canonicalized. Start checking at that
    boundary, including the root itself. With no boundary, inspect all parents.
    These checks describe the current tree and do not lock out concurrent renames.
    """
    path = Path(path).absolute()
    message = 'Refusing redirected path: ' + str(path)
    if '..' in path.parts or (root is not None and not path.is_relative_to(root)):
        raise ModError(message)
    for item in (path, *path.parents):
        if linked(item):
            raise ModError(message)
        if item == root:
            break
    return path


def selected_path(path):
    """Accept a selected file or folder through an aliased parent, checking its leaf."""
    path = Path(path).absolute()
    if '..' in path.parts:
        raise ModError('Refusing redirected path: ' + str(path))
    parent = trusted_root(path.parent)
    return ordinary_path(parent / path.name, root=parent)


def ordinary_files(path):
    """Walk a checked root, admitting each child before reading or descending."""
    pending = [ordinary_path(path)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if redirected(info):
                    raise ModError('Refusing redirected path: ' + entry.path)
                if stat.S_ISDIR(info.st_mode):
                    pending.append(entry.path)
                elif stat.S_ISREG(info.st_mode):
                    yield Path(entry.path), info
                else:
                    raise ModError('Refusing non-file path: ' + entry.path)
