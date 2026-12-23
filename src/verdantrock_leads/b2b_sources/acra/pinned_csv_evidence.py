"""Retain one bounded file response in the protected pilot workspace."""
import ctypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import UUID

from ...lead_collection.acra_capture_host import checked_path
from ...management.owner_runtime import _DPAPIBlob, _unprotect
from .filtered_transport import DATASET_ID, FilteredDownloadError, MAX_BYTES


SUFFIX = '.acra-response.dpapi'
ENTROPY = b'VerdantRock.Acra.C.Response.v1\x00'


def _protect(data, entropy):
    """Use the same Windows current-user DPAPI boundary as Owner storage."""
    if os.name != 'nt':
        raise ValueError('windows_required')
    from ctypes import wintypes

    Blob = _DPAPIBlob
    source = ctypes.create_string_buffer(data)
    salt = ctypes.create_string_buffer(entropy)
    incoming = Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    extra = Blob(len(entropy), ctypes.cast(salt, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.windll.crypt32.CryptProtectData
    crypt.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.POINTER(Blob),
                      ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.restype = wintypes.BOOL
    if not crypt(ctypes.byref(incoming), None, ctypes.byref(extra), None, None, 1, ctypes.byref(output)):
        raise ValueError('csv_evidence_protect_failed')
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(output.data)


def _protocol_path(protocol_path):
    protocol_path = checked_path(Path(protocol_path))
    if (not protocol_path.is_absolute() or not protocol_path.is_file()
            or protocol_path.resolve(strict=True)!=protocol_path
            or protocol_path.name != 'acra-c-pilot-protocol.sqlite3'):
        raise ValueError('protocol_path_denied')
    return protocol_path


def _directory(protocol_path):
    protocol_path = _protocol_path(protocol_path)
    directory = checked_path(protocol_path.parent / 'acra-c-file-evidence')
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError('evidence_path_denied')
    return directory


def _read_header(stream):
    header = stream.readline(4097)
    if len(header) > 4096 or not header.endswith(b'\n'):
        raise ValueError('csv_evidence_format')
    manifest = json.loads(header)
    deadline = datetime.fromisoformat(manifest['retention_until'])
    if deadline.utcoffset() is None:
        raise ValueError('csv_evidence_format')
    return manifest, header, deadline


def _read_capsule(path, now):
    with checked_path(path).open('rb') as stream:
        manifest, header, deadline = _read_header(stream)
        if deadline <= now:
            raise FilteredDownloadError('csv_evidence_expired')
        sealed = stream.read(MAX_BYTES + 16385)
    if len(sealed) > MAX_BYTES + 16384:
        raise ValueError('csv_evidence_format')
    return manifest, header, sealed


def prune_expired(protocol_path, *, now=None):
    """Authenticate the expiry of known capsules before deleting them."""
    now = now or datetime.now(timezone.utc)
    count = 0
    try:
        directory = _directory(protocol_path)
    except (OSError, ValueError):
        raise CleanupRejected('unsafe_evidence_directory', count) from None
    if not directory.exists():
        return count
    from ...worker.collection_live import standing_datasets

    admitted={DATASET_ID,*(dataset.dataset_id for dataset in standing_datasets())}
    try:
        for path in sorted(directory.iterdir()):
            if not path.name.endswith(SUFFIX):
                continue
            identity = path.name.removesuffix(SUFFIX)
            try:
                if str(UUID(identity)) != identity:
                    continue
            except ValueError:
                continue
            try:
                with checked_path(path).open('rb') as stream:
                    observed = os.fstat(stream.fileno())
                    manifest, header, deadline = _read_header(stream)
                    if manifest['execution_id'] != identity or manifest['dataset_id'] not in admitted:
                        raise ValueError
                    if deadline > now:
                        continue
                    sealed = stream.read(MAX_BYTES + 16385)
                    if len(sealed) > MAX_BYTES + 16384:
                        raise ValueError
                    # DPAPI binds the clear-text deadline to the sealed response.
                    # The disposal check never returns or logs the plaintext.
                    if len(_unprotect(sealed, ENTROPY + header)) != manifest['file_bytes']:
                        raise ValueError
            except (OSError, ValueError, KeyError, TypeError):
                raise CleanupRejected('unverified_capsule', count) from None
            try:
                current = checked_path(path).stat()
                if (current.st_ino,current.st_size,current.st_mtime_ns)!=(
                        observed.st_ino,observed.st_size,observed.st_mtime_ns):
                    raise ValueError
            except ValueError:
                raise CleanupRejected('unverified_capsule', count) from None
            path.unlink()
            count += 1
    except OSError:
        raise CleanupRejected('cleanup_io_error', count) from None
    return count


class CleanupRejected(FilteredDownloadError):
    def __init__(self, reason, count):
        super().__init__('csv_evidence_cleanup_failed')
        self.receipt = dict(removed_count=count, failure=reason, status='blocked')


def maintain_directory(protocol_path, *, execution_id):
    """Run local maintenance for a bound pilot and append a safe audit record."""
    try:
        protocol_path = _protocol_path(protocol_path)
    except (OSError, ValueError):
        raise CleanupRejected('protocol_path_denied', 0) from None
    identity = str(UUID(execution_id))
    started = datetime.now(timezone.utc)
    problem = None
    try:
        details = dict(removed_count=prune_expired(protocol_path, now=started), status='ok', failure=None)
    except CleanupRejected as error:
        problem = error
        details = error.receipt
    receipt = dict(details, execution_id=identity, started_at=started.isoformat(),
                   finished_at=datetime.now(timezone.utc).isoformat())
    try:
        journal = checked_path(protocol_path.parent / 'acra-c-evidence-maintenance.jsonl')
        if journal.is_symlink():
            raise ValueError
        with journal.open('ab') as stream:
            stream.write(json.dumps(receipt, separators=(',', ':')).encode('utf-8') + b'\n')
            stream.flush()
            os.fsync(stream.fileno())
    except (OSError, ValueError):
        error = CleanupRejected('maintenance_audit_unavailable', details['removed_count'])
        error.receipt = receipt | error.receipt
        raise error from None
    if problem is not None:
        problem.receipt = receipt
        raise problem
    return receipt


def retain_response(protocol_path, scope, rights, response, content, *, clock=None):
    """Persist ciphertext before hashing or passing verified bytes to the parser."""
    snapshot = scope['pinned_snapshot']
    retention = min(datetime.fromisoformat(scope['retention_until']), rights.grant.expires_at)
    clock = clock or (lambda: datetime.now(timezone.utc))
    observed = clock()
    if retention <= observed:
        raise FilteredDownloadError('csv_evidence_expired')
    identity = str(UUID(scope['execution_id']))
    filename = identity + SUFFIX
    manifest = dict(response, execution_id=identity, plan_id=scope['plan_id'],
        dataset_id=snapshot['dataset_id'], snapshot_id=snapshot['snapshot_id'],
        owner_scope_sha256=snapshot['scope_sha256'], worker_scope_sha256=scope['worker_scope_hash'],
        binding_sha256=scope['binding_sha256'], retention_until=retention.isoformat(),
        file_bytes=len(content), evidence_file=filename)
    header = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode('utf-8') + b'\n'
    entropy = ENTROPY + header
    digest = None
    try:
        directory = _directory(Path(protocol_path))
        directory.mkdir(mode=0o700, exist_ok=True)
        path = checked_path(directory / filename)
        sealed = _protect(content, entropy)
        # Exclusive creation prevents replay from overwriting the original evidence.
        with path.open('xb') as stream:
            try:
                stream.write(header)
                stream.write(sealed)
                stream.flush()
                os.fsync(stream.fileno())
            except OSError:
                stream.close()
                path.unlink()
                raise
        digest = sha256(content).hexdigest()
        saved_manifest, saved_header, saved_body = _read_capsule(path, clock())
        if saved_manifest != manifest or saved_header != header:
            raise FilteredDownloadError('csv_evidence_mismatch')
        verified = _unprotect(saved_body, entropy)
        if len(verified) != len(content) or sha256(verified).hexdigest() != digest or verified != content:
            raise FilteredDownloadError('csv_evidence_mismatch')
    except (OSError, ValueError) as error:
        code = error.code if isinstance(error, FilteredDownloadError) else 'csv_evidence_unavailable'
        raise EvidenceRejected(code, digest) from None
    return verified, dict(manifest, csv_sha256=digest)


def read_observed_response(protocol_path, execution_id, *, now):
    path = _directory(Path(protocol_path)) / (str(UUID(execution_id)) + SUFFIX)
    manifest, header, sealed = _read_capsule(path, now)
    content = _unprotect(sealed, ENTROPY + header)
    if len(content) != manifest['file_bytes'] or manifest['execution_id'] != execution_id:
        raise FilteredDownloadError('csv_evidence_mismatch')
    return content, dict(manifest, csv_sha256=sha256(content).hexdigest())


class EvidenceRejected(FilteredDownloadError):
    def __init__(self, code, csv_sha256):
        super().__init__(code)
        self.csv_sha256 = csv_sha256
