"""Open the persistent, synthetic-only Windows development workspace."""
import argparse
import ctypes
from ctypes import wintypes
from functools import partial
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import d4_workspaces as workspaces
from d22_windows import DesktopWindowError, WORKSPACE_ID as D22_WORKSPACE_ID, current_integrity_rid, wait_for_window


EXE = ROOT / 'desktop/src-tauri/target/debug/verdantrock-desktop.exe'
DEV_LOCAL_PACKAGE = 'desktop/artifacts/windows/dev-local/verdantrock-desktop.exe'
# The local preview uses the same launcher and all normal artifact / host checks.
# Both __main__ and the scheduler's import must resolve the same manifest.
PROFILE = (ROOT / 'desktop/artifacts/windows/dev-local/candidate-windows-dev.json'
           if os.environ.get('VERDANTROCK_DEV_CANDIDATE') == '1'
           else ROOT / 'config/windows_dev.json')
MAIN_WINDOW = '绿磐科技 · D5 隔离开发工作区'
LOCAL_FLAGS = {'crm_writes', 'material_writes', 'review_writes', 'export_writes'}
FOREIGN_MARKERS = {'owner-host.json', 'owner-bound', 'owner-session.dpapi', 'owner-csv'}
LOCAL_MARKER = 'windows-dev-profile.json'


class LaunchError(RuntimeError):
    """A fixed diagnostic safe for console output and the local launch log."""


def artifact_path(profile):
    path = profile.get('desktop_path')
    if path is None:
        return EXE
    versioned = isinstance(path, str) and re.fullmatch(
        r'desktop/artifacts/windows/dev-local/(?:oss-01\.5\.2\.[1-9][0-9]*|oss-01\.5\.3(?:-live)?|oss-01\.5\.4|oss-01\.5\.5(?:-live(?:-r[1-9][0-9]*)?)?|oss-01\.5\.6-live-r[1-9][0-9]*|project-consolidation-01)/verdantrock-desktop\.exe', path)
    if path != DEV_LOCAL_PACKAGE and not versioned:
        raise LaunchError('development_exe_path_invalid')
    return ROOT / path


def check_artifact():
    if os.name != 'nt' or sys.version_info < (3, 12):
        raise LaunchError('windows_python_3_12_required')
    python=Path(sys.executable).resolve()
    regular_python=(ROOT/'.venv/Scripts/python.exe').resolve()
    login_launch=(python==(ROOT/'.venv/Scripts/pythonw.exe').resolve()
                  and Path(sys.argv[0]).resolve()==(ROOT/'scripts/windows_dev.py').resolve()
                  and sys.argv[1:]==['--normal'])
    if python!=regular_python and not login_launch:
        raise LaunchError('project_python_environment_required')
    profile = workspaces.read_json(PROFILE)
    if profile.get('profile') != 'DEV_LOCAL':
        raise LaunchError('invalid_windows_development_profile')
    target = workspaces.safe_path(artifact_path(profile))
    if not target.is_file():
        raise LaunchError('development_exe_missing')
    with target.open('rb') as executable:
        if hashlib.file_digest(executable, 'sha256').hexdigest() != profile.get('desktop_sha256'):
            raise LaunchError('development_exe_digest_mismatch')
    return profile


def validate_local(directory):
    if directory.name == 'd1_3_' + D22_WORKSPACE_ID:
        raise LaunchError('workspace_is_not_dev_local')
    manifest = workspaces.validate_workspace(directory, databases=False)
    config = workspaces.read_json(directory / 'desktop-connection.json')
    marker = workspaces.read_json(directory / LOCAL_MARKER)
    expected = {key: key in LOCAL_FLAGS for key in workspaces.FLAGS}
    if (marker != {'profile': 'DEV_LOCAL', 'workspace_id': directory.name[5:]}
            or any(manifest.get(key) is not enabled or config.get(key, False) is not enabled
            for key, enabled in expected.items())
            or any(key.endswith('_mode') for key in manifest)
            or any((directory / name).exists() for name in FOREIGN_MARKERS)):
        raise LaunchError('workspace_is_not_dev_local')
    return config


