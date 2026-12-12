---
sync_to_knowledge: false
---
# Odoo 19 Portal — `portal.mixin` and Access-Token Security

Reference for `portal.mixin`, `access_token` share links, signed `(pid, hash)` URLs, notification email View buttons, concrete Odoo consumers, and the `portal.share` wizard.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Architecture](portal-architecture.md) · [Security & Users](portal-security-and-users.md) · [Views & Forms](portal-views-and-forms.md) · [Controllers](portal-controllers.md) · [Branding & Interactions](portal-branding-and-interactions.md).

Odoo's portal lets an external party (a customer, vendor, or any `res.partner`) open one specific business record — an invoice, sale order, task, purchase order — in a web page **without logging in**, by appending a secret `access_token` to the URL. The mechanism lives almost entirely in the `portal.mixin` abstract model plus a small set of controllers. This section dissects how the token is generated, stored, embedded in links, and validated, and how it differs from the *signed* `(pid, hash)` alternative used to authenticate a recipient in the chatter.

### `portal.mixin`: the abstract model

Defined in `addons/portal/models/portal_mixin.py:9`. A model becomes "portal-shareable" by inheriting it (`_inherit = ['portal.mixin', ...]`). The mixin contributes three fields:

```python
class PortalMixin(models.AbstractModel):
    _name = 'portal.mixin'
    _description = 'Portal Mixin'

    access_url = fields.Char(
        'Portal Access URL', compute='_compute_access_url',
        help='Customer Portal URL')
    access_token = fields.Char('Security Token', copy=False)

    # to display the warning from specific model
    access_warning = fields.Text("Access warning", compute="_compute_access_warning")
```
*(`portal_mixin.py:9-19`)*

| Field | Type | Stored | Purpose |
|---|---|---|---|
| `access_url` | Char, computed (`_compute_access_url`) | no | The front-end (portal) route for this record, e.g. `/my/invoices/42`. Default is `'#'`. |
| `access_token` | Char | **yes** | The shared secret. `copy=False` so duplicating a record never reuses the token. |
| `access_warning` | Text, computed | no | Optional banner shown on the share wizard / portal page (default `''`). |

Note: `access_token` is a plain stored `Char` — **one token per record**, not per recipient, with **no expiry field**. Whoever holds the link can read the record until the token is regenerated.

#### `_compute_access_url` / `_compute_access_warning`

Both are trivial defaults meant to be overridden per consuming model:

```python
def _compute_access_warning(self):
    for mixin in self:
        mixin.access_warning = ''

def _compute_access_url(self):
    for record in self:
        record.access_url = '#'
```
*(`portal_mixin.py:21-27`)*

#### `_portal_ensure_token` — lazy token generation

The token is **not** created on record creation; it is generated lazily the first time a share URL is built:

```python
def _portal_ensure_token(self):
    """ Get the current record access token """
    if not self.access_token:
        # we use a `write` to force the cache clearing otherwise `return self.access_token` will return False
        self.sudo().write({'access_token': str(uuid.uuid4())})
    return self.access_token
```
*(`portal_mixin.py:29-34`)*

Key facts:
- The token is a random `uuid.uuid4()` (~122 bits of entropy), stored as text.
- The `write` is done with `.sudo()` so a user with only read access can still trigger token creation (e.g. when notifying a customer).
- The comment about "force the cache clearing" is load-bearing: it does a `write` rather than a direct attribute assignment so the freshly written value is read back correctly.
- Calling it again returns the **same** token — it is stable per record until something resets it.

#### `_get_share_url` — building the link with token and/or signature

This is the central URL builder. It assembles query parameters that grant access:

```python
def _get_share_url(self, redirect=False, signup_partner=False, pid=None, share_token=True):
    self.ensure_one()
    if redirect:
        # model / res_id used by mail/view to check access on record
        params = {
            'model': self._name,
            'res_id': self.id,
        }
    else:
        params = {}
    if share_token and hasattr(self, 'access_token'):
        self.check_access('read')
        params['access_token'] = self._portal_ensure_token()
    if pid:
        params['pid'] = pid
        params['hash'] = self._sign_token(pid)
    if signup_partner and hasattr(self, 'partner_id') and self.partner_id:
        params.update(self.partner_id.signup_get_auth_param()[self.partner_id.id])

    return '%s?%s' % ('/mail/view' if redirect else self.access_url, url_encode(params))
```
*(`portal_mixin.py:36-67`)*

