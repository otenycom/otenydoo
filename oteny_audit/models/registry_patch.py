import logging

from odoo import SUPERUSER_ID
from odoo.api import Environment
from odoo.orm.registry import Registry

_logger = logging.getLogger(__name__)

# Keep a reference to the original _signal_changes method
_original_signal_changes = Registry._signal_changes


def _signal_changes_and_run_audit(self, cr, names):
    """
    Monkey-patched version of Registry._signal_changes to run the audit setup.

    In Odoo 20, Registry.signal_changes() was replaced by
    Registry._signal_changes(cr, names), invoked inside Transaction.committing()
    while holding the registry lock and before the transaction commits.

    The setup is scheduled via cr.postcommit only when 'registry' is signaled
    and the registry has finished loading (module installation or updates),
    avoiding needless runs on every server restart or worker boot and avoiding
    locks or uncommitted-read visibility issues with the committing cursor.
    """
    _original_signal_changes(self, cr, names)

    if (
        "registry" in names
        and self.loaded
        and not getattr(self, "_audit_actions_setup_done", False)
        and "oteny.audit.log" in self
    ):

        def _run_audit_setup():
            if getattr(self, "_audit_actions_setup_done", False):
                return
            self._audit_actions_setup_done = True
            try:
                _logger.info("Registry changed; running audit action setup.")
                with self.cursor() as setup_cr:
                    env = Environment(setup_cr, SUPERUSER_ID, {})
                    env["oteny.audit.log"].install_for_all_models_action()
                    _logger.info("Audit action setup completed successfully.")
            except Exception:
                _logger.error(
                    "Failed to run audit action setup after registry change.",
                    exc_info=True,
                )

        cr.postcommit.add(_run_audit_setup)


# Apply the monkey-patch
Registry._signal_changes = _signal_changes_and_run_audit
