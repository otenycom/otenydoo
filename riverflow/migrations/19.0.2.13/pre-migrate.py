"""Preserve stored columns and clear stale cached views when four business-layer
fields move out of riverflow to rivercreds and crewradar:
- riverflow.workflow.auto_complete_state_id -> rivercreds
- riverflow.state.requires_onboarding_credentials -> rivercreds
- riverflow.state.show_state_in_crew_planning -> crewradar
- riverflow.state.counts_as_active_employment -> crewradar

Reassigning the ir_model_data ownership of each ir.model.fields row before
riverflow reloads keeps _process_end from dropping the column even if riverflow
upgrades before its downstream module. Removing the stale cached child views
prevents view validation errors while riverflow loads before downstream modules
recreate their inherited views.
"""

import logging

_logger = logging.getLogger(__name__)

MOVED_FIELDS = [
    ("field_riverflow_workflow__auto_complete_state_id", "rivercreds"),  # customer-template: allow
    ("field_riverflow_state__requires_onboarding_credentials", "rivercreds"),  # customer-template: allow
    ("field_riverflow_state__show_state_in_crew_planning", "crewradar"),  # customer-template: allow
    ("field_riverflow_state__counts_as_active_employment", "crewradar"),  # customer-template: allow
]

STALE_VIEWS = [
    ("rivercreds", "riverflow_state_view_form_rivercreds"),  # customer-template: allow
    ("crewradar", "riverflow_state_view_form_inherit"),  # customer-template: allow
    ("crewradar", "riverflow_state_view_list_inherit"),  # customer-template: allow
    ("crewradar", "crewradar_workflow_view_form"),  # customer-template: allow
]


def migrate(cr, version):
    for xml_name, target_module in MOVED_FIELDS:
        cr.execute(
            """
            UPDATE ir_model_data imd
               SET module = %s
             WHERE imd.module = 'riverflow'
               AND imd.model = 'ir.model.fields'
               AND imd.name = %s
               AND EXISTS (
                   SELECT 1
                     FROM ir_module_module m
                    WHERE m.name = %s
                      AND m.state IN ('installed', 'to upgrade', 'to install')
               )
               AND NOT EXISTS (
                   SELECT 1
                     FROM ir_model_data existing
                    WHERE existing.module = %s
                      AND existing.name = %s
               )
            """,
            (target_module, xml_name, target_module, target_module, xml_name),
        )
        if cr.rowcount:
            _logger.info(
                "riverflow 19.0.2.8: reassigned %s from riverflow to %s",
                xml_name,
                target_module,
            )

    # Collect the listed stale views and any views inheriting from them,
    # deepest-first so inherit_id ON DELETE RESTRICT is respected.
    cr.execute(
        """
        WITH RECURSIVE target_views AS (
            SELECT d.res_id AS id, 0 AS depth
              FROM ir_model_data d
              JOIN ir_ui_view v ON v.id = d.res_id
             WHERE d.model = 'ir.ui.view'
               AND (d.module, d.name) IN %s
            UNION ALL
            SELECT child.id, tv.depth + 1
              FROM ir_ui_view child
              JOIN target_views tv ON child.inherit_id = tv.id
        )
        SELECT id, MAX(depth) AS max_depth
          FROM target_views
         GROUP BY id
         ORDER BY max_depth DESC
        """,
        (tuple(STALE_VIEWS),),
    )
    view_ids = [row[0] for row in cr.fetchall()]
    for view_id in view_ids:
        cr.execute("DELETE FROM ir_ui_view WHERE id = %s", (view_id,))
        cr.execute(
            "DELETE FROM ir_model_data WHERE model = 'ir.ui.view' AND res_id = %s",
            (view_id,),
        )
    if view_ids:
        _logger.info(
            "riverflow 19.0.2.8: removed %d stale cached view(s) for recreation by downstream modules",
            len(view_ids),
        )
