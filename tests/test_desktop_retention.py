"""Windows version rotation with disposable directories, never the registered workspace."""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'desktop/scripts'))
import retain_windows_builds as retention
sys.path.pop(0)


@pytest.fixture
def packages(tmp_path):
    base = tmp_path / 'desktop/artifacts/windows/dev-local'
    active = tmp_path / 'config/windows_dev.json'
    active.parent.mkdir()
    pins = {}
    folders = {}
    for n in (33, 73, 74, 75, 76):
        folder = base / f'oss-01.5.6-live-r{n}'
        folder.mkdir(parents=True)
        exe = folder / retention.EXE
        exe.write_bytes(f'fixture-{n}'.encode())
        pins[n] = json.dumps(dict(profile='DEV_LOCAL',desktop_path=exe.relative_to(tmp_path).as_posix(),
                                  desktop_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())).encode()
        folders[n] = folder
    for n in (74, 75, 76):
        (folders[n] / 'previous-windows-dev.json').write_bytes(pins[n-1])
    active.write_bytes(pins[75])
    candidate = base / 'candidate-windows-dev.json'
    candidate.write_bytes(pins[33])
    (folders[33] / 'candidate-windows-dev.json').write_bytes(pins[33])
    for n in (73, 74, 75, 76):
        (folders[n] / 'QR-NOTICE.txt').write_text('Fixture license')
        (folders[n] / 'VALHALLA-COPYING.txt').write_text('Fixture license')
    return active, candidate, folders, pins


def test_old_candidate_and_with_notices_are_retired_only_on_apply(tmp_path,packages):
    active, candidate, folders, pins = packages
    expected = {folders[n].name for n in (33,73)}
    assert set(retention.collect(tmp_path)) == expected
    assert candidate.read_bytes()==pins[33] and all(f.is_dir() for f in folders.values())
    assert set(retention.collect(tmp_path,apply=True))==expected
    assert not candidate.exists()
    assert [n for n,f in folders.items() if f.exists()]==[74,75,76]
    assert retention.collect(tmp_path,apply=True)==[]
    active.write_bytes(pins[76])
    assert retention.collect(tmp_path,apply=True)==[folders[74].name]
    assert [n for n,f in folders.items() if f.exists()]==[75,76]


def test_new_candidate_unknown_content_and_fallback_are_preserved(tmp_path,packages):
    _, candidate, folders, pins = packages
    candidate.write_bytes(pins[76])
    (folders[73]/'notes.md').write_text('unmanaged')
    assert retention.collect(tmp_path,apply=True)==[folders[33].name]
    assert candidate.read_bytes()==pins[76] and (folders[73]/'notes.md').is_file()
    assert all(folders[i].exists() for i in (74,75,76))


@pytest.mark.parametrize('broken',[74,75])
def test_invalid_pin_aborts_before_cleaning(tmp_path,packages,broken):
    _,candidate,folders,pins=packages
    (folders[broken]/retention.EXE).write_bytes(b'corrupt')
    with pytest.raises(ValueError):
        retention.collect(tmp_path,apply=True)
    assert candidate.read_bytes()==pins[33] and all(f.is_dir() for f in folders.values())


def test_busy_image_is_not_reported_as_removed(tmp_path,packages,monkeypatch):
    _,_,folders,_=packages
    unlink=Path.unlink
    def locked(path,*args,**kwargs):
        if path==folders[73]/retention.EXE:
            raise PermissionError('running')
        return unlink(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',locked)
    assert folders[73].name not in retention.collect(tmp_path,apply=True)
    assert (folders[73]/retention.EXE).exists()
    assert (folders[73]/'QR-NOTICE.txt').exists()


def test_matching_normal_window_triggers_cleanup_but_candidate_does_not(tmp_path,packages,monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/'scripts'))
    import windows_dev as launcher
    active,candidate,folders,_=packages
    events=[]
    monkeypatch.setattr(launcher,'ROOT',tmp_path)
    monkeypatch.setattr(launcher,'PROFILE',active)
    monkeypatch.setattr(launcher,'existing_dev_window',lambda *args:None)
    monkeypatch.setattr(launcher.workspaces,'base_path',lambda:tmp_path)
    monkeypatch.setattr(launcher.workspaces,'safe_path',lambda path:path)
    monkeypatch.setattr(launcher,'wait_for_window',lambda *a,**k: events.append('visible'))
    monkeypatch.setattr(launcher.subprocess,'Popen',lambda *a,**k:SimpleNamespace(
        pid=123,poll=lambda:0,returncode=0,wait=lambda:0))
    def collect(args,**kwargs):
        assert '--apply' in args and str(folders[75]/retention.EXE) in args
        events.append('cleanup')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(launcher.subprocess,'run',collect)
    launcher.show_window(tmp_path, folders[75]/retention.EXE,safe_start=True)
    assert events==['visible']
    launcher.show_window(tmp_path, folders[75]/retention.EXE,safe_start=True,follow_window=True)
    assert events==['visible','visible','cleanup']
    monkeypatch.setattr(launcher,'PROFILE',candidate)
    launcher.show_window(tmp_path, folders[33]/retention.EXE,safe_start=True,follow_window=True)
    assert events==['visible','visible','cleanup','visible']


def test_real_rotation_command_rechecks_the_selected_version(tmp_path,packages,monkeypatch):
    """Exercise the actual cleanup subprocess without launching a desktop or opening any DB."""
    import shutil
    monkeypatch.syspath_prepend(str(ROOT/'scripts'))
    import windows_dev as launcher

    active, candidate, folders, pins = packages
    target = tmp_path/'desktop/scripts'
    target.mkdir(parents=True)
    shutil.copyfile(Path(retention.__file__),target/'retain_windows_builds.py')
    monkeypatch.setattr(launcher,'ROOT',tmp_path)
    monkeypatch.setattr(launcher,'PROFILE',active)
    launcher.retire_after_launch(folders[74]/retention.EXE)
    assert candidate.exists() and all(f.is_dir() for f in folders.values())
    launcher.retire_after_launch(folders[75]/retention.EXE)
    assert not candidate.exists()
    assert [n for n,f in folders.items() if f.exists()]==[74,75,76]
    active.write_bytes(pins[76])
    launcher.retire_after_launch(folders[76]/retention.EXE)
    assert [n for n,f in folders.items() if f.exists()]==[75,76]
