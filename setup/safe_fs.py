"""Path admission for user-selected roots and their managed contents."""
from pathlib import Path
import stat


class ModError(ValueError):
    pass


def check(value, message):
    if not value:
        raise ModError(message)


def linked(path):
    """Check the leaf itself, including a Windows junction or a dangling link."""
    try:
        info = Path(path).lstat()
    except (FileNotFoundError, NotADirectoryError, ValueError):
        return False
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
    check('..' not in path.parts and (root is None or path.is_relative_to(root)), message)
    for item in (path, *path.parents):
        check(not linked(item), message)
        if item == root:
            break
    return path


def selected_path(path):
    """Accept a selected file or folder through an aliased parent, checking its leaf."""
    path = Path(path).absolute()
    check('..' not in path.parts, 'Refusing redirected path: ' + str(path))
    parent = trusted_root(path.parent)
    return ordinary_path(parent / path.name, root=parent)
