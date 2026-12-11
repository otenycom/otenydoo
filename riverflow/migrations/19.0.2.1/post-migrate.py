"""Configure start-transition visibility and system bounce template visibility in riverflow."""

import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)

HIDDEN_START_TRANSITION_REFS = (
    "riverflow.trans_task_new_to_done",
    "riverflow.trans_review_new_to_not_started",
    "riverflow.trans_review_new_to_done",
    "riverflow.trans_arrange_1",
    "riverflow.trans_sn_initial",
    "riverflow.trans_taxi_initial_to_not_started",
    "riverflow.trans_train_initial_to_not_started",
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})

    hidden_count = 0
    for xml_id in HIDDEN_START_TRANSITION_REFS:
        transition = env.ref(xml_id, raise_if_not_found=False)
        if transition and transition.show_in_start_wizard:
            transition.show_in_start_wizard = False
            hidden_count += 1

    bounce_tpl = env.ref("riverflow.template_service_review_email_bounce", raise_if_not_found=False)
    if bounce_tpl and bounce_tpl.picker_visibility != "hidden":
        bounce_tpl.picker_visibility = "hidden"

    _logger.info(
        "riverflow 19.0.2.1: hid %d start transitions from New/Add Service and hid review_email_bounce template",
        hidden_count,
    )
