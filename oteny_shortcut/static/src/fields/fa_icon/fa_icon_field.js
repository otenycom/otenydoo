/** @odoo-module **/

import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { SelectMenu } from "@web/core/select_menu/select_menu";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

import { getFontAwesomeIcons, resolveShortcutIcon } from "./fa_icons";

/**
 * A searchable chooser for a Char field that holds an icon name, used with
 * widget="fa_icon".
 *
 * Why it exists: the Shortcut Icon of a saved Favorite was a free text field,
 * so setting it meant knowing the icon names by heart and spelling them right.
 * A typo shows no icon and says nothing about why. The chooser offers every
 * Material Symbols icon bundled in Odoo 20 and searches them by name (and
 * common legacy Font Awesome aliases).
 *
 * New selections store the bare Material Symbols name (for example "schedule").
 * Legacy Font Awesome values already stored in ``ir.filters`` records (such as
 * "fa-clock-o" or "fa fa-check") are mapped to their Material Symbols name so
 * they keep rendering cleanly.
 */
export class FaIconField extends Component {
    static template = "oteny_shortcut.FaIconField";
    static components = { SelectMenu };
    props = useProps({ ...standardFieldProps });

    setup() {
        this.icons = getFontAwesomeIcons();
        this.knownClasses = new Set(this.icons.map((icon) => icon.value));
    }

    /**
     * The resolved icon name the record holds. Legacy Font Awesome values
     * ("fa-clock-o", "fa fa-check") map to their Material Symbols equivalent;
     * an unknown string stays as-is so the user can see and clear it.
     */
    get iconClass() {
        return resolveShortcutIcon(this.props.record.data[this.props.name]);
    }

    /**
     * The icons to choose from. A value the loaded stylesheets do not know (an
     * old typo, or a class of a font this database does not load) is put in
     * front of them, so that the chooser still shows what the record holds and
     * the person can clear it, instead of the field looking empty.
     */
    get choices() {
        const current = this.iconClass;
        if (current && !this.knownClasses.has(current)) {
            return [{ value: current, label: current }, ...this.icons];
        }
        return this.icons;
    }

    isKnown(iconClass) {
        return this.knownClasses.has(iconClass);
    }

    onSelect(value) {
        this.props.record.update({ [this.props.name]: value || false });
    }
}

export const faIconField = {
    component: FaIconField,
    displayName: _t("Font Awesome Icon"),
    supportedTypes: ["char"],
};

registry.category("fields").add("fa_icon", faIconField);
