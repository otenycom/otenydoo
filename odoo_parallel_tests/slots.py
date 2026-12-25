"""
Multi-slot concurrency guard for parallel test runs.

Coordinates concurrent parallel test invocations sharing one host through
POSIX ``fcntl.flock`` lock files under a shared coordination directory
(``ODOO_PARALLEL_COORD_DIR``, default ``/tmp/odoo_parallel_slots``).

Two modes:
1. Strict serialization (``ODOO_PARALLEL_LOCK_FILE`` set): acquires a blocking
   exclusive ``flock(LOCK_EX)`` on that path for the full duration of a
   parallel test run so full suites run one at a time.
2. Multi-slot auto-capping (default): acquires a non-blocking
   ``flock(LOCK_EX | LOCK_NB)`` on ``<coord_dir>/run-<pid>.lock`` (released by
   the kernel automatically on crash or SIGKILL), probes sibling
   ``run-*.lock`` files to count active peer runs while unlinking stale
   unlocked files, and caps the worker count when two or more slots overlap
   and ``ODOO_TEST_WORKERS`` is not explicitly set.
"""

import errno
import logging
import os
import stat
import time

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None

from . import config

_logger = logging.getLogger(__name__)


def _is_slot_lock_name(name):
    return name.startswith("run-") and name.endswith(".lock")


class SlotLease:
    """Active lock lease held for the duration of ``_parallel_run``."""

    def __init__(self, *, active_slots, serialized, lock_path, fd, unlink_on_release):
        self.active_slots = active_slots
        self.serialized = serialized
        self.lock_path = lock_path
        self._fd = fd
        self._unlink_on_release = unlink_on_release

    def release(self):
        """Release the underlying ``flock`` and close its file descriptor."""
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        if self._unlink_on_release and self.lock_path:
            try:
                os.unlink(self.lock_path)
            except OSError:
                pass
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False


def _write_pid_best_effort(fd, pid):
    try:
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f"{pid}\n".encode("ascii"))
    except OSError:
        pass


