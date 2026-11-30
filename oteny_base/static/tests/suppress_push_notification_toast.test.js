import { describe, expect, test } from "@odoo/hoot";
import { wrapSubscribePush } from "@oteny_base/webclient/suppress_push_notification_toast";

// Verify oteny_base suppresses mail's sticky "Failed to enable push notifications"
// toast when _subscribePush fails, runs subscription normally, and restores
// client.notification afterwards.

describe.current.tags("desktop");

test("suppresses push notification failure toast and restores notification service", async () => {
    const addedNotifications = [];
    const originalNotification = {
        add(message, options) {
            addedNotifications.push({ message, options });
        },
    };
    let subscribeCalls = 0;
    const client = {
        notification: originalNotification,
        async _subscribePush(attempt = 1) {
            subscribeCalls += 1;
            this.notification.add("Registration failed - push service not available", {
                title: "Failed to enable push notifications",
                type: "danger",
                sticky: true,
            });
            return attempt;
        },
    };

    wrapSubscribePush(client);
    const result = await client._subscribePush(2);

    expect(result).toBe(2);
    expect(subscribeCalls).toBe(1);
    expect(addedNotifications).toHaveLength(0);
    expect(client.notification).toBe(originalNotification);
});

test("no-ops cleanly when mail is not installed and _subscribePush is absent", () => {
    const client = { notification: { add() {} } };
    wrapSubscribePush(client);
    expect(client._subscribePush).toBe(undefined);
});