Behaviour:
- `redirect=True` → returns a `/mail/view?model=...&res_id=...&access_token=...` link. `/mail/view` is the public dispatcher (route `type='http', auth='public'`) in `addons/mail/controllers/mail.py:190` that decides where to send the user.
- `redirect=False` → returns the direct portal URL `access_url?access_token=...`.
- `share_token=True` adds the per-record `access_token` (after a `check_access('read')` guard so a user can't mint a token for a record they cannot read).
- `pid` (a partner id) adds a `pid` + `hash` pair (the signed alternative, see below). This authenticates *who* is opening the link so they can post in the chatter.
- `signup_partner=True` adds auth-signup parameters so an unregistered partner can create an account pre-filled.

#### `get_portal_url` — the convenience wrapper consumers call

```python
def get_portal_url(self, suffix=None, report_type=None, download=None, query_string=None, anchor=None):
    self.ensure_one()
    url = self.access_url + '%s?access_token=%s%s%s%s%s' % (
        suffix if suffix else '',
        self._portal_ensure_token(),
        '&report_type=%s' % report_type if report_type else '',
        '&download=true' if download else '',
        query_string if query_string else '',
        '#%s' % anchor if anchor else ''
    )
    return url
```
*(`portal_mixin.py:116-135`)*

This always appends the `access_token`. The associated portal route must honour the flags (`report_type`, `download`) for them to do anything. Example call: `invoice.get_portal_url(report_type='pdf', download=True)` yields `/my/invoices/42?access_token=<uuid>&report_type=pdf&download=true`.

#### `_get_access_action` — redirecting portal/share users to the front-end

When a *share* (portal) user, or a forced-website context, tries to open the record, the standard backend form is replaced by the online document:

```python
def _get_access_action(self, access_uid=None, force_website=False):
    self.ensure_one()
    user, record = self.env.user, self
    if access_uid:
        try:
            record.check_access('read')
        except exceptions.AccessError:
            return super(PortalMixin, self)._get_access_action(
                access_uid=access_uid, force_website=force_website)
        user = self.env['res.users'].sudo().browse(access_uid)
        record = self.with_user(user)
    if user.share or force_website:
        try:
            record.check_access('read')
        except exceptions.AccessError:
            if force_website:
                return {'type': 'ir.actions.act_url', 'url': record.access_url, 'target': 'self', 'res_id': record.id}
            else:
                pass
        else:
            return {'type': 'ir.actions.act_url', 'url': record._get_share_url(), 'target': 'self', 'res_id': record.id}
    return super(PortalMixin, self)._get_access_action(
        access_uid=access_uid, force_website=force_website)
```
*(`portal_mixin.py:69-106`)*

`user.share` is the flag distinguishing a lightweight portal user from an internal user. For share users (or `force_website=True`) this returns an `ir.actions.act_url` to the public page rather than the backend form.

`action_share` (`portal_mixin.py:108-114`) is an `@api.model` method that opens the **portal share wizard** via `self.env["ir.actions.actions"]._for_xml_id("portal.portal_share_action")`, injecting the `active_id`/`active_model` from context into the action context.

---

### How `access_token` works — the threat model

- **Per-record secret, not per-recipient.** A single `access_token` Char lives on the record. Every link sent for that record carries the *same* token. Anyone who obtains the link (forwarded email, browser history, proxy log) can read the record.
- **No expiry.** There is no timestamp/TTL on `access_token`. Revocation is only possible by clearing/regenerating it (writing a new value), which silently invalidates *all* previously shared links.
- **Constant-time comparison.** Validation always uses `odoo.tools.consteq` (a timing-safe compare) to prevent timing attacks on the token. See the validators below.
- **Random, unguessable.** `uuid.uuid4()` gives ~122 bits, so brute-forcing the token is infeasible.
- **Read-bypass only.** Holding the token bypasses ORM access rights for *reading* the record (and posting in its chatter, via the token-as-author path), not arbitrary write access.

The token is checked in two equivalent places:

**On direct portal routes** (`/my/invoices/<id>` etc.) via `_document_check_access`:
```python
def _document_check_access(self, model_name, document_id, access_token=None):
    document = request.env[model_name].browse([document_id])
    document_sudo = document.with_user(SUPERUSER_ID).exists()
    if not document_sudo:
        raise MissingError(_("This document does not exist."))
    try:
        document.check_access('read')
    except AccessError:
        if not access_token or not document_sudo.access_token or not consteq(document_sudo.access_token, access_token):
            raise
    return document_sudo
```
*(`addons/portal/controllers/portal.py:961-980`)*

**On the `/mail/view` dispatcher** via the portal override of `_redirect_to_record`:
```python
try:
    record_sudo.with_user(uid).check_access('read')
except AccessError:
    if record_sudo.access_token and access_token and consteq(record_sudo.access_token, access_token):
        record_action = record_sudo._get_access_action(force_website=True)
        if record_action['type'] == 'ir.actions.act_url':
            pid = kwargs.get('pid')
            hash = kwargs.get('hash')
            url = record_action['url']
            if pid and hash:
                ...  # forward pid+hash into the final portal url
            return request.redirect(url)
```
*(`addons/portal/controllers/mail.py:19-56`)*

In both, the logic is: *try normal access rights first; only if that fails, fall back to a constant-time token compare.* A logged-in user with real rights never needs the token. Note that `_redirect_to_record` resolves the acting user as `request.session.uid or request.env.ref('base.public_user').id`, so anonymous visitors are checked as the public user before the token fallback runs.

---

### The signed-access alternative: `pid` + `hash`

The `access_token` says "you may read this record". It does **not** say *who you are*. To let a recipient post a message in the record's portal chatter as a known partner, Odoo additionally signs a `(dbname, token, pid)` tuple with the database secret. This produces the `hash` query parameter paired with `pid` (the partner id).

#### `_sign_token` (in `addons/portal/models/mail_thread.py`)

```python
def _sign_token(self, pid):
    """Generate a secure hash for this record with the email of the recipient with whom the record have been shared."""
    self.ensure_one()
    # check token field exists
    if self._mail_post_token_field not in self._fields:
        raise NotImplementedError(_(
            "Model %(model_name)s does not support token signature, as it does not have %(field_name)s field.",
            model_name=self._name,
            field_name=self._mail_post_token_field))
    # sign token
    secret = self.env["ir.config_parameter"].sudo().get_param("database.secret")
    token = (self.env.cr.dbname, self[self._mail_post_token_field], pid)
    return hmac.new(secret.encode('utf-8'), repr(token).encode('utf-8'), hashlib.sha256).hexdigest()
```
*(`portal/models/mail_thread.py:65-82`)*

Properties:
- It is an **HMAC-SHA256** keyed by the server-side `database.secret` — the client cannot forge it without the secret.
- It binds the partner (`pid`), the record's token field value, and the database name. Because the token field value is part of the signed tuple, **regenerating `access_token` invalidates all outstanding `hash` values too**.
- `_mail_post_token_field` (default `'access_token'`, declared on the portal `mail.thread` override at `portal/models/mail_thread.py:13`) names the field used; a model can override it to sign against a different token field.

#### Validation: token vs `(pid, hash)`

Both validators live in `addons/portal/utils.py` and use constant-time compare:

```python
def validate_thread_with_hash_pid(thread, _hash, pid):
    if not _hash or not pid:
        return False
    pid = int(pid)
    if consteq(_hash, thread._sign_token(pid)):
        return True
    parent_sign_token = thread._portal_get_parent_hash_token(pid)
    return parent_sign_token and consteq(_hash, parent_sign_token)

def validate_thread_with_token(thread, token):
    return token and consteq(token, thread[thread._mail_post_token_field])
```
*(`portal/utils.py:6-17`)*

`get_portal_partner` resolves *which* partner is acting:
```python
def get_portal_partner(thread, _hash, pid, token):
    if validate_thread_with_hash_pid(thread, _hash, pid):
        return thread.env["res.partner"].sudo().browse(int(pid))
    if validate_thread_with_token(thread, token):
        if partner := thread._mail_get_partners()[thread.id][:1]:
            return partner
    return thread.env["res.partner"]
```
*(`portal/utils.py:20-26`)*

So: with `(pid, hash)` the actor is the *specific signed partner*; with a bare `token` the actor falls back to the record's default partner (e.g. the invoice customer, via `_mail_get_partners`). This is why the share wizard signs per-recipient links — each recipient posts under their own identity.

These plug into the generic mail-thread access resolver. The **base** `_get_thread_with_access` only grants access via real ACLs:

```python
@api.model
def _get_thread_with_access(self, thread_id, *, mode="read", **kwargs):
    # sanity check on kwargs
    allowed_params = self._get_allowed_access_params()
    if invalid := (set((kwargs or {}).keys()) - allowed_params):
        _logger.warning("Invalid access parameters to _get_thread_with_access: %s", invalid)
    thread = self.browse(thread_id)
    if thread.exists() and thread.sudo(False).with_context(
        allowed_company_ids=[]
    ).has_access(mode):
        return thread
    return self.browse()
```
*(`mail/models/mail_thread.py:5107-5118`)*

The **portal override** (`portal/models/mail_thread.py:96-103`) extends it to accept the token or the signed hash:

```python
@api.model
def _get_thread_with_access(self, thread_id, *, hash=None, pid=None, token=None, **kwargs):
    if thread := super()._get_thread_with_access(thread_id, hash=hash, pid=pid, token=token, **kwargs):
        return thread
    thread = self.browse(thread_id).sudo()
    if validate_thread_with_hash_pid(thread, hash, pid) or validate_thread_with_token(thread, token):
        return thread
    return self.browse()
```

The portal override of `_get_allowed_access_params` whitelists the new params, returning `super()._get_allowed_access_params() | {'hash', 'pid', 'token'}` (`portal/models/mail_thread.py:92-94`).

#### `_portal_get_parent_hash_token` — group sharing

The base hook returns `False` (`portal/models/mail_thread.py:84-90`). A record that can be shared *indirectly* through a parent (e.g. a task shared via its project) overrides it. `validate_thread_with_hash_pid` accepts the hash if it matches either the record's own signature **or** the parent's:

```python
# project/models/project_task.py:913-914
def _portal_get_parent_hash_token(self, pid):
    return self.project_id._sign_token(pid)
```

#### When is each used?

| Need | Use | Authenticated identity? |
|---|---|---|
| Let anyone with the link **read** the record / download its PDF | `access_token` | No — acts as record's default partner |
| Let a **specific recipient post in the chatter** as themselves | `pid` + `hash` (signed) | Yes — the signed `pid` |
| Let an **unregistered** partner create an account, pre-filled | auth_signup params (`signup_get_auth_param`) | Becomes a real user |

---

### The "View" button in notification emails: `_notify_get_recipients_groups`

When a record is emailed (e.g. an invoice sent to a customer), Odoo classifies recipients into *groups*; each group can carry a `button_access` URL that renders as the **"View <Document>"** button in the email layout. Portal injects a `portal_customer` group whose button contains a tokenized + signed link.

```python
def _notify_get_recipients_groups(self, message, model_description, msg_vals=False):
    groups = super()._notify_get_recipients_groups(message, model_description, msg_vals=msg_vals)
    if not self:
        return groups

    portal_enabled = isinstance(self, self.env.registry['portal.mixin'])
    if not portal_enabled:
        return groups

    customer = self._mail_get_partners(introspect_fields=False)[self.id]
    if customer:
        # sudo: mail.thread - user posting with read access should be able to create token ...
        access_token = self.sudo()._portal_ensure_token()
        local_msg_vals = dict(msg_vals or {})
        local_msg_vals['access_token'] = access_token
        local_msg_vals['pid'] = customer.id
        local_msg_vals['hash'] = self._sign_token(customer.id)
        local_msg_vals.update(customer.sudo().signup_get_auth_param()[customer.id])
        access_link = self._notify_get_action_link('view', **local_msg_vals)

        new_group = [
            ('portal_customer', lambda pdata: pdata['id'] == customer.id, {
                'active': True,
                'button_access': {'url': access_link},
                'has_button_access': True,
            })
        ]
    else:
        new_group = []

    # enable portal users that should have access through portal
    portal_group = next(group for group in groups if group[0] == 'portal')
    portal_group[2]['active'] = True
    portal_group[2]['has_button_access'] = True

    return new_group + groups
```
*(`portal/models/mail_thread.py:20-63`)*

A recipient-group entry is a 3-tuple: `(name, predicate(pdata) -> bool, options_dict)`. The `portal_customer` group's predicate matches only the record's customer partner; its `button_access.url` is the full tokenized+signed `/mail/view` link built by `_notify_get_action_link('view', ...)`.

#### `_notify_get_action_link` — assembling the link

```python
def _notify_get_action_link(self, link_type, **kwargs):
    """ Prepare link to an action: view document, follow document, ... """
    params = self._get_action_link_params(link_type, **kwargs)
    if link_type in ['view', 'unfollow']:
        base_link = '/mail/%s' % link_type
    elif link_type == 'controller':
        controller = kwargs.get('controller')
        base_link = '%s' % controller
    else:
        raise NotImplementedError(f'Invalid notification link type {link_type}')
    if link_type != 'view':
        token = self._encode_link(base_link, params)
        params['token'] = token
    link = '%s?%s' % (base_link, urls.url_encode(params, sort=True))
    if self:
        link = self[0].get_base_url() + link
    return link
```
*(`mail/models/mail_thread.py:4346-4366`)*

`_get_action_link_params` whitelists exactly the portal/signup params that may ride along:

```python
params.update({
    key: value
    for key, value in kwargs.items()
    if key in ('action', 'token', 'access_token', 'auth_signup_token',
               'auth_login', 'pid', 'hash')
})
```
*(`mail/models/mail_thread.py:4494-4499`)*

So the final email "View" link looks like (params are url-encoded with `sort=True`, hence alphabetical):
`/mail/view?access_token=<uuid>&auth_login=...&hash=<hmac>&model=account.move&pid=<pid>&res_id=<id>` — carrying both the read token *and* the signed identity.

#### `account.move`: `additional_intended_recipient` override

`account.move` adds a *second* group so that partners **manually added** as email recipients (CC-style, not the invoice's own customer) also get a working View button:

```python
def _notify_get_recipients_groups(self, message, model_description, msg_vals=False):
    groups = super()._notify_get_recipients_groups(message, model_description, msg_vals=msg_vals)
    self.ensure_one()
    if self.move_type != 'entry':
        local_msg_vals = dict(msg_vals or {})
        partner_ids = local_msg_vals.get('partner_ids', []) if 'partner_ids' in local_msg_vals else message.partner_ids.ids
        self._portal_ensure_token()
        access_link = self._notify_get_action_link('view', **local_msg_vals, access_token=self.access_token)

        button_access = {'url': access_link} if access_link else {}
        recipient_group = (
            'additional_intended_recipient',
            lambda pdata: pdata['id'] in partner_ids and pdata['id'] != self.partner_id.id and pdata['type'] != 'user',
            {'has_button_access': True, 'button_access': button_access}
        )
        groups.insert(0, recipient_group)
    return groups
```
*(`account/models/account_move.py:6317-6340`)*

The predicate matches recipients who are (a) in the message's partner list, (b) **not** the invoice's own `partner_id` (already covered by `portal_customer`), and (c) not internal users (`pdata['type'] != 'user'`). Note this link carries only `access_token` (no per-recipient `hash`), so these CC'd partners can *view* but post under the default partner identity. Inserting at index 0 gives it priority in group matching.

---

### Concrete consumers

All four follow the same recipe: `_inherit` includes `'portal.mixin'`, and `_compute_access_url` is overridden to point at the model's portal route.

**`account.move`** — `addons/account/models/account_move.py:74`
```python
_inherit = ['portal.mixin', 'mail.thread.main.attachment', 'mail.activity.mixin',
            'sequence.mixin', 'product.catalog.mixin', 'account.document.import.mixin']

# EXTENDS portal portal.mixin   (line 1954)
def _compute_access_url(self):
    super()._compute_access_url()
    for move in self.filtered(lambda move: move.is_invoice()):
        move.access_url = '/my/invoices/%s' % (move.id)
```
So `invoice.get_portal_url()` → `/my/invoices/42?access_token=<uuid>`, and `invoice._get_share_url(redirect=True)` → `/mail/view?access_token=<uuid>&model=account.move&res_id=42`. Only invoices (`is_invoice()` is truthy), not journal entries, get a portal URL. Account also force-flushes the token field in one edge case — to avoid a concurrent-update race when an OCR/IAP async callback fires while the notification email is being prepared (`account_move.py:4831-4832`: `self._portal_ensure_token(); self.flush_recordset(['access_token'])`).

**`sale.order`** — `addons/sale/models/sale_order.py:36,823-827`
```python
_inherit = ['portal.mixin', 'product.catalog.mixin', 'mail.thread', 'mail.activity.mixin',
            'utm.mixin', 'account.document.import.mixin']

def _compute_access_url(self):
    super()._compute_access_url()
    for order in self:
        order.access_url = f'/my/orders/{order.id}'
```

**`project.task`** — `addons/project/models/project_task.py:95,630-633,913`
```python
_inherit = [
    'portal.mixin',
    'mail.thread.cc',
    ...
]

def _compute_access_url(self):
    super()._compute_access_url()
    for task in self:
        task.access_url = f'/my/tasks/{task.id}'
```
Plus the parent-sharing hook `_portal_get_parent_hash_token` returning `self.project_id._sign_token(pid)` (`project_task.py:913-914`), so a task link can be validated against the project's signature.

**`purchase.order`** — `addons/purchase/models/purchase_order.py:23,201-204`
```python
_inherit = ['portal.mixin', 'product.catalog.mixin', 'mail.thread', 'mail.activity.mixin',
            'account.document.import.mixin']

def _compute_access_url(self):
    super(PurchaseOrder, self)._compute_access_url()
    for order in self:
        order.access_url = '/my/purchase/%s' % (order.id)
```

To make your own model portal-shareable in v19, the minimum recipe is therefore:
```python
class MyModel(models.Model):
    _name = 'my.model'
    _inherit = ['portal.mixin', 'mail.thread']  # mail.thread for chatter + notify groups

    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = f'/my/mymodels/{rec.id}'
```
and a portal controller route `/my/mymodels/<int:rec_id>` (`type='http'`) that calls `self._document_check_access('my.model', rec_id, access_token)` before rendering.

---

### The `portal.share` wizard

`addons/portal/wizard/portal_share.py:6` — a `TransientModel` (`_name = 'portal.share'`, `_description = 'Portal Sharing'`) letting a backend user share a record link with one or more external partners by email.

```python
class PortalShare(models.TransientModel):
    _name = 'portal.share'
    _description = 'Portal Sharing'

    res_model = fields.Char('Related Document Model', required=True)
    res_id = fields.Integer('Related Document ID', required=True)
    resource_ref = fields.Reference('_selection_target_model', 'Related Document', compute='_compute_resource_ref')
    partner_ids = fields.Many2many('res.partner', string="Recipients", required=True)
    note = fields.Text(help="Add extra content to display in the email")
    share_link = fields.Char(string="Link", compute='_compute_share_link')
    access_warning = fields.Text("Access warning", compute="_compute_access_warning")
```
*(`portal_share.py:6-30`)*

`default_get` pulls `active_model`/`active_id` from context and pre-computes a redirect share link (`portal_share.py:10-18`). `_compute_share_link` only produces a link for models that are actually `portal.mixin` instances (`portal_share.py:40-48`, guarded by `isinstance(res_model, self.pool['portal.mixin'])`).

Sending splits recipients into two paths:

```python
def action_send_mail(self):
    signup_enabled = self.env['ir.config_parameter'].sudo().get_param('auth_signup.invitation_scope') == 'b2c'
    if getattr(self.resource_ref, 'access_token', False) or not signup_enabled:
        partner_ids = self.partner_ids
    else:
        partner_ids = self.partner_ids.filtered(lambda x: x.user_ids)
    # if partner already user or record has access token send common link in batch to all user
    self._send_public_link(partner_ids)
    # when partner not user send individual mail with signup token
    self._send_signup_link(self.partner_ids - partner_ids)
    return {'type': 'ir.actions.act_window_close'}
```
*(`portal_share.py:98-110`)*

`_send_public_link` builds a **per-partner signed** link and posts the `portal.portal_share_template` message to each recipient:
```python
def _send_public_link(self, partners=None):
    if partners is None:
        partners = self.partner_ids
    for partner in partners:
        share_link = self.resource_ref.get_base_url() + self.resource_ref._get_share_url(redirect=True, pid=partner.id)
        ...
        self.resource_ref.message_post_with_source(
            'portal.portal_share_template',
            render_values={'partner': partner, 'note': self.note, 'record': self.resource_ref,
                'share_link': share_link, ...},
            subject=_("Invitation to access %s", self.resource_ref.display_name),
            subtype_xmlid='mail.mt_note',
            email_layout_xmlid='mail.mail_notification_light',
            partner_ids=partner.ids)
```
*(`portal_share.py:60-76`)*

Because it passes `pid=partner.id`, `_get_share_url` adds both the record `access_token` *and* a per-partner `hash`, so each recipient can both read the record and post in the chatter as themselves. `_send_signup_link` instead generates a signup URL via `partner._get_signup_url_for_action(action='/mail/view', res_id=self.res_id, model=self.res_model)[partner.id]` for partners who don't yet have a user account (`portal_share.py:78-96`).

The wizard is opened from any portal-mixin record via `action_share` (`portal_mixin.py:108-114`), which loads `portal.portal_share_action`.

---

### Version-19 notes

- The portal/mail controllers shown (`/mail/view`, `/mail/unfollow`, `/my/...`) are `type='http'` HTTP routes — unchanged idiom in v19. The chatter access path (`_get_thread_with_access`, `_get_allowed_access_params`) is the recent refactor that centralizes the `(pid, hash, token)` checks; if porting older code, route token validation through these methods + the `odoo/addons/portal/utils.py` helpers (`validate_thread_with_hash_pid`, `validate_thread_with_token`, `get_portal_partner`) rather than re-implementing `consteq` checks.
- All x2many writes in the wizard are simple recipient lists (`partner_ids=partner.ids`); if you extend it with structured x2many writes, use `Command.*` per v19 conventions.

### Key files

| File:line | Purpose |
|---|---|
| `addons/portal/models/portal_mixin.py:9-19` | `portal.mixin` model + `access_url`/`access_token`/`access_warning` fields |
| `addons/portal/models/portal_mixin.py:29-34` | `_portal_ensure_token` — lazy uuid4 token generation |
| `addons/portal/models/portal_mixin.py:36-67` | `_get_share_url` — builds token/pid/hash/signup link |
| `addons/portal/models/portal_mixin.py:116-135` | `get_portal_url` — convenience wrapper appending access_token |
| `addons/portal/models/portal_mixin.py:69-114` | `_get_access_action` / `action_share` |
| `addons/portal/models/mail_thread.py:13` | `_mail_post_token_field` default `'access_token'` |
| `addons/portal/models/mail_thread.py:20-63` | `_notify_get_recipients_groups` — `portal_customer` View-button group |
| `addons/portal/models/mail_thread.py:65-82` | `_sign_token` — HMAC-SHA256 over `(dbname, token, pid)` |
| `addons/portal/models/mail_thread.py:84-94` | `_portal_get_parent_hash_token` base + `_get_allowed_access_params` override |
| `addons/portal/models/mail_thread.py:96-103` | portal `_get_thread_with_access` accepting token or hash/pid |
| `addons/portal/utils.py:6-26` | `validate_thread_with_hash_pid`, `validate_thread_with_token`, `get_portal_partner` (consteq) |
| `addons/portal/controllers/portal.py:961-980` | `_document_check_access` — token fallback on portal routes |
| `addons/portal/controllers/mail.py:19-56` | `_redirect_to_record` — token validation + redirect on `/mail/view` |
| `addons/mail/controllers/mail.py:190-222` | `/mail/view` public dispatcher route (`type='http', auth='public'`) |
| `addons/mail/models/mail_thread.py:4346-4366` | `_notify_get_action_link` link assembly |
| `addons/mail/models/mail_thread.py:4484-4504` | `_get_action_link_params` whitelist (access_token, pid, hash, ...) |
| `addons/mail/models/mail_thread.py:5107-5118` | base `_get_thread_with_access` (ACL-only, `has_access(mode)`) |
| `addons/portal/wizard/portal_share.py:6-110` | `portal.share` wizard — share record link with external partners |
| `addons/account/models/account_move.py:74,1954-1958,6317-6340` | `account.move` consumer + `additional_intended_recipient` group |
| `addons/sale/models/sale_order.py:36,823-827` | `sale.order` consumer |
| `addons/project/models/project_task.py:95,630-633,913-914` | `project.task` consumer + parent hash token |
| `addons/purchase/models/purchase_order.py:23,201-204` | `purchase.order` consumer |