def _acquire_serialization_lock(lock_file):
    """Block on an exclusive ``flock`` on ``lock_file`` until acquired."""
    lock_file = os.path.abspath(lock_file)
    parent = os.path.dirname(lock_file)
    if parent:
        os.makedirs(parent, exist_ok=True)
    fd = os.open(lock_file, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            _logger.info("Waiting for parallel test serialization lock: %s", lock_file)
            t0 = time.monotonic()
            fcntl.flock(fd, fcntl.LOCK_EX)
            _logger.info(
                "Acquired parallel test serialization lock %s after %.1fs",
                lock_file,
                time.monotonic() - t0,
            )
    except BaseException:
        os.close(fd)
        raise

    _write_pid_best_effort(fd, os.getpid())
    return SlotLease(
        active_slots=1,
        serialized=True,
        lock_path=lock_file,
        fd=fd,
        unlink_on_release=False,
    )


def _count_and_clean_peers(coord_dir, own_name):
    """Count actively locked peer ``run-*.lock`` files and unlink stale ones."""
    peers = 0
    try:
        names = sorted(os.listdir(coord_dir))
    except OSError:
        return 0

    for name in names:
        if name == own_name or not _is_slot_lock_name(name):
            continue
        peer_path = os.path.join(coord_dir, name)
        try:
            pfd = os.open(peer_path, os.O_RDONLY)
        except OSError:
            continue
        try:
            try:
                fcntl.flock(pfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                peers += 1
                continue
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EAGAIN):
                    peers += 1
                continue
            # Unlocked file -> stale lock from an exited or crashed run.
            try:
                st_fd = os.fstat(pfd)
                st_path = os.stat(peer_path)
                if (
                    stat.S_ISREG(st_fd.st_mode)
                    and st_fd.st_ino == st_path.st_ino
                    and st_fd.st_dev == st_path.st_dev
                ):
                    os.unlink(peer_path)
            except OSError:
                pass
            finally:
                try:
                    fcntl.flock(pfd, fcntl.LOCK_UN)
                except OSError:
                    pass
        finally:
            os.close(pfd)

    return peers


def _acquire_slot_lock(coord_dir, pid=None):
    """Acquire ``<coord_dir>/run-<pid>.lock`` and count live peer slots."""
    coord_dir = os.path.abspath(coord_dir)
    os.makedirs(coord_dir, exist_ok=True)
    slot_pid = os.getpid() if pid is None else pid
    own_name = f"run-{slot_pid}.lock"
    lock_path = os.path.join(coord_dir, own_name)

    fd = None
    max_attempts = 10
    for attempt in range(max_attempts):
        candidate = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        keep = False
        retry_sleep = False
        try:
            try:
                fcntl.flock(candidate, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                # A concurrent peer's stale-file probe may briefly lock this
                # file between our open() and flock(); retry after a short pause.
                if attempt < max_attempts - 1:
                    retry_sleep = True
                    continue
                raise
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EAGAIN) and attempt < max_attempts - 1:
                    retry_sleep = True
                    continue
                raise
            st_fd = os.fstat(candidate)
            try:
                st_path = os.stat(lock_path)
            except FileNotFoundError:
                continue
            if st_fd.st_ino != st_path.st_ino or st_fd.st_dev != st_path.st_dev:
                continue
            keep = True
            fd = candidate
            break
        finally:
            if not keep:
                os.close(candidate)
            if retry_sleep:
                time.sleep(0.01)

    if fd is None:
        raise RuntimeError(f"Could not acquire slot lock {lock_path}")

    _write_pid_best_effort(fd, slot_pid)
    try:
        peers = _count_and_clean_peers(coord_dir, own_name)
    except BaseException:
        try:
            os.unlink(lock_path)
        except OSError:
            pass
        os.close(fd)
        raise

    return SlotLease(
        active_slots=1 + peers,
        serialized=False,
        lock_path=lock_path,
        fd=fd,
        unlink_on_release=True,
    )


def acquire_slot(coord_dir=None, lock_file=None, pid=None):
    """Acquire the concurrency guard lease for a parallel test run.

    When ``ODOO_PARALLEL_LOCK_FILE`` (or explicit ``lock_file``) is set,
    acquires a blocking exclusive lock on that file. Otherwise acquires a
    non-blocking per-PID lock in ``ODOO_PARALLEL_COORD_DIR`` (or explicit
    ``coord_dir``) and reports ``active_slots``.
    """
    if fcntl is None:
        return SlotLease(
            active_slots=1,
            serialized=False,
            lock_path=None,
            fd=None,
            unlink_on_release=False,
        )

    resolved_lock_file = config.get_lock_file() if lock_file is None else lock_file
    if resolved_lock_file:
        return _acquire_serialization_lock(resolved_lock_file)

    resolved_coord_dir = config.get_coord_dir() if coord_dir is None else coord_dir
    return _acquire_slot_lock(resolved_coord_dir, pid=pid)


def cap_workers_for_slots(
    requested,
    active_slots,
    *,
    explicit_workers=False,
    multi_slot_cap=None,
):
    """Return ``(workers, capped)`` after applying the multi-slot worker cap.

    When ``active_slots >= 2`` and ``ODOO_TEST_WORKERS`` was not explicitly
    set, caps workers to ``min(multi_slot_cap, max(2, requested // active_slots))``
    without ever raising ``requested`` above its incoming value.
    """
    if active_slots < 2 or explicit_workers:
        return requested, False
    cap = config.get_multi_slot_cap() if multi_slot_cap is None else max(1, int(multi_slot_cap))
    target = min(cap, max(2, requested // active_slots))
    if target >= requested:
        return requested, False
    return target, True


def fit_workers(requested, active_slots, *, explicit_workers=None, multi_slot_cap=None):
    """Apply the multi-slot worker cap and log clearly when active."""
    if explicit_workers is None:
        explicit_workers = config.has_explicit_worker_count()
    cap = config.get_multi_slot_cap() if multi_slot_cap is None else max(1, int(multi_slot_cap))
    workers, capped = cap_workers_for_slots(
        requested,
        active_slots,
        explicit_workers=explicit_workers,
        multi_slot_cap=cap,
    )
    if capped:
        # INFO, not WARNING: a hosted build treats warnings as unstable, and a
        # multi-slot worker cap is a handled case.
        _logger.info(
            "Multi-slot guard: %d active parallel test slots; capping workers "
            "from %d to %d (cap=%d; set ODOO_TEST_WORKERS to override)",
            active_slots,
            requested,
            workers,
            cap,
        )
    elif active_slots >= 2 and explicit_workers:
        _logger.info(
            "Multi-slot guard: %d active parallel test slots; keeping explicit "
            "ODOO_TEST_WORKERS=%d uncapped",
            active_slots,
            requested,
        )
    return workers
