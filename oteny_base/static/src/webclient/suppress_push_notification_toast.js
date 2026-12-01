import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

/**
 * Wrap client._subscribePush so Odoo's sticky "Failed to enable push
 * notifications" danger toast (and its Brave follow-up warning) raised by
 * mail's WebClient._subscribePush is silenced when pushManager.subscribe fails
 * (for example in browsers without Google Push Services, embedded webviews,
 * Brave, or networks blocking push endpoints). Push subscription still runs
 * normally on supported browsers and errors keep logging to console.warn.
 */
export function wrapSubscribePush(client) {
    if (typeof client._subscribePush !== "function") {
        return;
    }
    const originalSubscribePush = client._subscribePush.bind(client);
    client._subscribePush = async (...args) => {
        const originalNotification = client.notification;
        if (originalNotification) {
            client.notification = {
                ...originalNotification,
                add: () => {},
            };
        }
        try {
            return await originalSubscribePush(...args);
        } finally {
            client.notification = originalNotification;
        }
    };
}

patch(WebClient.prototype, {
    setup() {
        super.setup();
        wrapSubscribePush(this);
    },
});
