"""Per-slot state directory routing and multi-slot concurrency coordination."""

import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import BaseCase

from .. import cloner, config as parallel_config, locks, patch as parallel_patch, runner, slots, stats, tasks


def _make_fake_suite(num_classes):
    """Build an iterable suite-like object with ``num_classes`` distinct classes."""
    tests = []
    for i in range(num_classes):
        cls = type(f"FakeTestClass{i}", (unittest.TestCase,), {"test_ok": lambda self: None})
        tests.append(cls("test_ok"))

    class _FakeSuite(list):
        def countTestCases(self):
            return len(self)

    return _FakeSuite(tests)


def _clean_env(**overrides):
    """Return an os.environ patch dict clearing slot/state vars before applying overrides."""
    cleared = {
        "ODOO_PARALLEL_STATE_DIR": "",
        "ODOO_PARALLEL_COORD_DIR": "",
        "ODOO_PARALLEL_LOCK_FILE": "",
        "ODOO_PARALLEL_MULTI_SLOT_CAP": "",
        "ODOO_TEST_STATS_FILE": "",
        "ODOO_TEST_WORKERS": "",
    }
    cleared.update(overrides)
    return cleared


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_slot_isolation")
class TestStateDirRouting(BaseCase):
    """ODOO_PARALLEL_STATE_DIR isolates clone state, stats, and worker tmpdirs."""

    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="slot-isolation-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_state_dir_defaults_to_tmp_and_creates_custom_dir(self):
        with patch.dict(os.environ, _clean_env(), clear=False):
            os.environ.pop("ODOO_PARALLEL_STATE_DIR", None)
            self.assertEqual(parallel_config.get_state_dir(), "/tmp")

        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_STATE_DIR=""), clear=False):
            self.assertEqual(parallel_config.get_state_dir(), "/tmp")

        custom = os.path.join(self.root, "nested", "slot-a")
        self.assertFalse(os.path.exists(custom))
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_STATE_DIR=custom), clear=False):
            self.assertEqual(parallel_config.get_state_dir(), custom)
        self.assertTrue(os.path.isdir(custom))

    def test_cloner_state_path_uses_state_dir_and_honors_monkeypatch(self):
        with patch.dict(os.environ, _clean_env(), clear=False):
            os.environ.pop("ODOO_PARALLEL_STATE_DIR", None)
            self.assertEqual(cloner._clone_state_path(), cloner.CLONE_STATE_PATH)
            self.assertEqual(cloner._clone_state_path(), "/tmp/odoo_parallel_test_clones.json")

        slot_dir = os.path.join(self.root, "slot-clones")
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_STATE_DIR=slot_dir), clear=False):
            expected = os.path.join(slot_dir, "odoo_parallel_test_clones.json")
            self.assertEqual(cloner._clone_state_path(), expected)
            cloner._save_clone_state(
                "test_db", "fp1", "xfp1", "vfp1", ["test_db-worker-0"], asset_fingerprint="afp1"
            )
            self.assertTrue(os.path.isfile(expected))
            loaded = cloner._load_clone_state()
            self.assertEqual(loaded["base_db"], "test_db")
            self.assertEqual(loaded["clone_names"], ["test_db-worker-0"])

            # A monkeypatched CLONE_STATE_PATH takes precedence over ODOO_PARALLEL_STATE_DIR.
            override_path = os.path.join(self.root, "override_clones.json")
            with patch.object(cloner, "CLONE_STATE_PATH", override_path):
                self.assertEqual(cloner._clone_state_path(), override_path)
                cloner._save_clone_state(
                    "override_db", "fp2", "xfp2", "vfp2", ["override_db-worker-0"], asset_fingerprint="afp2"
                )
                self.assertEqual(cloner._load_clone_state()["base_db"], "override_db")
            # Original slot file remained untouched by the monkeypatched write.
            self.assertEqual(cloner._load_clone_state()["base_db"], "test_db")

    def test_stats_path_uses_state_dir_and_prefers_explicit_env_override(self):
        with patch.dict(os.environ, _clean_env(), clear=False):
            os.environ.pop("ODOO_PARALLEL_STATE_DIR", None)
            os.environ.pop("ODOO_TEST_STATS_FILE", None)
            self.assertEqual(stats.get_stats_path(), stats.DEFAULT_STATS_PATH)
            self.assertEqual(stats.get_stats_path(), "/tmp/odoo_parallel_test_stats.json")

        slot_dir = os.path.join(self.root, "slot-stats")
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_STATE_DIR=slot_dir), clear=False):
            os.environ.pop("ODOO_TEST_STATS_FILE", None)
            expected = os.path.join(slot_dir, "odoo_parallel_test_stats.json")
            self.assertEqual(stats.get_stats_path(), expected)
            stats.save_stats({"mod.TestA": 1.25})
            self.assertTrue(os.path.isfile(expected))
            self.assertEqual(stats.load_stats(), {"mod.TestA": 1.25})

        explicit_file = os.path.join(self.root, "explicit_stats.json")
        with patch.dict(
            os.environ,
            _clean_env(ODOO_PARALLEL_STATE_DIR=slot_dir, ODOO_TEST_STATS_FILE=explicit_file),
            clear=False,
        ):
            self.assertEqual(stats.get_stats_path(), explicit_file)
            stats.save_stats({"mod.TestB": 3.5})
            self.assertTrue(os.path.isfile(explicit_file))
            self.assertEqual(stats.load_stats(), {"mod.TestB": 3.5})

    def test_parallel_run_passes_state_dir_to_mkdtemp_and_releases_slot_on_error(self):
        slot_dir = os.path.join(self.root, "slot-run")
        coord_dir = os.path.join(self.root, "coord")
        seen_mkdtemp_dirs = []
        real_mkdtemp = tempfile.mkdtemp

        def spy_mkdtemp(*args, **kwargs):
            seen_mkdtemp_dirs.append(kwargs.get("dir"))
            return real_mkdtemp(*args, **kwargs)

        fake_odoo_config = {"db_name": ["test_db"]}
        with (
            patch.dict(
                os.environ,
                _clean_env(
                    ODOO_PARALLEL_STATE_DIR=slot_dir,
                    ODOO_PARALLEL_COORD_DIR=coord_dir,
                ),
                clear=False,
            ),
            patch("odoo.tools.config", fake_odoo_config),
            patch.object(parallel_config, "get_worker_count", return_value=4),
            patch.object(locks, "fit_workers", side_effect=lambda _db, req: req),
            patch.object(tasks, "fit_workers", side_effect=lambda req: req),
            patch.object(parallel_patch.tempfile, "mkdtemp", side_effect=spy_mkdtemp),
            patch.object(cloner, "clone_databases", side_effect=RuntimeError("boom")),
        ):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                parallel_patch._parallel_run(_make_fake_suite(4), global_report=None)

        self.assertEqual(seen_mkdtemp_dirs, [slot_dir])
        # Slot lock file must be cleaned up by the try/finally even on failure.
        own_lock = os.path.join(coord_dir, f"run-{os.getpid()}.lock")
        self.assertFalse(os.path.exists(own_lock))

    def test_parallel_run_passes_dir_none_to_mkdtemp_when_state_dir_unset(self):
        coord_dir = os.path.join(self.root, "coord-unset")
        seen_mkdtemp_dirs = []
        created_tmpdirs = []
        real_mkdtemp = tempfile.mkdtemp

        def spy_mkdtemp(*args, **kwargs):
            seen_mkdtemp_dirs.append(kwargs.get("dir"))
            created = real_mkdtemp(*args, **kwargs)
            created_tmpdirs.append(created)
            return created

        fake_odoo_config = {"db_name": ["test_db"]}
        try:
            with (
                patch.dict(
                    os.environ,
                    _clean_env(ODOO_PARALLEL_COORD_DIR=coord_dir),
                    clear=False,
                ),
                patch("odoo.tools.config", fake_odoo_config),
                patch.object(parallel_config, "get_worker_count", return_value=2),
                patch.object(locks, "fit_workers", side_effect=lambda _db, req: req),
                patch.object(tasks, "fit_workers", side_effect=lambda req: req),
                patch.object(parallel_patch.tempfile, "mkdtemp", side_effect=spy_mkdtemp),
                patch.object(cloner, "clone_databases", side_effect=RuntimeError("stop")),
            ):
                os.environ.pop("ODOO_PARALLEL_STATE_DIR", None)
                with self.assertRaisesRegex(RuntimeError, "stop"):
                    parallel_patch._parallel_run(_make_fake_suite(2), global_report=None)
        finally:
            for d in created_tmpdirs:
                shutil.rmtree(d, ignore_errors=True)

        self.assertEqual(seen_mkdtemp_dirs, [None])


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_slot_isolation")
class TestMultiSlotConcurrencyGuard(BaseCase):
    """POSIX flock multi-slot peer counting, stale cleanup, capping, and serialization."""

    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="slot-guard-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.coord_dir = os.path.join(self.root, "slots")

    def _hold_peer_lock(self, peer_pid):
        os.makedirs(self.coord_dir, exist_ok=True)
        path = os.path.join(self.coord_dir, f"run-{peer_pid}.lock")
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.addCleanup(self._close_fd_safe, fd)
        return path, fd

    @staticmethod
    def _close_fd_safe(fd):
        try:
            os.close(fd)
        except OSError:
            pass

    def test_single_slot_acquires_non_inheritable_lock_and_releases_cleanly(self):
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR=self.coord_dir), clear=False):
            lease = slots.acquire_slot()
            try:
                self.assertEqual(lease.active_slots, 1)
                self.assertFalse(lease.serialized)
                self.assertIsNotNone(lease.lock_path)
                self.assertTrue(os.path.isfile(lease.lock_path))
                self.assertFalse(os.get_inheritable(lease._fd))

                # Another open description sees the lock as held.
                probe_fd = os.open(lease.lock_path, os.O_RDONLY)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(probe_fd)
            finally:
                lease.release()

        self.assertFalse(os.path.exists(lease.lock_path))
        # Idempotent double release.
        lease.release()

    def test_slot_lock_retries_transient_peer_probe_contention(self):
        os.makedirs(self.coord_dir, exist_ok=True)
        target_pid = 91234
        lock_path = os.path.join(self.coord_dir, f"run-{target_pid}.lock")
        probe_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def release_and_unlink_soon():
            time.sleep(0.025)
            try:
                os.unlink(lock_path)
            except OSError:
                pass
            try:
                fcntl.flock(probe_fd, fcntl.LOCK_UN)
            finally:
                os.close(probe_fd)

        t = threading.Thread(target=release_and_unlink_soon)
        t.start()
        try:
            with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR=self.coord_dir), clear=False):
                with slots.acquire_slot(pid=target_pid) as lease:
                    self.assertEqual(lease.active_slots, 1)
                    self.assertTrue(os.path.isabs(lease.lock_path))
                    self.assertTrue(os.path.isfile(lease.lock_path))
        finally:
            t.join(timeout=2.0)

        self.assertFalse(os.path.exists(lock_path))

    def test_slot_lock_normalizes_relative_coord_dir_across_cwd_change(self):
        orig_cwd = os.getcwd()
        other_dir = os.path.join(self.root, "other-cwd")
        os.makedirs(other_dir, exist_ok=True)
        try:
            os.chdir(self.root)
            with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR="rel-slots"), clear=False):
                lease = slots.acquire_slot(pid=91235)
                try:
                    self.assertTrue(os.path.isabs(lease.lock_path))
                    self.assertTrue(os.path.isfile(lease.lock_path))
                    os.chdir(other_dir)
                finally:
                    lease.release()
            self.assertFalse(os.path.exists(lease.lock_path))
        finally:
            os.chdir(orig_cwd)

    def test_counts_live_peers_and_removes_stale_unlocked_lockfiles(self):
        peer1_path, _fd1 = self._hold_peer_lock(90001)
        peer2_path, _fd2 = self._hold_peer_lock(90002)

        stale1 = os.path.join(self.coord_dir, "run-80001.lock")
        stale2 = os.path.join(self.coord_dir, "run-80002.lock")
        unrelated = os.path.join(self.coord_dir, "unrelated.txt")
        for path in (stale1, stale2, unrelated):
            with open(path, "w") as f:
                f.write("leftover\n")

        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR=self.coord_dir), clear=False):
            with slots.acquire_slot(pid=90003) as lease:
                self.assertEqual(lease.active_slots, 3)
                self.assertFalse(os.path.exists(stale1))
                self.assertFalse(os.path.exists(stale2))
                self.assertTrue(os.path.exists(peer1_path))
                self.assertTrue(os.path.exists(peer2_path))
                self.assertTrue(os.path.exists(unrelated))

    def test_auto_worker_cap_with_two_or_more_slots_and_custom_cap(self):
        with patch.dict(os.environ, _clean_env(), clear=False):
            os.environ.pop("ODOO_TEST_WORKERS", None)
            os.environ.pop("ODOO_PARALLEL_MULTI_SLOT_CAP", None)

            # Single slot: no cap.
            self.assertEqual(slots.cap_workers_for_slots(26, 1), (26, False))
            # Two slots: 26 // 2 = 13 (<= 16).
            self.assertEqual(slots.cap_workers_for_slots(26, 2), (13, True))
            # Large host with 2 slots: capped at default multi-slot cap of 16.
            self.assertEqual(slots.cap_workers_for_slots(40, 2), (16, True))
            # Three slots: 26 // 3 = 8.
            self.assertEqual(slots.cap_workers_for_slots(26, 3), (8, True))
            # Floor of 2 when requested >= 2.
            self.assertEqual(slots.cap_workers_for_slots(4, 3), (2, True))
            # Never scale UP when requested is already 1.
            self.assertEqual(slots.cap_workers_for_slots(1, 2), (1, False))

            with self.assertLogs(slots._logger, level="INFO") as logs:
                self.assertEqual(slots.fit_workers(26, 2), 13)
            self.assertTrue(any("capping workers from 26 to 13" in line for line in logs.output))

        # Custom ODOO_PARALLEL_MULTI_SLOT_CAP lowers the ceiling.
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_MULTI_SLOT_CAP="10"), clear=False):
            os.environ.pop("ODOO_TEST_WORKERS", None)
            self.assertEqual(slots.fit_workers(26, 2), 10)

    def test_explicit_odoo_test_workers_is_not_capped(self):
        with patch.dict(os.environ, _clean_env(ODOO_TEST_WORKERS="20"), clear=False):
            self.assertTrue(parallel_config.has_explicit_worker_count())
            with self.assertLogs(slots._logger, level="INFO") as logs:
                self.assertEqual(slots.fit_workers(20, 2), 20)
            self.assertTrue(any("keeping explicit ODOO_TEST_WORKERS=20" in line for line in logs.output))

    def test_serialization_lock_file_blocks_waiter_until_released(self):
        lock_file = os.path.join(self.root, "serial", "suite.lock")
        env = _clean_env(ODOO_PARALLEL_LOCK_FILE=lock_file)

        acquired = threading.Event()
        waiter_results = []
        waiter_errors = []

        def waiter():
            try:
                with slots.acquire_slot(lock_file=lock_file) as lease2:
                    waiter_results.append((lease2.serialized, lease2.active_slots))
                    acquired.set()
            except BaseException as exc:  # pragma: no cover
                waiter_errors.append(exc)
                acquired.set()

        with patch.dict(os.environ, env, clear=False):
            lease1 = slots.acquire_slot()
            self.assertTrue(lease1.serialized)
            self.assertEqual(lease1.active_slots, 1)
            self.assertTrue(os.path.isfile(lock_file))

            with self.assertLogs(slots._logger, level="INFO") as logs:
                t = threading.Thread(target=waiter)
                t.start()
                # Wait deterministically until the waiter logs that it is blocked.
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    if any("Waiting for parallel test serialization lock" in m for m in logs.output):
                        break
                    time.sleep(0.01)
                self.assertFalse(acquired.is_set(), "waiter acquired lock before lease1 released")
                lease1.release()
                self.assertTrue(acquired.wait(timeout=2.0))
                t.join(timeout=2.0)

        self.assertEqual(waiter_errors, [])
        self.assertEqual(waiter_results, [(True, 1)])
        self.assertTrue(any("Waiting for parallel test serialization lock" in m for m in logs.output))
        self.assertTrue(any("Acquired parallel test serialization lock" in m for m in logs.output))
        # Serialization lockfile stays on disk (avoiding unlink races) and is unlocked.
        self.assertTrue(os.path.isfile(lock_file))
        fd = os.open(lock_file, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def test_killed_peer_lock_is_auto_released_by_kernel_and_cleaned_up(self):
        os.makedirs(self.coord_dir, exist_ok=True)
        helper = (
            "import fcntl, os, sys, time; "
            "p = os.path.join(sys.argv[1], f'run-{os.getpid()}.lock'); "
            "fd = os.open(p, os.O_CREAT | os.O_RDWR, 0o644); "
            "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); "
            "print(p, flush=True); "
            "time.sleep(60)"
        )
        proc = subprocess.Popen(
            [sys.executable, "-c", helper, self.coord_dir],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            peer_lock_path = proc.stdout.readline().strip()
            self.assertTrue(os.path.isfile(peer_lock_path))
            # While peer is alive, acquire_slot sees 2 active slots.
            with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR=self.coord_dir), clear=False):
                with slots.acquire_slot() as lease_live:
                    self.assertEqual(lease_live.active_slots, 2)
            # SIGKILL the peer without letting it unlink its lockfile.
            proc.kill()
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stdout:
                proc.stdout.close()

        self.assertTrue(os.path.isfile(peer_lock_path))
        # Next slot sees kernel-released lockfile as stale, cleans it, and counts 1.
        with patch.dict(os.environ, _clean_env(ODOO_PARALLEL_COORD_DIR=self.coord_dir), clear=False):
            with slots.acquire_slot() as lease_after:
                self.assertEqual(lease_after.active_slots, 1)
                self.assertFalse(os.path.exists(peer_lock_path))

    def test_parallel_run_applies_multi_slot_cap_when_peer_is_active(self):
        self._hold_peer_lock(99999)
        slot_dir = os.path.join(self.root, "slot-wire")
        seen_clone_counts = []

        def fake_clone(base_db, count, on_ready=None):
            seen_clone_counts.append(count)
            names = [f"{base_db}-worker-{i}" for i in range(count)]
            if on_ready:
                for i, name in enumerate(names):
                    on_ready(i, name)
            return names

        def fake_spawn(idx, clone_db, queue_dir, tmpdir, extra_env=None):
            return (None, "", "", idx, None, None)

        def fake_wait(workers):
            return [
                {
                    "index": w[3],
                    "returncode": 0,
                    "output": "",
                    "test_result": {
                        "failures_count": 0,
                        "errors_count": 0,
                        "testsRun": 1,
                        "skipped": 0,
                        "class_durations": {},
                        "classes_run": [],
                        "stats": {},
                    },
                }
                for w in workers
            ]

        fake_odoo_config = {"db_name": ["test_db"]}
        with (
            patch.dict(
                os.environ,
                _clean_env(
                    ODOO_PARALLEL_STATE_DIR=slot_dir,
                    ODOO_PARALLEL_COORD_DIR=self.coord_dir,
                ),
                clear=False,
            ),
            patch("odoo.tools.config", fake_odoo_config),
            patch.object(parallel_config, "get_worker_count", return_value=26),
            patch.object(parallel_config, "reuse_clones", return_value=True),
            patch.object(locks, "fit_workers", side_effect=lambda _db, req: req),
            patch.object(tasks, "fit_workers", side_effect=lambda req: req),
            patch.object(cloner, "clone_databases", side_effect=fake_clone),
            patch.object(runner, "spawn_worker", side_effect=fake_spawn),
            patch.object(runner, "wait_for_workers", side_effect=fake_wait),
        ):
            os.environ.pop("ODOO_TEST_WORKERS", None)
            result = parallel_patch._parallel_run(_make_fake_suite(26), global_report=None)

        self.assertEqual(seen_clone_counts, [13])
        self.assertEqual(result.failures_count, 0)
        self.assertEqual(result.errors_count, 0)
        self.assertFalse(os.path.exists(os.path.join(self.coord_dir, f"run-{os.getpid()}.lock")))
        self.assertTrue(os.path.exists(os.path.join(self.coord_dir, "run-99999.lock")))
