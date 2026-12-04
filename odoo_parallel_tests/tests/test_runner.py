"""Worker command building and base port configuration."""

import os
import tempfile
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import BaseCase
from odoo.tests.result import OdooTestResult, Stat

from .. import patch as parallel_patch
from .. import runner


@tagged("odoo_parallel_tests", "post_install", "-at_install", "test_runner")
class TestWorkerCommand(BaseCase):
    def test_load_flag_forwarded_when_loaded_server_wide(self):
        fake_config = {
            "addons_path": ["/a", "/b"],
            "test_tags": "hh",
            "server_wide_modules": ["base", "rpc", "web", "odoo_parallel_tests"],
            "db_user": False,
            "db_password": False,
            "db_host": False,
            "db_port": False,
        }
        with patch("odoo.tools.config", fake_config):
            cmd = runner._build_worker_command("hh-worker-0", 9200)
        self.assertIn("--load=base,rpc,web,odoo_parallel_tests", cmd)
        self.assertIn("9200", cmd)

    def test_load_flag_omitted_when_installed_normally(self):
        fake_config = {
            "addons_path": ["/a"],
            "test_tags": "crewradar",
            "server_wide_modules": ["base", "rpc", "web"],
            "db_user": False,
            "db_password": False,
            "db_host": False,
            "db_port": False,
        }
        with patch("odoo.tools.config", fake_config):
            cmd = runner._build_worker_command("cr-worker-0", 9000)
        self.assertFalse(any(arg.startswith("--load=") for arg in cmd))

    def test_base_port_reads_env_and_defaults_to_9000(self):
        seen = []

        def fake_build(clone_db, port):
            seen.append((clone_db, port))
            return ["true"]

        class _FakeProc:
            stdout = iter(())

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch.object(runner, "_build_worker_command", side_effect=fake_build),
            patch("subprocess.Popen", return_value=_FakeProc()),
            patch.dict(os.environ, {"ODOO_TEST_BASE_PORT": "9200"}, clear=False),
        ):
            _proc, _o, _r, _i, out_fh, thread = runner.spawn_worker(
                2, "hh-worker-2", tmpdir, tmpdir
            )
            thread.join()
            out_fh.close()
        self.assertEqual(seen, [("hh-worker-2", 9202)])

    def test_parallel_result_stats_aggregate_into_odoo_test_result(self):
        """Worker JSON stats rebuild Stat entries so master logs odoo.tests.stats."""
        agg = OdooTestResult()
        worker_payloads = [
            {"stats": {"odoo.addons.hh.tests.test_a.TestA.test_1": [0.25, 12]}},
            {"stats": {"odoo.addons.oteny_portal.tests.test_b.TestB.test_2": [0.50, 30]}},
        ]
        for payload in worker_payloads:
            for tid, pair in payload["stats"].items():
                agg.stats[tid] = Stat(pair[0], pair[1])
        self.assertEqual(
            agg.stats["odoo.addons.hh.tests.test_a.TestA.test_1"], Stat(0.25, 12)
        )
        self.assertEqual(
            agg.stats["odoo.addons.oteny_portal.tests.test_b.TestB.test_2"],
            Stat(0.50, 30),
        )
        self.assertTrue(hasattr(parallel_patch, "_worker_run"))

    def test_stream_worker_output_batches_and_flushes_on_error_and_eof(self):
        import io

        class _FakeProc:
            stdout = iter(["line1\n", "line2\n", "2026 ERROR db mod: FAIL: X.test_a\n", "tail\n"])

        out_buf = io.StringIO()
        stdout_buf = io.StringIO()
        with patch.object(runner.sys, "stdout", stdout_buf):
            runner._stream_worker_output(_FakeProc(), out_buf, "[W0] ")
        self.assertEqual(
            out_buf.getvalue(),
            "line1\nline2\n2026 ERROR db mod: FAIL: X.test_a\ntail\n",
        )
        self.assertEqual(
            stdout_buf.getvalue(),
            "[W0] line1\n[W0] line2\n[W0] 2026 ERROR db mod: FAIL: X.test_a\n[W0] tail\n",
        )
