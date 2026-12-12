---
sync_to_knowledge: false
---
# Odoo 19 Portal — Security Model for Logged-in Portal Users

Reference for logged-in Odoo 19 portal users: identity groups (`base.group_portal`), `portal.wizard`, `auth_signup`, model ACLs (`ir.model.access`), record rules (`ir.rule`), and controller `sudo()` safety.

> Odoo 19 Community developer reference (anchored to `~/odoo/odoo19/addons` `file:line`).
> Companion portal references: [Architecture](portal-architecture.md) · [Access Tokens](portal-access-tokens.md) · [Views & Forms](portal-views-and-forms.md) · [Controllers](portal-controllers.md) · [Branding & Interactions](portal-branding-and-interactions.md).

This section covers the security model for **authenticated portal users** — real `res.users` records in the `base.group_portal` group who log in with their own credentials. This is distinct from anonymous access via signed `access_token` links (the `portal.mixin` token path). For a logged-in portal user, access is governed by the classic Odoo two-layer permission stack: **`ir.model.access` (model-level ACL/CRUD)** gated below **`ir.rule` (per-record row filtering)**. Controllers add a third, programmatic layer on top.

> **Source-tree note.** In Odoo 19 the *base* addon lives under `odoo/addons/base/...` (e.g. `odoo/addons/base/security/base_groups.xml`, `odoo/addons/base/models/res_users.py`), while the rest of community addons live under `addons/...`. Watch the `odoo/` prefix on base paths.

### 1. The three identity groups: portal vs internal vs public

All three are plain `res.groups` defined in base. The key difference is what they imply and what record rules / menus target them.

| Group | XML id | Implies | Sees backend (`/odoo`)? | Typical use |
|---|---|---|---|---|
| Internal User | `base.group_user` | "home menu" access; almost every app group implies it | Yes | Employees |
| Portal | `base.group_portal` | Nothing (deliberately empty) | No — redirected away from `/odoo` | Customers, vendors, external collaborators with a login |
| Public | `base.group_public` | Nothing | No | The single anonymous website user; automated/guest |

`base.group_portal` is intentionally a near-empty group. From `odoo/addons/base/security/base_groups.xml:78-82`:

```xml
<record model="res.groups" id="group_portal">
    <field name="name">Role / Portal</field>
    <field name="comment">Portal members have specific access rights (such as record rules and restricted menus).
        They usually do not belong to the usual Odoo groups.</field>
</record>
```

It does **not** imply `group_user`, so a portal user gets none of the app-level groups and therefore none of the internal menus/apps. `group_user` is the group whose comment is literally "Access to the home menu" (`odoo/addons/base/security/base_groups.xml:42-46`). A portal user has no access to the web client menus at all.

Membership is tested with helpers on `res.users` (`odoo/addons/base/models/res_users.py:1165-1175`):

```python
def _is_internal(self):
    self.ensure_one()
    return self.sudo().has_group('base.group_user')

def _is_portal(self):
    self.ensure_one()
    return self.sudo().has_group('base.group_portal')

def _is_public(self):
    self.ensure_one()
    return self.sudo().has_group('base.group_public')
```

(There is also `_is_system()` for `base.group_system` immediately below, at `:1177`.)

**Login redirect.** Because a portal user is not internal, they are bounced away from the backend. `_get_login_redirect_url` (`addons/web/controllers/utils.py:231-237`):

```python
def _get_login_redirect_url(uid, redirect=None):
    """ Decide if user requires a specific post-login redirect, e.g. for 2FA, or if they are
    fully logged and can proceed to the requested URL
    """
    if request.session.uid:  # fully logged
        return redirect or ('/odoo' if is_user_internal(request.session.uid)
                            else '/web/login_successful')
```

Internal users land on `/odoo`; everyone else (portal/public) lands on `/web/login_successful`, from which portal users navigate to their `/my/*` self-service pages. `is_user_internal` (`addons/web/controllers/utils.py:250-251`) just calls `user._is_internal()`.

**Template user.** New portal users are cloned from a template user that carries exactly the portal group (`odoo/addons/base/security/base_groups.xml:97-109`):