def local_workspace(*, create=True):
    pointer = workspaces.base_path() / 'windows-dev-local.json'
    if not pointer.exists():
        if not create:
            raise LaunchError('dev_local_registered_workspace_required')
        from d1_3_desktop import prepare

        directory = prepare(crm_writes=True, material_writes=True,
                            fresh_business=True, fresh_osm=True)
        identity = directory.name.removeprefix('d1_3_')
        state = {'profile': 'DEV_LOCAL', 'workspace_id': identity}
        workspaces.atomic_json(directory / LOCAL_MARKER, state)
        validate_local(directory)
        workspaces.adopt(identity, 'DEV_LOCAL · synthetic only', str(uuid4()))
        workspaces.atomic_json(pointer, state)
        return directory
    state = workspaces.read_json(pointer)
    if state.get('profile') != 'DEV_LOCAL':
        raise LaunchError('invalid_dev_local_workspace_pointer')
    directory = workspaces.workspace_path(state.get('workspace_id'))
    validate_local(directory)
    return directory


def get_local_api(port, path, *, token=None):
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        headers = {'Authorization': 'Bearer ' + token} if token else {}
        connection.request('GET', path, headers=headers)
        response = connection.getresponse()
        payload = response.read(65537)
        if response.status != 200 or len(payload) > 65536:
            raise LaunchError('api_health_or_session_rejected')
        return json.loads(payload)
    finally:
        connection.close()


def verify_api(directory, profile):
    import psutil
    from verdantrock_leads.worker.process_ownership import has_ancestor

    config = validate_local(directory)
    run = workspaces.read_run(directory)
    if not run or run.get('state') != 'running' or not workspaces.process_owned(run, directory):
        raise LaunchError('api_supervisor_not_owned')
    api_pid = run['children']['api']
    if (not has_ancestor(psutil.Process(api_pid), run['pid'], run['create_time'])
            or not workspaces.child_listening(SimpleNamespace(pid=api_pid), config['port'])):
        raise LaunchError('api_listener_not_owned')
    health = get_local_api(config['port'], '/v1/health')
    data = health.get('data', {})
    if (health.get('api_version') != profile['api_version']
            or any(data.get(key) != profile[key] for key in ('api_version', 'lead_contract', 'worker_contract'))
            or data.get('mode') != 'development' or data.get('status') != 'ok'
            or data.get('production_auth_configured') is not False or data.get('real_network_enabled') is not False):
        raise LaunchError('desktop_api_contract_mismatch')
    session = get_local_api(config['port'], '/v1/session', token=config['token'])
    expected = workspaces.read_json(directory / 'd14b-employees.json')['admin']
    if (session.get('api_version') != profile['api_version']
            or session.get('data', {}).get('employee_id') != expected
            or session.get('data', {}).get('role') != 'admin'):
        raise LaunchError('dev_local_session_mismatch')
    return run['run_id']


def main_window_open(pid):
    user32 = ctypes.WinDLL('user32', use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    found = False

    @callback
    def inspect(hwnd, _):
        nonlocal found
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, len(title))
            found = title.value == MAIN_WINDOW
        return not found

    user32.EnumWindows(inspect, 0)
    return found


def existing_dev_window(directory, executable=EXE):
    import psutil

    config = str(directory / 'desktop-connection.json')
    existing = []
    for process in psutil.process_iter(['exe']):
        try:
            exe = process.info['exe']
            if (exe and Path(exe) == executable and process.environ().get('VERDANTROCK_D13_CONFIG') == config
                    and main_window_open(process.pid)):
                existing.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if len(existing) > 1:
        raise LaunchError('multiple_dev_local_windows')
    return existing[0] if existing else None


