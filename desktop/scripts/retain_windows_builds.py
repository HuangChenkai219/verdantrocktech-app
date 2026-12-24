"""Collect superseded DEV_LOCAL packages after a build or a verified normal launch.

Only the active and previous, independently pinned builds are required. A newer
candidate is never considered obsolete. Unfamiliar packages remain untouched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat

EXE = 'verdantrock-desktop.exe'
VERSION = re.compile(r'oss-01\.5\.6-live-r([1-9][0-9]*)')
FILES = {EXE, 'previous-windows-dev.json', 'candidate-windows-dev.json', 'windows-dev.previous.json',
         'QR-NOTICE.txt', 'VALHALLA-COPYING.txt'}


def checked(root, path):
    if not path.is_relative_to(root) or path == root or path.resolve() != path:
        raise ValueError('unsafe package path')
    for parent in (path, *path.parents):
        if parent == root:
            break
        info = parent.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 1024:
            raise ValueError('unexpected link')
    return path


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def collect(root, apply=False, *, launched_exe=None):
    root = root.resolve()
    base = checked(root, root/'desktop/artifacts/windows/dev-local')
    pins = {}

    def load(path):
        checked(root,path)
        raw = path.read_bytes()
        pins[path] = raw
        entry = json.loads(raw)
        exe = checked(root, root/entry['desktop_path'])
        if (entry['profile'] != 'DEV_LOCAL' or exe.parent.parent != base or
                not VERSION.fullmatch(exe.parent.name) or exe.name != EXE or
                not exe.is_file() or digest(exe) != entry['desktop_sha256']):
            raise ValueError('invalid version pin')
        return exe.parent

    active = load(root/'config/windows_dev.json')
    if launched_exe is not None and Path(launched_exe) != active/EXE:
        raise ValueError('launched package is not the active build')
    previous = load(active/'previous-windows-dev.json')
    if active == previous:
        raise ValueError('missing distinct fallback')
    keep = {active, previous}
    candidate = base/'candidate-windows-dev.json'
    # A preview marker must not permanently pin an obsolete third build.
    # Versions ahead of the current build are still protected by the version check.
    preview = load(candidate) if candidate.exists() else None
    current = int(VERSION.fullmatch(active.name)[1])
    removed = []
    for folder in list(base.iterdir()):
        match = VERSION.fullmatch(folder.name)
        if not match or int(match[1]) >= current or folder in keep:
            continue
        checked(root, folder)
        if not folder.is_dir():
            continue
        files = list(folder.iterdir())
        if EXE not in {file.name for file in files} or not all(
            f.name in FILES and checked(root,f).is_file() and f.stat().st_nlink == 1 for f in files
        ):
            continue
        if folder == preview and candidate.stat().st_nlink != 1:
            continue
        if apply:
            if candidate.exists() != (candidate in pins) or any(
                    checked(root,p).read_bytes()!=value for p,value in pins.items()):
                raise ValueError('package selection changed')
            if folder == preview:
                # Never leave a pin pointing at an EXE that no longer exists.
                checked(root,candidate).unlink()
                del pins[candidate]
            # Windows denies removal of a running image. Leave metadata intact on failure.
            try:
                checked(root,folder/EXE).unlink()
            except PermissionError:
                continue
            for f in files:
                if f.name != EXE:
                    checked(root,f).unlink()
            folder.rmdir()
        removed.append(folder.name)
    return removed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--launched-exe',type=Path)
    args = parser.parse_args()
    try:
        for name in collect(Path(__file__).resolve().parents[2],args.apply,launched_exe=args.launched_exe):
            print('Retired' if args.apply else 'Obsolete',name)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f'Windows package retention skipped: {type(error).__name__}') from None