```xml
<record id="template_portal_user_id" model="res.users">
    <field name="name">Portal User Template</field>
    <field name="login">portaltemplate</field>
    <field name="active" eval="False"/>
    <field name="group_ids" eval="[Command.set([ref('base.group_portal')])]"/>
    <field name="signature" /> <!-- Needed for avoiding the _compute_signature triggering on each update -->
</record>
<record id="default_template_user_config" model="ir.config_parameter">
    <field name="key">base.template_portal_user_id</field>
    <field name="value" ref="template_portal_user_id"/>
</record>
```

The clone is performed by `res.users._create_user_from_template`, which lives in **`addons/auth_signup/models/res_users.py:111-113`** (not in base). It resolves the template from the `base.template_portal_user_id` config parameter:

```python
def _create_user_from_template(self, values):
    template_user_id = literal_eval(self.env['ir.config_parameter'].sudo().get_param('base.template_portal_user_id', 'False'))
    template_user = self.browse(template_user_id)
    if not template_user.exists():
        raise ValueError(_('Signup: invalid template user'))
    ...
```

### 2. Granting portal access — the `portal.wizard` flow

The "Grant portal access" action on a contact opens the `portal.wizard` / `portal.wizard.user` transient models (`addons/portal/wizard/portal_wizard.py`). The wizard models themselves are writable only by Contact Creators (`base.group_partner_manager`), per `addons/portal/security/ir.model.access.csv` (the same CSV also grants the `portal.share` wizard to that group):

```csv
access_portal_share,access.portal.share,model_portal_share,base.group_partner_manager,1,1,1,0
access_portal_wizard,access.portal.wizard,model_portal_wizard,base.group_partner_manager,1,1,1,0
access_portal_wizard_user,access.portal.wizard.user,model_portal_wizard_user,base.group_partner_manager,1,1,1,0
```

`_default_partner_ids` (`portal_wizard.py:23-30`) collects the selected partner plus its child contacts (`type in ('contact', 'other')`). One `portal.wizard.user` row is created per contact via the stored compute `_compute_user_ids`.

**`action_grant_access`** (`portal_wizard.py:133-165`) is the core. It:
1. asserts the email is valid and unique (`_assert_user_email_uniqueness`),
2. raises a `UserError` if the contact is already portal or internal (`if self.is_portal or self.is_internal:`),
3. creates a `res.users` if the partner has none, then
4. forces the user into the portal group and out of the public group, and
5. fires the signup/invitation email:

```python
group_portal = self.env.ref('base.group_portal')
group_public = self.env.ref('base.group_public')

self._update_partner_email()
user_sudo = self.user_id.sudo()

if not user_sudo:
    # create a user if necessary and make sure it is in the portal group
    company = self.partner_id.company_id or self.env.company
    user_sudo = self.sudo().with_company(company.id)._create_user()

# users whose access was revoked used to be assigned to the public group
user_sudo.write({'active': True, 'group_ids': [(4, group_portal.id), (3, group_public.id)]})
# prepare for the signup process
user_sudo.partner_id.signup_prepare()

self.with_context(active_test=True)._send_email()
```

User creation goes through the template (`_create_user`, `portal_wizard.py:207-217`), passing `no_reset_password=True` so Odoo does not also fire the standard reset mail — the wizard sends its own:

```python
def _create_user(self):
    return self.env['res.users'].with_context(no_reset_password=True)._create_user_from_template({
        'email': email_normalize(self.email),
        'login': email_normalize(self.email),
        'partner_id': self.partner_id.id,
        'company_id': self.env.company.id,
        'company_ids': [(6, 0, self.env.company.ids)],
    })
```

**The invitation email** uses the `auth_signup.portal_set_password_email` template and `signup_prepare()` to mint a signup token (`_send_email`, `portal_wizard.py:219-233`):

```python
template = self.env.ref('auth_signup.portal_set_password_email')
...
partner = self.user_id.sudo().partner_id
partner.signup_prepare()
template.with_context(dbname=self.env.cr.dbname, lang=lang,
    welcome_message=self.wizard_id.welcome_message,
    medium='portalinvite').send_mail(self.user_id.id, force_send=True)
```

**Revoking** (`action_revoke_access`, `portal_wizard.py:167-187`) archives (`active=False`) the user, **keeps them in `group_portal`** (not public), and clears `signup_type` so the signup link can no longer be used:

```python
# Remove the sign up token, so it can not be used
self.partner_id.sudo().signup_type = None

user_sudo = self.user_id.sudo()

if user_sudo and user_sudo._is_portal():
    user_sudo.write({'active': False})
```

Note: a previously-internal archived user is detected by `_compute_group_details` (`portal_wizard.py:116-131`), which sets `is_internal=True`. Because `action_grant_access` raises if `self.is_internal`, such a user **cannot** be re-used as portal via this wizard (the comment in the compute says reuse "should be done via settings").

### 3. `auth_signup` b2b vs b2c and the email signup token

`res.config.settings.auth_signup_uninvited` (`addons/auth_signup/models/res_config_settings.py:13-20`) controls whether *uninvited* visitors may create their own account:

```python
auth_signup_uninvited = fields.Selection(
    selection=[
        ('b2b', 'On invitation'),
        ('b2c', 'Free sign up'),
    ],
    string='Customer Account',
    default='b2c',
    config_parameter='auth_signup.invitation_scope')
```

| Value | Label | Behaviour |
|---|---|---|
| `b2b` | On invitation | Self-signup blocked; users only get accounts via an invitation link carrying a partner-bound token (e.g. the portal wizard email). |
| `b2c` | Free sign up | The `/web/signup` page is open; anyone can create an account. |

> **Two different defaults.** The *settings field* defaults to `'b2c'` (`res_config_settings.py:19`), but if the config parameter has never been written, the *runtime getter* `_get_signup_invitation_scope` falls back to `'b2b'` (`addons/auth_signup/models/res_users.py:87-89`). So an installation that never touched the setting behaves as "On invitation":

```python
@api.model
def _get_signup_invitation_scope(self):
    return self.env['ir.config_parameter'].sudo().get_param('auth_signup.invitation_scope', 'b2b')
```

The gate is enforced in `_signup_create_user` (`addons/auth_signup/models/res_users.py:91-102`):

```python
@api.model
def _signup_create_user(self, values):
    """ signup a new user using the template user """
    # check that uninvited users may sign up
    if 'partner_id' not in values:
        if self._get_signup_invitation_scope() != 'b2c':
            raise SignupError(_('Signup is not allowed for uninvited users'))
    if values.get('email') and self.with_context(active_test=False).search_count(
            self._get_email_domain(values['email']), limit=1):
        raise UserError(_("Another user is already registered using this email address."))
    return self._create_user_from_template(values)
```