def retire_after_launch(executable):
    """The last build may have run before promotion. Rotate again once the new window is visible."""
    if (PROFILE != ROOT/'config/windows_dev.json'
            or Path(executable).parent.parent != ROOT/'desktop/artifacts/windows/dev-local'):
        return
    try:
        cleanup = ROOT/'desktop/scripts/retain_windows_builds.py'
        result = subprocess.run([sys.executable, '-I', '-B', str(cleanup), '--apply',
                                 '--launched-exe', str(executable)], creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode == 0:
            return
    except OSError:
        pass
    print('Windows package retention deferred. Check active and rollback builds.',file=sys.stderr)


def show_window(directory, executable=EXE, *, safe_start=False, rights_enabled=True, follow_window=False):
    process = existing_dev_window(directory, executable)
    if process:
        if safe_start:
            raise LaunchError('dev_local_safe_start_window_already_open')
        window = SimpleNamespace(pid=process.pid, poll=lambda: None if process.is_running() else 0)
        wait_for_window(window, expected_title=MAIN_WINDOW)
        return process.pid
    environment = dict(os.environ)
    for name in ('VERDANTROCK_DEV_ROOT', 'VERDANTROCK_DEV_ROLE', 'VERDANTROCK_ACRA_RIGHTS_ROOT',
                 'WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'WEBVIEW2_BROWSER_EXECUTABLE_FOLDER'):
        environment.pop(name, None)
    environment.update(
        VERDANTROCK_D13_CONFIG=str(directory / 'desktop-connection.json'),
        WEBVIEW2_USER_DATA_FOLDER=str(workspaces.safe_path(
            workspaces.base_path() / (('dev-local-safe-webview-' if safe_start else 'dev-local-webview-')
                                      + directory.name[5:]))),
    )
    if safe_start and rights_enabled:
        environment['VERDANTROCK_ACRA_RIGHTS_ROOT'] = str(ROOT)
    child = subprocess.Popen([str(executable)], cwd=ROOT / 'desktop', env=environment,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    wait_for_window(child, expected_title=MAIN_WINDOW)
    if follow_window:
        retire_after_launch(executable)
        while child.poll() is None and main_window_open(child.pid):
            time.sleep(.25)
        if child.returncode not in (None, 0):
            raise LaunchError('dev_local_desktop_failed')
    elif safe_start and child.wait() != 0:
        raise LaunchError('dev_local_safe_start_desktop_failed')
    return child.pid


def start_owner_workspace(directory, owner):
    # D22 signs the bytes of d4_workspaces.py. Compose only the launcher-local
    # session supplier here and retain the manager's validation and process control.
    def refresh_owner(path, role):
        if path != directory or role != 'admin':
            raise LaunchError('dev_local_owner_workspace_mismatch')
        return owner.session(validate_local(path))

    fixture_login = workspaces.refresh_session
    try:
        workspaces.refresh_session = refresh_owner
        return workspaces.start(directory.name[5:], 'admin', str(uuid4()))
    finally:
        workspaces.refresh_session = fixture_login


def window_launch(directory, executable, connection, *, normal):
    """Keep the bound window alive when only its local API needs a restart."""
    window = existing_dev_window(directory, executable)
    if not window:
        return partial(show_window, directory, executable, safe_start=True, follow_window=normal)
    if (not normal or not workspaces.port_available(connection['port'])
            or window.environ().get('VERDANTROCK_ACRA_RIGHTS_ROOT') != str(ROOT)):
        raise LaunchError('dev_local_safe_start_window_already_open')

    def attach():
        current = existing_dev_window(directory, executable)
        if current != window:
            raise LaunchError('dev_local_window_changed')
        retire_after_launch(executable)
        return current.pid
    return attach


def require_current_host(connection, health):
    if health.get('desktop_sha256') != check_artifact()['desktop_sha256']:
        raise LaunchError('dev_local_background_version_mismatch')
    task = get_local_api(connection['port'], '/v1/bca-collection', token=connection['token'])['data']
    if task.get('synthetic') is not False or not task.get('state'):
        raise LaunchError('dev_local_collection_unavailable')


def safe_listener(port):
    import psutil

    pids={item.pid for item in psutil.net_connections(kind='tcp')
          if item.status==psutil.CONN_LISTEN and item.laddr==( '127.0.0.1',port)}
    if len(pids)!=1 or None in pids:raise ValueError('acra_readiness_listener_unverified')
    process=psutil.Process(pids.pop())
    args=process.cmdline()
    launcher=ROOT/'scripts'/'windows_dev.py'
    script_at=next((index for index,arg in enumerate(args) if arg.endswith('windows_dev.py')
                    and Path(arg).resolve()==launcher),None)
    modes={(): 'SAFE_START', ('--safe-start',): 'SAFE_START', ('--normal',): 'DEV_LOCAL_NORMAL'}
    profile=modes.get(tuple(args[script_at+1:])) if script_at is not None else None
    if profile is None:
        raise ValueError('acra_readiness_listener_unverified')
    return process.pid,process.create_time(),profile


def background_current(directory, connection, health):
    # A bound, authenticated normal host can recheck its current background grant
    # without loading the full provider stack a second time in the launcher.
    if health.get('desktop_reopen_check') is True:
        response = get_local_api(connection['port'], '/v1/dev-local/reopen-status',
                                 token=connection['token'])['data']
        return response.get('eligible') is True and response.get('desktop_sha256') == health.get('desktop_sha256')
    from dev_acra_automation import background_enabled, wide_background_enabled
    return wide_background_enabled(directory,connection) or background_enabled(directory,connection)


def reopen_acra_background(executable):
    directory=local_workspace(create=False)
    with workspaces.file_lock(directory/'windows-dev-reopen.lock'):
        if existing_dev_window(directory,executable):
            raise LaunchError('dev_local_safe_start_window_already_open')
        connection=validate_local(directory)
        listener=safe_listener(connection['port'])
        health=get_local_api(connection['port'],'/v1/health')['data']
        if (listener[2]!='DEV_LOCAL_NORMAL' or health['startup_profile']!=listener[2]
                or health['worker_state']!='WORKER_DISABLED' or health.get('acra_scheduler_host') is not True
                or listener!=safe_listener(connection['port'])):
            raise LaunchError('acra_background_host_unverified')
        require_current_host(connection, health)
        if not background_current(directory,connection,health) or listener != safe_listener(connection['port']):
            raise LaunchError('acra_background_host_unverified')
        show_window(directory,executable,safe_start=True,follow_window=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--acceptance', choices=('controls', 'evidence', 'inflight'))
    mode.add_argument('--safe-start', action='store_true')
    mode.add_argument('--normal', action='store_true')
    mode.add_argument('--worker-enabled', action='store_true')
    mode.add_argument('--acra-review-ui-fixture', action='store_true')
    args = parser.parse_args()
    if not args.worker_enabled and not args.acceptance:
        from threading import Event

        mode='DEV_LOCAL_NORMAL' if args.normal else 'SAFE_START'
        try:
            profile = check_artifact()
            executable = artifact_path(profile)
            with workspaces.file_lock(workspaces.base_path() / 'windows-dev-launch.lock'):
                from dev_safe_start import serve_safe_start
                from dev_acra_c_review import actual_stores, fixture_stores
                directory = local_workspace(create=False)
                connection = validate_local(directory)
                if args.prepare_only and existing_dev_window(directory, executable):
                    raise LaunchError('dev_local_safe_start_window_already_open')
                launch = None if args.prepare_only else window_launch(directory, executable, connection,
                                                                       normal=args.normal)
                if launch and args.acra_review_ui_fixture:
                    launch = partial(launch, rights_enabled=False)
                scheduler_ready=Event() if launch and args.normal else None
                if scheduler_ready is not None:
                    from dev_acra_automation import window_scheduler
                    launch=partial(window_scheduler,directory,connection,launch,ready=scheduler_ready,
                                   desktop_sha256=profile.get('desktop_sha256'))
                stores = fixture_stores() if args.acra_review_ui_fixture else actual_stores(directory, connection)
                serve_safe_start(directory, connection, launch, candidate_stores=stores,
                                 acra_scheduler_ready=scheduler_ready,operational=args.normal,
                                 desktop_sha256=profile.get('desktop_sha256'))
            return 0
        except KeyboardInterrupt:
            return 0
        except (LaunchError, workspaces.WorkspaceError, DesktopWindowError) as error:
            if (isinstance(error,workspaces.WorkspaceError) and str(error)=='workspace_busy'
                    and args.normal and not args.prepare_only):
                try:
                    reopen_acra_background(artifact_path(check_artifact()))
                    return 0
                except (OSError,RuntimeError,ValueError) as retry:
                    error=retry
            print(f'{mode} stopped: {error}', file=sys.stderr)
            return 2
        except (OSError, ValueError):
            print(f'{mode} stopped: local_api_or_workspace_unavailable', file=sys.stderr)
            return 2
    if args.acceptance:
        launch_window = partial(show_window, executable=artifact_path(check_artifact()))
        if args.acceptance=='inflight':
            from d2652_acceptance import launch
            launch(launch_window,get_local_api)
            return 0
        from d2651_acceptance import launch
        launch(args.acceptance, launch_window, get_local_api)
        return 0
    base = workspaces.base_path()
    base.mkdir(parents=True, exist_ok=True)
    log_path = base / 'windows-dev-launch.json'
    with workspaces.file_lock(base / 'windows-dev-launch.lock'):
        result = {'profile': 'DEV_LOCAL', 'started_at': workspaces.now()}
        stage = 'environment'
        try:
            print('DEV_LOCAL | Preparing the local development workspace...', flush=True)
            profile = check_artifact()
            executable = artifact_path(profile)
            result['launcher_integrity_rid'] = current_integrity_rid()
            stage = 'workspace'
            directory = local_workspace()
            result['workspace_id'] = directory.name[5:]
            stage = 'windows_local_owner'
            from dev_local_owner import DevLocalOwner

            owner = DevLocalOwner(directory)
            enrolled = owner.enrolled()
            if not owner.reusable(validate_local(directory)) and existing_dev_window(directory, executable):
                raise LaunchError('dev_local_owner_close_window_and_reopen')
            run = workspaces.read_run(directory)
            if not enrolled and run and workspaces.process_owned(run, directory):
                workspaces.stop(directory.name[5:], str(uuid4()))
            stage = 'synthetic_collection_profile'
            from d24_environment import prepare
            prepare(directory, renew_offline=True)
            connection = validate_local(directory)
            if connection.get('synthetic_collection_writes') is not True:
                workspaces.atomic_json(directory / 'desktop-connection.json', connection | {'synthetic_collection_writes': True})
            stage = 'api_start_or_reuse'
            start_owner_workspace(directory, owner)
            stage = 'api_verification'
            result['api_run_id'] = verify_api(directory, profile)
            result['dev_local_owner'] = 'recognized' if enrolled else 'initialized'
            config = validate_local(directory)
            catalog = get_local_api(config['port'], '/v1/collection-control/catalog', token=config['token'])['data']
            if catalog.get('execution_mode') != 'synthetic_only' or catalog.get('real_network_enabled') is not False:
                raise LaunchError('dev_local_collection_unavailable')
            if not args.prepare_only:
                stage = 'desktop_window'
                print('DEV_LOCAL | API and local session verified. Opening the desktop...', flush=True)
                result['desktop_pid'] = show_window(directory, executable)
                verify_api(directory, profile)
            result['outcome'] = 'ready'
        except Exception as error:
            # Configuration, credentials and raw HTTP responses never enter the launch log.
            known_errors = (LaunchError, workspaces.WorkspaceError, DesktopWindowError)
            detail = str(error) if isinstance(error, known_errors) else type(error).__name__
            result.update(outcome='failed', stage=stage, error=detail)
        workspaces.atomic_json(log_path, result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result['outcome'] == 'ready' else 2


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except workspaces.WorkspaceError as error:
        raise SystemExit(str(error)) from None
