/** @odoo-module **/

import { Field } from "@web/views/fields/field";
import { patch } from "@web/core/utils/patch";

function isFieldValueEmpty(field, record, name) {
    if ("isEmpty" in field) {
        return Boolean(field.isEmpty(record, name));
    }
    const value = record.data[name];
    const fieldType = record.fields[name]?.type;
    if (fieldType === "many2many" || fieldType === "one2many") {
        return !value || value.count === 0;
    }
    if (fieldType === "html") {
        if (!value) {
            return true;
        }
        const raw = String(value);
        const text = raw.replace(/<[^>]*>/g, "").replace(/&nbsp;/g, "").trim();
        return !text && !/<(img|iframe|video|audio|hr|table)\b/i.test(raw);
    }
    return !value;
}

/**
 * Marks editable blank fields with `o_editable_empty` (and `o_required_empty`
 * when also required) so CSS shows a quiet 1px bottom border on blank optional
 * fields and a 2px brand border on blank required fields, while populated
 * fields keep Odoo's native borderless look. Odoo's own `o_field_empty` is
 * only set on read-only fields (and hides them with `display: none`).
 * Uses each field descriptor's own `isEmpty(record, name)` when present, so
 * e.g. `0` on an integer/float field counts as filled, and handles StaticList
 * (`many2many`/`one2many`) and `Markup` (`html`) values that are truthy even
 * when empty.
 */
patch(Field.prototype, {
    get classNames() {
        const classNames = super.classNames;
        if (!classNames.o_readonly_modifier && !classNames.o_field_invalid) {
            const { name, record } = this.props;
            if (isFieldValueEmpty(this.field, record, name)) {
                classNames.o_editable_empty = true;
                if (classNames.o_required_modifier) {
                    classNames.o_required_empty = true;
                }
            }
        }
        return classNames;
    },
});