So an **invited** signup (token bound to a `partner_id`, as produced by the portal wizard's `signup_prepare()`) always works regardless of b2b/b2c, because `partner_id` is present in `values`. Only `partner_id`-less ("uninvited") signups are blocked in b2b mode.

### 4. `ir.model.access` (ACL) — model-level CRUD for portal

Business addons grant `base.group_portal` narrow, usually **read-only** model access, then layer record rules on top. Example from `addons/account/security/ir.model.access.csv:41-42`:

```csv
access_account_invoice_portal,account.move.portal,account.model_account_move,base.group_portal,1,0,0,0
access_account_invoice_line_portal,account.move.line.portal,account.model_account_move_line,base.group_portal,1,0,0,0
```

A supporting/lookup model gets a global portal read ACL with no restricting rule because it is non-sensitive — e.g. `addons/account/security/ir.model.access.csv:105`:

```csv
access_account_payment_term_portal,account.payment.term,model_account_payment_term,base.group_portal,1,0,0,0
```

And `addons/sale/security/ir.model.access.csv:28,35`:

```csv
access_sale_order_portal,sale.order.portal,sale.model_sale_order,base.group_portal,1,0,0,0
access_sale_order_line_portal,sale.order.line.portal,sale.model_sale_order_line,base.group_portal,1,0,0,0
```

The four trailing columns are `perm_read,perm_write,perm_create,perm_unlink`. Portal CRUD is almost always `1,0,0,0` (read-only). ACL is the **floor**: if a portal user has no ACL line for a model, record rules never even get evaluated — the access is denied outright with an `AccessError`.

### 5. `ir.rule` (record rules) — the `commercial_partner_id` pattern

ACL says "portal can read account.move"; the record rule then restricts **which** moves. The canonical filter is *records linked to the user's commercial partner*.

**account.move (invoices)** — `addons/account/security/account_security.xml:247-252`:

```xml
<record id="account_invoice_rule_portal" model="ir.rule">
    <field name="name">Portal Personal Account Invoices</field>
    <field name="model_id" ref="account.model_account_move"/>
    <field name="domain_force">[('state', 'not in', ('cancel', 'draft')), ('move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')), ('partner_id','child_of',[user.commercial_partner_id.id])]</field>
    <field name="groups" eval="[(4, ref('base.group_portal'))]"/>
</record>
```

Note it also hides drafts/cancelled and limits to invoice-type moves. The parallel line rule (`account_invoice_line_rule_portal`, `:254-259`) walks the relation via `move_id` and uses `parent_state` for the state filter.

**sale.order** — `addons/sale/security/ir_rules.xml:24-33`:

```xml
<record id="sale_order_rule_portal" model="ir.rule">
    <field name="name">Portal Personal Quotations/Sales Orders</field>
    <field name="model_id" ref="sale.model_sale_order"/>
    <field name="domain_force">[('partner_id','child_of',[user.commercial_partner_id.id])]</field>
    <field name="groups" eval="[(4, ref('base.group_portal'))]"/>
    <field name="perm_unlink" eval="True"/>
    <field name="perm_write" eval="True"/>
    <field name="perm_read" eval="True"/>
    <field name="perm_create" eval="False"/>
</record>
```

(The portal user gets write/unlink on `sale.order` here so they can edit/cancel their own quotations; the matching ACL is still `1,0,0,0` — see the warning in step 5 of the checklist about keeping ACL and rule `perm_*` flags in mind.)

**project.task** — `addons/project/security/project_security.xml:200-217` uses the follower (`message_partner_ids`) sharing pattern instead of `partner_id`, because a task isn't "owned" by a customer; visibility is by being a follower of the task or a (non-limited) project collaborator:

```xml
<record id="project_task_rule_portal" model="ir.rule">
    <field name="name">Project/Task: portal users: can only see a task if he's a collaborator of the project and a follower of the task</field>
    <field name="model_id" ref="project.model_project_task"/>
    <field name="domain_force">[
        ('project_id.privacy_visibility', 'in', ['invited_users', 'portal']),
        ('active', '=', True),
        '|',
            ('message_partner_ids', 'child_of', [user.partner_id.commercial_partner_id.id]),
            ('project_id.collaborator_ids', 'any', [
                ('partner_id', '=', user.partner_id.id),
                ('limited_access', '=', False),
            ]),
    ]</field>
    <field name="perm_read" eval="True"/>
    <field name="perm_write" eval="False"/>
    <field name="perm_create" eval="False"/>
    <field name="perm_unlink" eval="False"/>
    <field name="groups" eval="[(4, ref('base.group_portal'))]"/>
</record>
```

#### The two sharing patterns

| Pattern | Domain idiom | When to use |
|---|---|---|
| **Ownership** | `('partner_id','child_of',[user.commercial_partner_id.id])` | Document *belongs to* a customer (invoice, sale order). The customer + all their child contacts can see it. |
| **Follower sharing** | `('message_partner_ids','child_of',[user.partner_id.commercial_partner_id.id])` | Document is shared per-recipient by adding the partner as a follower (chatter subscription). Used for tasks/projects. |

**Why `commercial_partner_id` / `child_of`.** A company often has many contact persons, each potentially a portal user. `commercial_partner_id` is the top-level company partner; `child_of` matches that partner *and all descendants*. So any portal user belonging to "Acme Corp" sees all of Acme's invoices/orders, regardless of which individual contact the document was addressed to. This is the standard B2B sharing semantics. (Note the small idiom difference: the account/sale rules reference `user.commercial_partner_id.id` directly, while the project rules use `user.partner_id.commercial_partner_id.id` — both resolve to the same commercial partner.)

**`message_partner_ids`** is the computed set of follower partners on a record (`addons/mail/models/mail_thread.py:142-146`), derived from `message_follower_ids` (`_compute_message_partner_ids`, `:170-172`):

```python
message_partner_ids = fields.Many2many(
    'res.partner', string='Followers (Partners)',
    compute='_compute_message_partner_ids',
    inverse='_inverse_message_partner_ids',
    search='_search_message_partner_ids', ...)
```

So a follower-based portal rule matches whenever the portal user's partner has been **subscribed** (`message_subscribe`) to the record.

`user.commercial_partner_id`, `user.partner_id` (and `company_ids`) are the variables available inside portal `domain_force` expressions.

> **Caveat on the `portal.share` wizard.** A common assumption is "the portal share wizard makes the recipient a follower, which satisfies the follower rule." That is **not** what `addons/portal/wizard/portal_share.py` does. The wizard does **not** call `message_subscribe`; instead `action_send_mail` (`:98-110`) calls `_send_public_link`/`_send_signup_link` (`:60-96`), which `message_post_with_source(...)` an email carrying either a tokened public access-URL (`_get_share_url(redirect=True, pid=...)`) or a per-partner signup link. So `portal.share` grants access through the **access_token / signup token** path, not by mutating `message_partner_ids`. To make the *follower* record rule match you must actually add the partner as a follower (e.g. via the chatter "Add followers" / `message_subscribe`).

### 6. `sudo()` in controllers vs record rules — and why controllers must still check

Logged-in portal users access data through `/my/*` controllers. There is a deliberate tension:

- **Record rules** apply automatically to any ORM call made *as the portal user*. They are the safety net for normal navigation.
- **Controllers frequently call `sudo()`** to read related data the portal user has no ACL for (e.g. journal config, company data, report rendering internals). `sudo()` **bypasses both ACL and record rules**.

Because `sudo()` disables the rules, a portal controller must **re-enforce access explicitly** before sudo-reading a record. The canonical helper is `_document_check_access` (`addons/portal/controllers/portal.py:961-980`):

```python
def _document_check_access(self, model_name, document_id, access_token=None):
    """Check if current user is allowed to access the specified record.
    ...
    :return: expected record, SUDOED, with SUPERUSER context
    :raise MissingError: record not found in database, might have been deleted
    :raise AccessError: current user isn't allowed to read requested document (and no valid token was given)
    """
    document = request.env[model_name].browse([document_id])
    document_sudo = document.with_user(SUPERUSER_ID).exists()
    if not document_sudo:
        raise MissingError(_("This document does not exist."))
    try:
        document.check_access('read')          # <-- runs AS the user: ACL + record rules
    except AccessError:
        if not access_token or not document_sudo.access_token or not consteq(document_sudo.access_token, access_token):
            raise
    return document_sudo
```

The pattern is precise:
1. `document.check_access('read')` is called **without** sudo, so it evaluates the portal user's ACL + ir.rule. For a logged-in portal user, *this is the check that enforces the `commercial_partner_id` rule.* (In Odoo 19 the single-mode signature is `check_access(operation)`; it raises `AccessError` on denial.)
2. Only if that fails does it fall back to comparing an anonymous `access_token` (the signed-link path) using a constant-time compare (`consteq`, imported from `odoo.tools` at `portal.py:13`).
3. It returns a **sudo** recordset (`with_user(SUPERUSER_ID)`) so the controller can then freely read related fields for rendering.

Consumer example — `addons/account/controllers/portal.py:153-158`:

```python
@http.route(['/my/invoices/<int:invoice_id>'], type='http', auth="public", website=True)
def portal_my_invoice_detail(self, invoice_id, access_token=None, report_type=None, download=False, **kw):
    try:
        invoice_sudo = self._document_check_access('account.move', invoice_id, access_token)
    except (AccessError, MissingError):
        return request.redirect('/my')
```

> These page-rendering portal routes use `type='http'` (they return HTML, not RPC payloads), with `auth="public"` so both logged-in portal users *and* anonymous token holders hit the same endpoint. The v19 `type='jsonrpc'` idiom (which replaced the old `type='json'`) applies to RPC endpoints, not to these `/my/*` HTML pages.

**Takeaway:** never `sudo().browse(id)` raw user-supplied ids in a portal controller and render them. Always funnel through `_document_check_access` (or an equivalent explicit `check_access` / partner-ownership check) first, *then* use the returned sudo recordset. The record rule alone does not protect you once a controller drops into sudo.

### 7. Checklist — expose model X safely to logged-in portal users

1. **Add a read-only ACL line** in `ir.model.access.csv` for `base.group_portal`, normally `perm_read=1` and all others `0`:
   ```csv
   access_x_portal,x.portal,model_x,base.group_portal,1,0,0,0
   ```
   Without this, no rule is even consulted.

2. **Add a restricting `ir.rule`** targeting `base.group_portal` with `groups eval="[(4, ref('base.group_portal'))]"`. Choose the ownership or follower pattern:
   - Ownership: `[('partner_id','child_of',[user.commercial_partner_id.id])]`
   - Follower sharing: `[('message_partner_ids','child_of',[user.partner_id.commercial_partner_id.id])]`
   Exclude drafts/sensitive states in the domain as `account.move` does.

3. **For x2many/line/child models**, add a parallel ACL + rule that walks the relation (e.g. `[('move_id.partner_id','child_of',[user.commercial_partner_id.id])]`, like `account_invoice_line_rule_portal`). The portal user reads lines through the parent.

4. **In the `/my/...` controller**, route through `_document_check_access('x', record_id, access_token)` before any sudo read. Catch `(AccessError, MissingError)` and redirect to `/my`. Use the returned sudo record for rendering only.

5. **Never grant write/create/unlink** to `base.group_portal` unless a genuine portal edit feature requires it (`sale.order` grants `perm_write`/`perm_unlink` *on the record rule* for quotation editing; if you do, set the matching `perm_*` flags on the rule as in `sale_order_rule_portal`, and remember the ACL must also permit the operation).

6. **Sharing UX**: to let a back-office user expose one record to an external partner, either (a) send a tokened/signup link via the `portal.share` wizard (token path — no rule change needed), or (b) actually **subscribe** the partner as a follower (`message_subscribe`) so the follower-based rule matches. Don't widen the rule's base domain.

7. **Lookup/reference models** the portal page needs (currencies, payment terms, products) get a *global* portal read ACL with no record rule, as long as they hold no sensitive per-customer data.

### Key files

| File | Purpose | Anchor |
|---|---|---|
| `odoo/addons/base/security/base_groups.xml` | Defines `group_portal`, `group_public`, `group_user`, portal template user | `:78`, `:87`, `:42`, `:97-109` |
| `odoo/addons/base/models/res_users.py` | `_is_portal/_is_internal/_is_public/_is_system` helpers | `:1165-1179` |
| `addons/auth_signup/models/res_users.py` | `_create_user_from_template`, `_get_signup_invitation_scope`, `_signup_create_user` gate | `:111-113`, `:87-89`, `:91-102` |
| `addons/portal/wizard/portal_wizard.py` | Grant/revoke portal access, create user, send invitation email | `:133` (grant), `:167` (revoke), `:207` (`_create_user`), `:219` (`_send_email`) |
| `addons/portal/security/ir.model.access.csv` | ACL for the wizard + share models (`group_partner_manager`) | `:2-4` |
| `addons/portal/controllers/portal.py` | `_document_check_access` — enforce access before sudo | `:961-980` |
| `addons/portal/wizard/portal_share.py` | Share a single record via tokened/signup link (NOT follower subscription) | `:60-110` |
| `addons/auth_signup/models/res_config_settings.py` | `auth_signup_uninvited` b2b/b2c setting | `:13-20` |
| `addons/account/security/account_security.xml` | Portal invoice/line record rules (`commercial_partner_id` pattern) | `:247-259` |
| `addons/account/security/ir.model.access.csv` | Portal read ACL for `account.move` / line (+ payment term lookup `:105`) | `:41-42` |
| `addons/sale/security/ir_rules.xml` | Portal `sale.order`/line rules (with rule-level write/unlink) | `:24-40` |
| `addons/sale/security/ir.model.access.csv` | Portal read ACL for `sale.order` / line | `:28`, `:35` |
| `addons/project/security/project_security.xml` | Portal task rule (follower / `message_partner_ids` sharing) | `:200-217` |
| `addons/account/controllers/portal.py` | Example controller using `_document_check_access` | `:153-158` |
| `addons/web/controllers/utils.py` | Login redirect: portal → `/web/login_successful`, internal → `/odoo`; `is_user_internal` | `:231-237`, `:250-251` |
| `addons/mail/models/mail_thread.py` | `message_partner_ids` follower field used by portal sharing rules | `:142-146`, `:170-172` |
