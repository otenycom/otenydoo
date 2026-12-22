"""Seed short_name on the five standard riverflow teams when still blank."""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

STANDARD_TEAM_SHORT_NAMES = (
    ("riverflow.team_logistics", "Ops"),
    ("riverflow.team_hr", "HR"),
    ("riverflow.team_planning", "Plan"),
    ("riverflow.team_finance", "Fin"),
    ("riverflow.team_sales", "Sales"),
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    updated = 0
    for xml_id, short_name in STANDARD_TEAM_SHORT_NAMES:
        team = env.ref(xml_id, raise_if_not_found=False)
        if team and not team.short_name:
            team.short_name = short_name
            updated += 1
    _logger.info("riverflow 19.0.2.42 (from %s): seeded short_name on %d standard team(s)", version, updated)
