"""
Configuration for the parallel test runner, read from environment variables.

All settings can be overridden per invocation via env vars.
"""

import multiprocessing
import os

DEFAULT_STATE_DIR = "/tmp"
DEFAULT_COORD_DIR = "/tmp/odoo_parallel_slots"
DEFAULT_MULTI_SLOT_CAP = 16


def has_explicit_worker_count():
    """True when ODOO_TEST_WORKERS is explicitly set in the environment."""
    return bool((os.environ.get("ODOO_TEST_WORKERS") or "").strip())


def get_worker_count():
    """
    Number of parallel test workers. Defaults to ~80% of CPU cores (14 on an
    18-core Apple Silicon machine), clamped to [2, 32].

    Each test worker drives both a Python odoo-bin process and a PostgreSQL
    backend (plus headless Chrome during HttpCase tests). With the shared work
    queue keeping every worker busy until the end, running 100% of cores
    oversubscribes the CPU and PostgreSQL shared buffers: on an 18-core M5 Max
    (6 P-cores + 12 E-cores), the 6,302-test suite ran in 91.8 s (1,236 s
    summed worker time) at 14 workers versus 105.8 s (1,825 s summed, +48%
    contention) at 18 workers, and 97.6 s at 12 workers.
    """
    raw = (os.environ.get("ODOO_TEST_WORKERS") or "").strip()
    if raw:
        return int(raw)
    cores = multiprocessing.cpu_count()
    return min(32, max(2, round(cores * 0.8)))


def has_custom_state_dir():
    """True when ODOO_PARALLEL_STATE_DIR is explicitly set in the environment."""
    return bool((os.environ.get("ODOO_PARALLEL_STATE_DIR") or "").strip())


def get_state_dir():
    """
    Directory for per-slot runtime state (clone state JSON, timing stats JSON,
    and per-run worker temporary directories).

    Reads ODOO_PARALLEL_STATE_DIR and creates it when customized; defaults to
    /tmp when unset or empty.
    """
    raw = (os.environ.get("ODOO_PARALLEL_STATE_DIR") or "").strip()
    if not raw:
        return DEFAULT_STATE_DIR
    state_dir = os.path.expanduser(raw)
    os.makedirs(state_dir, exist_ok=True)
    return state_dir


def get_coord_dir():
    """
    Shared directory for cross-slot POSIX flock coordination files.

    Reads ODOO_PARALLEL_COORD_DIR (default /tmp/odoo_parallel_slots). Kept
    distinct from ODOO_PARALLEL_STATE_DIR so isolated slots still coordinate
    their combined worker counts.
    """
    raw = (os.environ.get("ODOO_PARALLEL_COORD_DIR") or "").strip()
    return os.path.expanduser(raw) if raw else DEFAULT_COORD_DIR


def get_lock_file():
    """
    Optional path to a shared POSIX flock file that strictly serializes full
    parallel test suites (ODOO_PARALLEL_LOCK_FILE). Returns None when unset.
    """
    raw = (os.environ.get("ODOO_PARALLEL_LOCK_FILE") or "").strip()
    return os.path.expanduser(raw) if raw else None


def get_multi_slot_cap():
    """
    Maximum workers per slot when two or more parallel runs overlap and
    ODOO_TEST_WORKERS is not explicitly set (ODOO_PARALLEL_MULTI_SLOT_CAP,
    default 16).
    """
    raw = (os.environ.get("ODOO_PARALLEL_MULTI_SLOT_CAP") or "").strip()
    if raw:
        try:
            return max(1, int(raw))
        except ValueError:
            pass
    return DEFAULT_MULTI_SLOT_CAP


def get_parallel_mode():
    """
    When to engage parallel mode:
      auto   — parallel if more than 1 test class (default)
      always — force parallel even for single class (for debugging the runner)
      never  — disable parallel, run sequentially as normal
    """
    return os.environ.get("ODOO_TEST_PARALLEL", "auto")


def get_clone_prefix():
    """Database name prefix for worker clones. {db} is replaced with the base db name."""
    return os.environ.get("ODOO_TEST_CLONE_PREFIX", "{db}-worker-")


def reuse_clones():
    """
    Whether to keep clone databases between runs and reuse them when the
    base DB schema, XML IDs, and module versions have not changed.
    Defaults to True — saves ~9s on repeated runs. Set to false to
    always create fresh clones.
    """
    return os.environ.get("ODOO_TEST_REUSE_CLONES", "true").lower() not in ("false", "0", "no")


def keep_clones():
    """Legacy alias — reuse_clones supersedes this."""
    return reuse_clones()
