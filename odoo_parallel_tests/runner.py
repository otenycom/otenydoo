"""
Worker subprocess management for parallel test execution.

Each worker is a full odoo-bin process targeting a cloned database.
The ODOO_PARALLEL_QUEUE env var points the worker at the shared work queue
(see queue.py); the worker's patched run_suite pulls one class at a time
until the queue is empty. Results are communicated back via a JSON file
per worker.
"""

import json
import logging
import os
import subprocess
import sys
import threading
import time

_logger = logging.getLogger(__name__)

# Workers that exceed this timeout are killed
WORKER_TIMEOUT = 600  # 10 minutes

# Batch thresholds for live worker output streaming (reduces stdout lock/flush
# contention across 14+ reader threads while keeping live output responsive).
_STREAM_FLUSH_BYTES = 4096
_STREAM_FLUSH_INTERVAL = 0.05  # seconds

# Shared lock so lines from concurrent workers don't interleave on stdout
_stdout_lock = threading.Lock()


def _stream_worker_output(proc, out_fh, prefix):
    """
    Read a worker's stdout line by line, writing each line to both the log
    file and the master console so progress is visible in real time.
    Batches master stdout writes/flushes under _stdout_lock while flushing
    immediately on errors/failures and at EOF.
    Runs in a daemon thread; exits when the worker process closes its stdout.
    """
    buf = []
    buf_len = 0
    last_flush = time.monotonic()

    def _flush_buf():
        nonlocal buf_len, last_flush
        if not buf:
            return
        chunk = "".join(buf)
        buf.clear()
        buf_len = 0
        last_flush = time.monotonic()
        with _stdout_lock:
            sys.stdout.write(chunk)
            sys.stdout.flush()

    for line in proc.stdout:
        out_fh.write(line)
        prefixed = prefix + line
        buf.append(prefixed)
        buf_len += len(prefixed)
        if (
            buf_len >= _STREAM_FLUSH_BYTES
            or (time.monotonic() - last_flush) >= _STREAM_FLUSH_INTERVAL
            or " ERROR " in line
            or " FAIL:" in line
        ):
            _flush_buf()

    _flush_buf()
    out_fh.flush()


def _build_worker_command(clone_db, port):
    """
    Build the odoo-bin command for a worker subprocess.

    Reconstructs the command from the current Odoo config, replacing the
    database name and port, and stripping -i/-u flags (the clone already
    has all modules installed).
    """
    from odoo import tools

    odoo_bin = os.path.abspath(sys.argv[0])

    # addons_path is stored as a list internally; join with commas for CLI
    addons_path = tools.config["addons_path"]
    if isinstance(addons_path, (list, tuple)):
        addons_path = ",".join(addons_path)

    cmd = [
        sys.executable,
        odoo_bin,
        "--stop-after-init",
        f"--addons-path={addons_path}",
        "--test-enable",
        "-d",
        clone_db,
        "--max-cron-threads",
        "0",
        "--limit-time-real",
        "0",
        "--without-demo=True",
        "--http-interface",
        "127.0.0.1",
        "-p",
        str(port),
        "--log-level",
        "test",
    ]

    if tools.config.get("test_tags"):
        cmd.append(f"--test-tags={tools.config['test_tags']}")
    # Forward --load when odoo_parallel_tests runs server-wide without being
    # installed in the database (for example from a sibling addons path).
    server_wide = tools.config.get("server_wide_modules") or []
    if isinstance(server_wide, str):
        server_wide = [m.strip() for m in server_wide.split(",") if m.strip()]
    if "odoo_parallel_tests" in server_wide:
        cmd.append(f"--load={','.join(server_wide)}")
    if tools.config.get("db_user"):
        cmd.extend(["-r", tools.config["db_user"]])
    if tools.config.get("db_password"):
        cmd.extend(["-w", tools.config["db_password"]])
    if tools.config.get("db_host"):
        cmd.extend(["--db_host", tools.config["db_host"]])
    if tools.config.get("db_port"):
        cmd.extend(["--db_port", str(tools.config["db_port"])])

    return cmd


def spawn_worker(index, clone_db, queue_dir, tmpdir, extra_env=None):
    """Spawn a single worker subprocess targeting ``clone_db``.

    Returns the ``(proc, output_path, result_path, index, out_fh, thread)``
    tuple consumed by :func:`wait_for_workers`.
    """
    base_port = int(os.environ.get("ODOO_TEST_BASE_PORT", "9000"))
    output_path = os.path.join(tmpdir, f"worker_{index}.log")
    result_path = os.path.join(tmpdir, f"worker_{index}.json")

    cmd = _build_worker_command(clone_db, base_port + index)

    env = os.environ.copy()
    env["ODOO_PARALLEL_QUEUE"] = queue_dir
    env["ODOO_PARALLEL_WORKER"] = str(index)
    env["ODOO_PARALLEL_RESULT"] = result_path
    env["ODOO_TEST_PARALLEL"] = "never"
    env.setdefault("ODOO_PARALLEL_FAST_EXIT", "1")
    if extra_env:
        env.update(extra_env)

    _logger.info("Starting worker %d on %s", index, clone_db)
    _logger.debug("Worker %d command: %s", index, " ".join(cmd))

    out_fh = open(output_path, "w")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )

    # Stream each worker's output to both its log file and the console,
    # prefixed with the worker index so interleaved lines stay readable.
    thread = threading.Thread(
        target=_stream_worker_output,
        args=(proc, out_fh, f"[W{index}] "),
        daemon=True,
    )
    thread.start()

    return (proc, output_path, result_path, index, out_fh, thread)


def spawn_workers(clone_names, queue_dir, tmpdir, extra_env=None):
    """
    Spawn worker subprocesses, one per clone database.

    Each worker gets:
    - ODOO_PARALLEL_QUEUE: the shared work-queue directory
    - ODOO_PARALLEL_WORKER: its index (its claim directory under the queue)
    - ODOO_PARALLEL_RESULT: path to write JSON test results
    - ODOO_TEST_PARALLEL=never: prevent recursive parallelization

    Returns list of (process, output_path, result_path, worker_index, out_fh, thread) tuples.
    """
    _logger.info("Worker output directory: %s", tmpdir)
    return [
        spawn_worker(i, clone_db, queue_dir, tmpdir, extra_env=extra_env)
        for i, clone_db in enumerate(clone_names)
    ]


def wait_for_workers(workers):
    """
    Wait for all worker processes to finish.

    Returns a list of dicts with keys:
      index, returncode, output, test_result (dict or None)
    """
    results = []

    for proc, output_path, result_path, idx, out_fh, thread in workers:
        try:
            proc.wait(timeout=WORKER_TIMEOUT)
        except subprocess.TimeoutExpired:
            _logger.error(
                "Worker %d timed out after %ds — killing", idx, WORKER_TIMEOUT
            )
            proc.kill()
            proc.wait()
        finally:
            # Wait for the streaming thread to drain all buffered output before
            # closing the file handle; otherwise the last lines can be lost.
            thread.join()
            out_fh.close()

        # Read captured output
        output = ""
        if os.path.exists(output_path):
            with open(output_path) as f:
                output = f.read()

        # Read structured result
        test_result = None
        if os.path.exists(result_path):
            with open(result_path) as f:
                try:
                    test_result = json.load(f)
                except json.JSONDecodeError:
                    _logger.error("Worker %d produced invalid result JSON", idx)

        returncode = proc.returncode
        _logger.info("Worker %d finished (exit code: %d)", idx, returncode)

        results.append(
            {
                "index": idx,
                "returncode": returncode,
                "output": output,
                "test_result": test_result,
            }
        )

    return results
