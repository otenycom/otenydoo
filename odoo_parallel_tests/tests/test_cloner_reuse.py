"""Clone pool: reuse keyed on schema + XML-ID + module version + assets, not on count."""

import contextlib
import os
import tempfile
from unittest.mock import MagicMock, patch

from odoo.tests import tagged
from odoo.tests.common import BaseCase
from odoo.tests.result import OdooTestResult
from odoo.tests.suite import OdooSuite

from .. import cloner, config as parallel_config, patch as parallel_patch
from ..cloner import _reuse_key_matches, _reuse_miss_reasons


def _state(**overrides):
    payload = {
        "base_db": "cr-test",
        "fingerprint": "schema-a",
        "xmlid_fingerprint": "xmlid-a",
        "version_fingerprint": "ver-a",
        "asset_fingerprint": "assets-a",
        "worker_count": 2,
        "clone_names": ["cr-test-worker-0", "cr-test-worker-1"],
    }
    payload.update(overrides)
    return payload


@contextlib.contextmanager
def _pool(existing, state=None):
    """The patches every clone_databases test needs, around a given pool:
    reuse on, unchanged fingerprints, and ``existing`` as the databases
    that still exist on the server."""
    with contextlib.ExitStack() as stack:
        for cm in (
            patch.object(parallel_config, "reuse_clones", return_value=True),
            patch.object(parallel_config, "get_clone_prefix", return_value="{db}-worker-"),
            patch.object(cloner, "_can_createdb", return_value=True),
            patch.object(cloner, "_get_db_fingerprint", return_value="schema-a"),
            patch.object(cloner, "_get_xmlid_fingerprint", return_value="xmlid-a"),
            patch.object(cloner, "_get_module_version_fingerprint", return_value="ver-a"),
            patch.object(cloner, "_get_asset_fingerprint", return_value="assets-a"),
            patch.object(cloner, "_load_clone_state", return_value=state or _state()),
            patch.object(cloner, "_existing_databases", return_value=set(existing)),
            patch.object(cloner, "has_filestore_replica", return_value=True),
        ):
            stack.enter_context(cm)
        yield


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_cloner_reuse")
class TestCloneReuseKey(BaseCase):
    """A value-only migration or asset change must miss the cache.
    A different worker count must NOT."""

    def test_reuse_when_schema_xmlid_version_and_assets_match(self):
        self.assertTrue(
            _reuse_key_matches(
                _state(),
                base_db="cr-test",
                fingerprint="schema-a",
                xmlid_fingerprint="xmlid-a",
                version_fingerprint="ver-a",
                asset_fingerprint="assets-a",
            )
        )

    def test_version_bump_invalidates_reuse(self):
        self.assertFalse(
            _reuse_key_matches(
                _state(),
                base_db="cr-test",
                fingerprint="schema-a",
                xmlid_fingerprint="xmlid-a",
                version_fingerprint="ver-b",
                asset_fingerprint="assets-a",
            )
        )
        reasons = _reuse_miss_reasons(_state(), "schema-a", "xmlid-a", "ver-b", "assets-a")
        self.assertEqual(reasons, ["module versions changed"])

    def test_asset_change_invalidates_reuse(self):
        self.assertFalse(
            _reuse_key_matches(
                _state(),
                base_db="cr-test",
                fingerprint="schema-a",
                xmlid_fingerprint="xmlid-a",
                version_fingerprint="ver-a",
                asset_fingerprint="assets-b",
            )
        )
        reasons = _reuse_miss_reasons(_state(), "schema-a", "xmlid-a", "ver-a", "assets-b")
        self.assertEqual(reasons, ["assets changed"])

    def test_schema_or_xmlid_change_still_invalidates(self):
        self.assertFalse(
            _reuse_key_matches(
                _state(),
                base_db="cr-test",
                fingerprint="schema-b",
                xmlid_fingerprint="xmlid-a",
                version_fingerprint="ver-a",
                asset_fingerprint="assets-a",
            )
        )
        self.assertFalse(
            _reuse_key_matches(
                _state(),
                base_db="cr-test",
                fingerprint="schema-a",
                xmlid_fingerprint="xmlid-b",
                version_fingerprint="ver-a",
                asset_fingerprint="assets-a",
            )
        )

    def test_legacy_state_without_version_or_assets_does_not_reuse(self):
        for missing_key in ("version_fingerprint", "asset_fingerprint"):
            state = _state()
            del state[missing_key]
            self.assertFalse(
                _reuse_key_matches(
                    state,
                    base_db="cr-test",
                    fingerprint="schema-a",
                    xmlid_fingerprint="xmlid-a",
                    version_fingerprint="ver-a",
                    asset_fingerprint="assets-a",
                )
            )

    def test_clone_databases_reuses_when_version_unchanged(self):
        with (
            _pool(["cr-test-worker-0", "cr-test-worker-1"]),
            patch.object(cloner, "_fresh_clone") as fresh,
            patch.object(cloner, "_save_clone_state"),
        ):
            names = cloner.clone_databases("cr-test", 2)
        fresh.assert_not_called()
        self.assertEqual(names, ["cr-test-worker-0", "cr-test-worker-1"])

    def test_fewer_workers_reuse_a_subset_and_keep_the_pool(self):
        # The subset run: 1 worker wanted, 2 valid clones in the pool.
        with (
            _pool(["cr-test-worker-0", "cr-test-worker-1"]),
            patch.object(cloner, "_fresh_clone") as fresh,
            patch.object(cloner, "_save_clone_state") as save,
            patch.object(cloner, "drop_databases") as drop,
        ):
            names = cloner.clone_databases("cr-test", 1)
        fresh.assert_not_called()
        drop.assert_not_called()
        self.assertEqual(names, ["cr-test-worker-0"])
        # The pool keeps both clones for the next bigger run.
        self.assertEqual(save.call_args.args[4], ["cr-test-worker-0", "cr-test-worker-1"])

    def test_more_workers_create_only_the_missing_clones(self):
        with (
            _pool(["cr-test-worker-0", "cr-test-worker-1"]),
            patch.object(cloner, "_fresh_clone") as fresh,
            patch.object(cloner, "_save_clone_state") as save,
        ):
            names = cloner.clone_databases("cr-test", 3)
        fresh.assert_called_once_with("cr-test", ["cr-test-worker-2"])
        self.assertEqual(names, ["cr-test-worker-0", "cr-test-worker-1", "cr-test-worker-2"])
        self.assertEqual(
            save.call_args.args[4],
            ["cr-test-worker-0", "cr-test-worker-1", "cr-test-worker-2"],
        )

    def test_a_pool_clone_dropped_by_hand_is_recreated(self):
        with (
            _pool(["cr-test-worker-0"]),  # worker-1 is gone from the server
            patch.object(cloner, "_fresh_clone") as fresh,
            patch.object(cloner, "_save_clone_state"),
        ):
            names = cloner.clone_databases("cr-test", 2)
        fresh.assert_called_once_with("cr-test", ["cr-test-worker-1"])
        self.assertEqual(names, ["cr-test-worker-0", "cr-test-worker-1"])

    def test_clone_databases_rebuilds_after_version_bump(self):
        state = _state(clone_names=["cr-test-worker-0", "cr-test-worker-1", "cr-test-worker-2"])
        with (
            _pool(["cr-test-worker-0", "cr-test-worker-1", "cr-test-worker-2"], state=state),
            patch.object(cloner, "_get_module_version_fingerprint", return_value="ver-b"),
            patch.object(cloner, "_fresh_clone") as fresh,
            patch.object(cloner, "_save_clone_state") as save,
            patch.object(cloner, "drop_databases") as drop,
        ):
            names = cloner.clone_databases("cr-test", 2)
        # The whole stale pool goes: the two needed are recreated, the extra dropped.
        fresh.assert_called_once_with("cr-test", ["cr-test-worker-0", "cr-test-worker-1"])
        drop.assert_called_once_with(["cr-test-worker-2"])
        save.assert_called_once()
        self.assertEqual(save.call_args.args[3], "ver-b")
        self.assertEqual(names, ["cr-test-worker-0", "cr-test-worker-1"])


    def test_on_ready_notifies_reused_and_created_clones_with_worker_indices(self):
        ready = []

        def fake_fresh(base_db, clone_names, on_ready=None):
            for name in clone_names:
                if on_ready:
                    on_ready(name)

        with (
            _pool(["cr-test-worker-0", "cr-test-worker-1"]),
            patch.object(cloner, "_fresh_clone", side_effect=fake_fresh),
            patch.object(cloner, "_save_clone_state"),
        ):
            names = cloner.clone_databases(
                "cr-test", 3, on_ready=lambda idx, db: ready.append((idx, db))
            )
        self.assertEqual(names, ["cr-test-worker-0", "cr-test-worker-1", "cr-test-worker-2"])
        self.assertEqual(
            ready,
            [(0, "cr-test-worker-0"), (1, "cr-test-worker-1"), (2, "cr-test-worker-2")],
        )


    def test_get_all_fingerprints_batches_four_hashes_in_one_psql_call(self):
        fake_res = MagicMock(returncode=0, stdout="s1|x1|v1|a1\n")
        with (
            patch.object(cloner, "_get_pg_env", return_value={}),
            patch.object(cloner, "_get_pg_args", return_value=[]),
            patch.object(cloner.subprocess, "run", return_value=fake_res) as run,
        ):
            fps = cloner._get_all_fingerprints("cr-test")
        self.assertEqual(fps, ("s1", "x1", "v1", "a1"))
        run.assert_called_once()

    def test_get_all_fingerprints_returns_nones_on_psql_failure(self):
        fake_res = MagicMock(returncode=1, stdout="")
        with (
            patch.object(cloner, "_get_pg_env", return_value={}),
            patch.object(cloner, "_get_pg_args", return_value=[]),
            patch.object(cloner.subprocess, "run", return_value=fake_res),
        ):
            self.assertEqual(cloner._get_all_fingerprints("cr-test"), (None, None, None, None))


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_cloner_reuse")
class TestWorkerPatchGuards(BaseCase):
    """Worker guards: skip at_install, fast-path waitpid/gc, and filter assets."""

    def test_worker_skips_at_install_run_suite_completely(self):
        with (
            patch.dict("os.environ", {"ODOO_PARALLEL_QUEUE": "/tmp/fake-q"}),
            patch.object(parallel_patch, "_is_post_install_phase", return_value=False),
            patch.object(parallel_patch, "_worker_run") as worker_run,
            patch.object(parallel_patch, "_original_run_suite") as orig,
        ):
            res = parallel_patch._patched_run_suite(object(), global_report=None)
        self.assertIsInstance(res, OdooTestResult)
        self.assertEqual(res.testsRun, 0)
        worker_run.assert_not_called()
        orig.assert_not_called()

    def test_worker_short_circuits_at_install_make_suite(self):
        with (
            patch.dict("os.environ", {"ODOO_PARALLEL_QUEUE": "/tmp/fake-q"}),
            patch.object(parallel_patch, "_original_make_suite") as orig,
        ):
            suite = parallel_patch._patched_make_suite(["crewradar"], position="at_install")
        self.assertIsInstance(suite, OdooSuite)
        self.assertEqual(suite.countTestCases(), 0)
        orig.assert_not_called()

    def test_waitpid_fast_path_skips_psutil_when_no_children(self):
        import psutil

        orig_children = psutil.Process.children
        fake_orig = MagicMock(return_value=["fallback"])
        try:
            psutil.Process.children = fake_orig
            parallel_patch._patch_fast_process_children()
            proc = psutil.Process(os.getpid())
            with patch.object(parallel_patch.os, "waitpid", side_effect=ChildProcessError):
                self.assertEqual(proc.children(recursive=False), [])
            fake_orig.assert_not_called()

            with patch.object(parallel_patch.os, "waitpid", return_value=(0, 0)):
                self.assertEqual(proc.children(recursive=False), ["fallback"])
            fake_orig.assert_called_once()
        finally:
            psutil.Process.children = orig_children

    def test_has_checklist_files_detects_empty_vs_populated(self):
        with tempfile.TemporaryDirectory() as root:
            missing = os.path.join(root, "checklist")
            self.assertFalse(parallel_patch._has_checklist_files(missing))
            os.makedirs(os.path.join(missing, "ab"))
            self.assertFalse(parallel_patch._has_checklist_files(missing))
            with open(os.path.join(missing, "ab", "abc123"), "wb") as f:
                f.write(b"")
            self.assertTrue(parallel_patch._has_checklist_files(missing))

    def test_test_is_hoot_detects_hoot_tags_and_websuite(self):
        class _HootTagged:
            test_tags = {"hoot", "post_install"}
            _testMethodName = "test_hoot_suites"

        class _Regular:
            test_tags = {"standard", "post_install"}
            _testMethodName = "test_foo"

        self.assertTrue(parallel_patch._test_is_hoot(_HootTagged()))
        self.assertFalse(parallel_patch._test_is_hoot(_Regular()))


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_cloner_strategy")
class TestCloneStrategy(BaseCase):
    """PostgreSQL 15+ copies files; older servers keep createdb -T."""

    def test_file_copy_on_postgres_15_and_later(self):
        with (
            patch.object(cloner, "_server_version_num", return_value=180003),
            patch.object(cloner, "_get_pg_args", return_value=["-U", "ries"]),
        ):
            cmd = cloner._create_database_cmd("cr-test", "cr-test-worker-0")
        self.assertEqual(cmd[0], "psql")
        self.assertIn("-U", cmd)
        self.assertEqual(
            cmd[-1],
            'CREATE DATABASE "cr-test-worker-0" TEMPLATE "cr-test" STRATEGY = FILE_COPY;',
        )

    def test_createdb_before_postgres_15(self):
        with (
            patch.object(cloner, "_server_version_num", return_value=140011),
            patch.object(cloner, "_get_pg_args", return_value=[]),
        ):
            cmd = cloner._create_database_cmd("cr-test", "cr-test-worker-0")
        self.assertEqual(cmd, ["createdb", "-T", "cr-test", "cr-test-worker-0"])
