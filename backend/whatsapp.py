"""WhatsApp Cloud API messaging: signed webhook receiver, encrypted message store and send endpoints.

Inbound messages and delivery statuses arrive on WEBHOOK_PATH and are authenticated by Meta's
X-Hub-Signature-256 header. Message text, names and phone numbers are encrypted at rest; only
SHA-256 digests of identifiers are kept for matching.
"""
from __future__ import annotations
import asyncio, hashlib, hmac, json, re, secrets
import httpx
from fastapi import Request, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ConfigDict
from .core import digest, now
from . import providers as P

WEBHOOK_PATH = '/api/webhooks/whatsapp'
MAX_WEBHOOK = 3 * 1024 * 1024        # Meta's documented maximum payload size
WINDOW = 24 * 3600                   # customer service window for free-form replies
RANK = {'unconfirmed': 0, 'accepted': 1, 'sent': 2, 'delivered': 3, 'read': 4, 'played': 5}
META_ERRORS = {
    131047: ('window_closed', 'The 24-hour reply window is closed. Send an approved template instead.'),
    131026: ('undeliverable', 'WhatsApp could not deliver to this recipient.'),
    131030: ('recipient_not_allowed', 'A test number can only message verified recipients. Add this recipient in API Setup.'),
    131042: ('billing_required', 'Add or fix the payment method on the WhatsApp account.'),
    130429: ('rate_limited', 'WhatsApp throughput limit reached. Wait and try again.'),
    131056: ('rate_limited', 'Too many messages to this recipient. Wait and try again.'),
    132000: ('template_params', 'The number of variables does not match the template.'),
    132001: ('template_missing', 'That template and language were not found or are not approved.'),
    190: ('authorization_rejected', 'The access token expired or was revoked. Reconnect this number.'),
}


class Reply(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=4096)


class TemplateSend(BaseModel):
    model_config = ConfigDict(extra='forbid')
    thread_id: str = Field(default='', max_length=64)
    to: str = Field(default='', max_length=30)
    template: str = Field(pattern=r'^[a-z0-9_]{1,512}$')
    language: str = Field(pattern=r'^[A-Za-z_]{2,15}$')
    params: list[str] = Field(default_factory=list, max_length=20)
    opt_in: bool = False


def _dict(value):
    return value if isinstance(value, dict) else {}


def _dicts(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _text(value, limit=200):
    return value[:limit] if isinstance(value, str) else ''


def normalise_phone(raw):
    """Digits in international format. Local Bangladesh mobiles (01XXXXXXXXX) get the 880 prefix."""
    digits = re.sub(r'[\s()+\-.]', '', raw or '')
    if re.fullmatch(r'01[3-9]\d{8}', digits):
        digits = '88' + digits
    return digits if re.fullmatch(r'[1-9]\d{7,14}', digits) else ''


def render(message):
    """A short, safe text form of any inbound message type. Media is never downloaded."""
    kind = _text(message.get('type'), 40) or 'unknown'
    body = _dict(message.get(kind))
    if kind == 'text':
        out = _text(body.get('body'), 4096)
    elif kind == 'button':
        out = _text(body.get('text'), 4096)
    elif kind == 'interactive':
        reply = _dict(body.get('button_reply')) or _dict(body.get('list_reply'))
        out = _text(reply.get('title'), 4096) or '[interactive reply]'
    elif kind in ('image', 'video', 'document'):
        out = f'[{kind}] ' + (_text(body.get('caption'), 1000) or _text(body.get('filename')))
    elif kind == 'audio':
        out = '[voice message]'
    elif kind == 'sticker':
        out = '[sticker]'
    elif kind == 'location':
        out = f"[location] {_text(body.get('name'))} {body.get('latitude', '')},{body.get('longitude', '')}"
    elif kind == 'contacts':
        out = '[contact card]'
    elif kind == 'reaction':
        out = f"[reaction] {_text(body.get('emoji'), 20)}"
    elif kind == 'system':
        out = '[system] ' + _text(body.get('body'), 500)
    else:
        out = '[unsupported message]'
    return kind, out.strip()


def _advances(current, new):
    if new == 'failed':
        return current not in ('delivered', 'read', 'played')
    if current == 'failed':
        return False
    return RANK.get(new, -1) > RANK.get(current, -1)


def register(app, cfg, db, session, csrf, own, fail):
    def app_secret():
        return cfg.env('WHATSAPP_APP_SECRET') or cfg.env('META_CLIENT_SECRET')

    def webhook_state():
        return {'url': cfg.public_url + WEBHOOK_PATH,
                'verify_token_configured': bool(cfg.env('WHATSAPP_VERIFY_TOKEN')),
                'signing_secret_configured': bool(app_secret()),
                'api_version_configured': bool(re.fullmatch(r'v\d{1,3}\.\d{1,2}', cfg.env('META_GRAPH_VERSION')))}

    # ───────────── storage ─────────────
    def upsert_contact(c, conn_id, user_id, phone='', bsuid='', name='', username=''):
        ph = digest(phone) if phone else None
        bh = digest(bsuid) if bsuid else None
        by_bsuid = c.execute('SELECT * FROM wa_contacts WHERE connection_id=? AND bsuid_hash=?', (conn_id, bh)).fetchone() if bh else None
        by_phone = c.execute('SELECT * FROM wa_contacts WHERE connection_id=? AND phone_hash=?', (conn_id, ph)).fetchone() if ph else None
        row = by_bsuid or by_phone
        fresh = {'phone': phone, 'bsuid': bsuid, 'name': name, 'username': username}
        if not row:
            cid = secrets.token_hex(16)
            # last_message starts at 0; the caller sets it from the message saved in this same transaction.
            c.execute('INSERT INTO wa_contacts(id,connection_id,user_id,phone_hash,bsuid_hash,sealed,last_inbound,last_message,unread) VALUES(?,?,?,?,?,?,NULL,0,0)',
                      (cid, conn_id, user_id, ph, bh, cfg.encrypt(fresh)))
            return cid
        data = cfg.decrypt(row['sealed'])
        # The same person was first known by phone only and later by BSUID: merge the two threads.
        if by_bsuid and by_phone and by_bsuid['id'] != by_phone['id']:
            data = {**cfg.decrypt(by_phone['sealed']), **{k: v for k, v in data.items() if v}}
            c.execute('UPDATE wa_messages SET contact_id=? WHERE contact_id=?', (row['id'], by_phone['id']))
            c.execute('UPDATE wa_contacts SET unread=unread+?,last_inbound=NULLIF(MAX(COALESCE(last_inbound,0),?),0),last_message=MAX(last_message,?) WHERE id=?',
                      (by_phone['unread'], by_phone['last_inbound'] or 0, by_phone['last_message'], row['id']))
            c.execute('DELETE FROM wa_contacts WHERE id=?', (by_phone['id'],))
        data.update({k: v for k, v in fresh.items() if v})
        c.execute('UPDATE wa_contacts SET phone_hash=COALESCE(?,phone_hash),bsuid_hash=COALESCE(?,bsuid_hash),sealed=? WHERE id=?',
                  (ph, bh, cfg.encrypt(data), row['id']))
        return row['id']

    def store_inbound(c, conn, message, profiles):
        wamid = _text(message.get('id'), 256)
        phone = _text(message.get('from'), 32)
        bsuid = _text(message.get('from_user_id'), 200)
        if not wamid or not (phone or bsuid):
            return
        profile = next((p for p in profiles if (phone and p.get('wa_id') == phone) or (bsuid and p.get('user_id') == bsuid)), {})
        info = _dict(profile.get('profile'))
        contact = upsert_contact(c, conn['id'], conn['user_id'], phone, bsuid, _text(info.get('name')), _text(info.get('username')))
        kind, text = render(message)
        try:
            stamp = min(int(message.get('timestamp')), now() + 300)
        except (TypeError, ValueError):
            stamp = now()
        added = c.execute('INSERT OR IGNORE INTO wa_messages(id,contact_id,connection_id,wamid,direction,kind,status,sealed,error_code,created_at) VALUES(?,?,?,?,?,?,?,?,NULL,?)',
                          (secrets.token_hex(16), contact, conn['id'], wamid, 'in', kind, 'received', cfg.encrypt({'text': text}), stamp)).rowcount
        if not added:
            return                                    # Meta retries deliveries; ignore duplicates
        if kind == 'system':
            c.execute('UPDATE wa_contacts SET last_message=MAX(last_message,?) WHERE id=?', (stamp, contact))
        else:
            c.execute('UPDATE wa_contacts SET unread=unread+1,last_inbound=MAX(COALESCE(last_inbound,0),?),last_message=MAX(last_message,?) WHERE id=?',
                      (stamp, stamp, contact))

    def apply_status(c, conn_id, status):
        wamid = _text(status.get('id'), 256)
        value = status.get('status')
        if not wamid or value not in ('sent', 'delivered', 'read', 'played', 'failed'):
            return
        errors = _dicts(status.get('errors'))
        code = str(errors[0].get('code'))[:20] if errors and isinstance(errors[0].get('code'), int) else None
        row = c.execute("SELECT id,status FROM wa_messages WHERE connection_id=? AND wamid=? AND direction='out'", (conn_id, wamid)).fetchone()
        if row:
            if _advances(row['status'], value):
                c.execute('UPDATE wa_messages SET status=?,error_code=? WHERE id=?', (value, code, row['id']))
            return
        # The status can arrive before the send call has returned; keep it until the message is recorded.
        early = c.execute('SELECT status FROM wa_orphan_status WHERE connection_id=? AND wamid=?', (conn_id, wamid)).fetchone()
        if not early or _advances(early['status'], value):
            c.execute('INSERT INTO wa_orphan_status VALUES(?,?,?,?,?) ON CONFLICT(connection_id,wamid) DO UPDATE SET status=excluded.status,error_code=excluded.error_code',
                      (conn_id, wamid, value, code, now()))

    def ingest(payload):
        for entry in _dicts(payload.get('entry')):
            for change in _dicts(entry.get('changes')):
                if change.get('field') != 'messages':
                    continue
                value = _dict(change.get('value'))
                phone_id = _text(_dict(value.get('metadata')).get('phone_number_id'), 40)
                if not phone_id:
                    continue
                with db.open(True) as c:
                    owners = c.execute("SELECT id,user_id FROM connections WHERE provider='whatsapp' AND external_id=?", (phone_id,)).fetchall()
                    for conn in owners:
                        for message in _dicts(value.get('messages')):
                            store_inbound(c, conn, message, _dicts(value.get('contacts')))
                        for status in _dicts(value.get('statuses')):
                            apply_status(c, conn['id'], status)

    def message_view(row):
        return {'id': row['id'], 'direction': row['direction'], 'kind': row['kind'], 'status': row['status'],
                'error_code': row['error_code'], 'created_at': row['created_at'], 'text': cfg.decrypt(row['sealed'])['text']}

    def contact_view(row):
        data = cfg.decrypt(row['sealed'])
        phone = data.get('phone') or ''
        name = data.get('name') or (('@' + data['username']) if data.get('username') else '') or (('+' + phone) if phone else 'WhatsApp user')
        expires = row['last_inbound'] + WINDOW if row['last_inbound'] else None
        return {'id': row['id'], 'connection_id': row['connection_id'], 'name': name, 'phone': phone, 'unread': row['unread'],
                'last_message_at': row['last_message'], 'window_expires_at': expires, 'window_open': bool(expires and expires > now())}

    # ───────────── provider calls ─────────────
    def number(connection_id, user_id):
        row = own(connection_id, user_id)
        if row['provider'] != 'whatsapp':
            fail('not_found', 'WhatsApp number not found in this workspace.', 404)
        return row, cfg.decrypt(row['sealed'])

    def thread(thread_id, user_id):
        with db.open() as c:
            row = c.execute('SELECT * FROM wa_contacts WHERE id=? AND user_id=?', (thread_id, user_id)).fetchone()
        if not row:
            fail('not_found', 'Conversation not found in this workspace.', 404)
        return row

    async def graph(row, method, path, token, **kw):
        version = P.version(cfg)
        unknown = P.ProviderError('delivery_unknown', 'WhatsApp did not confirm the request. Check the chat before retrying.')
        try:
            async with asyncio.timeout(25):
                response = await app.state.http.request(method, f'https://graph.facebook.com/{version}/{path}', headers=P.bearer(token), **kw)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise P.ProviderError('provider_unavailable', 'Cannot reach WhatsApp. Nothing was sent.') from None
        except (httpx.HTTPError, TimeoutError):
            raise unknown from None
        if response.status_code >= 500:
            raise unknown
        try:
            data = response.json() if len(response.content) <= 2_000_000 else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise P.ProviderError('invalid_response', 'WhatsApp returned an unreadable response.')
        if response.status_code >= 400 or data.get('error'):
            code = _dict(data.get('error')).get('code')
            if code in META_ERRORS:
                error = P.ProviderError(*META_ERRORS[code])
            elif response.status_code in (401, 403) or code in (10, 200):
                error = P.ProviderError('authorization_rejected', 'WhatsApp rejected access. Check the token permissions.')
            else:
                suffix = f' (Meta error {code})' if isinstance(code, int) else ''
                error = P.ProviderError('provider_error', 'WhatsApp did not accept this request' + suffix + '.')
            if error.code == 'authorization_rejected':
                with db.open() as c:
                    c.execute("UPDATE connections SET status='needs_reconnect',error_code=? WHERE id=?", (error.code, row['id']))
            raise error
        return data

    async def deliver(row, creds, user_id, phone, bsuid, message, kind, shown):
        """Send one message, then record it. An unconfirmed send is recorded as such, never as success."""
        recipient = {'to': phone} if phone else {'recipient': bsuid}
        body = {'messaging_product': 'whatsapp', 'recipient_type': 'individual', **recipient, **message}
        wamid, status, warning, data = None, 'accepted', None, {}
        try:
            data = await graph(row, 'POST', f"{creds['phone_id']}/messages", creds['token'], json=body)
        except P.ProviderError as error:
            if error.code != 'delivery_unknown':
                db.event(user_id, 'whatsapp_send_failed:' + error.code, 'whatsapp', row['id'])
                raise
            status, warning = 'unconfirmed', error.message
        if status == 'accepted':
            ids = _dicts(data.get('messages'))
            wamid = _text(ids[0].get('id'), 256) if ids else ''
            if not wamid:
                raise P.ProviderError('invalid_response', 'WhatsApp did not return a message ID.')
        echo = (_dicts(data.get('contacts')) or [{}])[0]
        with db.open(True) as c:
            if not c.execute('SELECT 1 FROM connections WHERE id=?', (row['id'],)).fetchone():
                fail('not_found', 'The number was removed while sending.', 404)
            # WhatsApp's canonical wa_id is what later webhooks use, so prefer it over what was typed.
            contact = upsert_contact(c, row['id'], user_id, _text(echo.get('wa_id'), 32) or phone, bsuid or _text(echo.get('user_id'), 200))
            mid = secrets.token_hex(16)
            c.execute('INSERT INTO wa_messages(id,contact_id,connection_id,wamid,direction,kind,status,sealed,error_code,created_at) VALUES(?,?,?,?,?,?,?,?,NULL,?)',
                      (mid, contact, row['id'], wamid, 'out', kind, status, cfg.encrypt({'text': shown}), now()))
            early = c.execute('SELECT * FROM wa_orphan_status WHERE connection_id=? AND wamid=?', (row['id'], wamid)).fetchone() if wamid else None
            if early:
                c.execute('UPDATE wa_messages SET status=?,error_code=? WHERE id=?', (early['status'], early['error_code'], mid))
                c.execute('DELETE FROM wa_orphan_status WHERE connection_id=? AND wamid=?', (row['id'], wamid))
            c.execute('UPDATE wa_contacts SET last_message=? WHERE id=?', (now(), contact))
            saved = c.execute('SELECT * FROM wa_messages WHERE id=?', (mid,)).fetchone()
        return {'thread_id': contact, 'message': message_view(saved), 'warning': warning}

    async def fetch_templates(row, creds):
        data = await graph(row, 'GET', f"{creds['waba_id']}/message_templates", creds['token'],
                           params={'fields': 'name,status,language,components', 'limit': 200})
        out = []
        for item in _dicts(data.get('data')):
            if item.get('status') != 'APPROVED':
                continue
            body, supported = '', True
            for part in _dicts(item.get('components')):
                kind = str(part.get('type', '')).upper()
                if kind == 'BODY':
                    body = _text(part.get('text'), 1100)
                elif kind == 'HEADER' and (part.get('format', 'TEXT') != 'TEXT' or '{{' in str(part.get('text', ''))):
                    supported = False
                elif kind == 'BUTTONS' and any('{{' in str(b.get('url', '')) or b.get('type') in ('COPY_CODE', 'OTP', 'FLOW') for b in _dicts(part.get('buttons'))):
                    supported = False
            names = set(re.findall(r'\{\{\s*([^}\s]+)\s*\}\}', body))
            if any(not n.isdigit() for n in names):
                supported = False
            out.append({'name': _text(item.get('name'), 512), 'language': _text(item.get('language'), 20), 'body': body,
                        'variables': len(names), 'supported': supported})
        return out

    # ───────────── webhook ─────────────
    @app.get(WEBHOOK_PATH)
    async def verify_webhook(request: Request):
        query = request.query_params
        expected = cfg.env('WHATSAPP_VERIFY_TOKEN')
        challenge = query.get('hub.challenge', '')
        if (not expected or query.get('hub.mode') != 'subscribe'
                or not hmac.compare_digest(query.get('hub.verify_token', '').encode(), expected.encode())
                or not re.fullmatch(r'[A-Za-z0-9_\-]{1,256}', challenge)):
            fail('verification_failed', 'Webhook verification failed.', 403)
        return PlainTextResponse(challenge)

    @app.post(WEBHOOK_PATH)
    async def receive(request: Request):
        key = app_secret()
        if not key:
            fail('setup_required', 'The webhook signing secret is not configured.', 503)
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_WEBHOOK:
                fail('request_too_large', 'Request exceeds the safety limit.', 413)
        expected = 'sha256=' + hmac.new(key.encode(), bytes(raw), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(request.headers.get('x-hub-signature-256', '').encode(), expected.encode()):
            fail('invalid_signature', 'Signature check failed.', 401)
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            fail('invalid_input', 'Expected a JSON object.', 400)
        if payload.get('object') == 'whatsapp_business_account':
            ingest(payload)
        if db.limit('prune:daily', 1, 86400):
            db.prune()
        return {'ok': True}

    # ───────────── workspace API ─────────────
    @app.get('/api/whatsapp/status')
    async def status(s=Depends(session)):
        with db.open() as c:
            rows = c.execute("SELECT id,name,status,error_code FROM connections WHERE user_id=? AND provider='whatsapp' ORDER BY created_at", (s['user_id'],)).fetchall()
        return {'numbers': [dict(r) for r in rows], 'webhook': webhook_state(), 'retention_days': db.retention_days}

    @app.post('/api/whatsapp/{connection_id}/subscribe')
    async def subscribe(connection_id: str, s=Depends(csrf)):
        row, creds = number(connection_id, s['user_id'])
        data = await graph(row, 'POST', f"{creds['waba_id']}/subscribed_apps", creds['token'])
        if not data.get('success'):
            raise P.ProviderError('provider_error', 'WhatsApp did not confirm the webhook subscription.')
        db.event(s['user_id'], 'whatsapp_webhooks_subscribed', 'whatsapp', row['id'])
        return {'ok': True}

    @app.get('/api/whatsapp/{connection_id}/templates')
    async def templates(connection_id: str, s=Depends(session)):
        if not db.limit('wa-templates:' + s['user_id'], 30, 300):
            fail('rate_limited', 'Wait before refreshing templates again.', 429)
        row, creds = number(connection_id, s['user_id'])
        return {'templates': await fetch_templates(row, creds)}

    @app.get('/api/whatsapp/{connection_id}/threads')
    async def threads(connection_id: str, s=Depends(session)):
        number(connection_id, s['user_id'])
        with db.open() as c:
            contacts = c.execute('SELECT * FROM wa_contacts WHERE connection_id=? AND user_id=? ORDER BY last_message DESC LIMIT 100', (connection_id, s['user_id'])).fetchall()
            out = []
            for contact in contacts:
                last = c.execute('SELECT sealed FROM wa_messages WHERE contact_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1', (contact['id'],)).fetchone()
                out.append({**contact_view(contact), 'preview': cfg.decrypt(last['sealed'])['text'][:120] if last else ''})
        return {'threads': out}

    @app.get('/api/whatsapp/threads/{thread_id}/messages')
    async def messages(thread_id: str, s=Depends(session)):
        contact = thread(thread_id, s['user_id'])
        with db.open() as c:
            rows = c.execute('SELECT * FROM (SELECT rowid AS n,* FROM wa_messages WHERE contact_id=? ORDER BY created_at DESC,rowid DESC LIMIT 200) ORDER BY created_at,n', (thread_id,)).fetchall()
        return {'thread': contact_view(contact), 'messages': [message_view(r) for r in rows]}

    @app.post('/api/whatsapp/threads/{thread_id}/read')
    async def mark_read(thread_id: str, s=Depends(csrf)):
        thread(thread_id, s['user_id'])
        with db.open() as c:
            c.execute('UPDATE wa_contacts SET unread=0 WHERE id=?', (thread_id,))
        return {'ok': True}

    def send_budget(user_id):
        if not db.limit('wa-send:' + user_id, 60, 60):
            fail('rate_limited', 'You are sending too quickly. Wait a minute.', 429)

    @app.post('/api/whatsapp/threads/{thread_id}/messages')
    async def reply(thread_id: str, body: Reply, s=Depends(csrf)):
        send_budget(s['user_id'])
        contact = thread(thread_id, s['user_id'])
        text = body.text.strip()
        if not text:
            fail('invalid_input', 'Write a message first.', 422)
        if not contact_view(contact)['window_open']:
            fail('window_closed', META_ERRORS[131047][1], 409)
        row, creds = number(contact['connection_id'], s['user_id'])
        data = cfg.decrypt(contact['sealed'])
        return await deliver(row, creds, s['user_id'], data.get('phone', ''), data.get('bsuid', ''),
                             {'type': 'text', 'text': {'preview_url': False, 'body': text}}, 'text', text)

    @app.post('/api/whatsapp/{connection_id}/templates/send')
    async def send_template(connection_id: str, body: TemplateSend, s=Depends(csrf)):
        send_budget(s['user_id'])
        row, creds = number(connection_id, s['user_id'])
        if not body.opt_in:
            fail('opt_in_required', 'Confirm that this customer opted in to receive business messages.')
        if body.thread_id:
            contact = thread(body.thread_id, s['user_id'])
            if contact['connection_id'] != connection_id:
                fail('not_found', 'Conversation not found for this number.', 404)
            data = cfg.decrypt(contact['sealed'])
            phone, bsuid = data.get('phone', ''), data.get('bsuid', '')
        else:
            phone, bsuid = normalise_phone(body.to), ''
            if not phone:
                fail('invalid_recipient', 'Enter the number with its country code, e.g. 8801712345678.')
        params = [p.strip() for p in body.params]
        if any(not p or len(p) > 1024 for p in params):
            fail('template_params', 'Every template variable needs a value up to 1024 characters.')
        # Re-read the approved template so the stored text matches what the customer receives.
        match = next((t for t in await fetch_templates(row, creds) if t['name'] == body.template and t['language'] == body.language), None)
        if not match or not match['supported']:
            fail('template_missing', META_ERRORS[132001][1])
        if len(params) != match['variables']:
            fail('template_params', META_ERRORS[132000][1])
        shown = re.sub(r'\{\{\s*(\d+)\s*\}\}', lambda m: params[int(m[1]) - 1] if 0 < int(m[1]) <= len(params) else m[0], match['body'])
        template = {'name': body.template, 'language': {'code': body.language}}
        if params:
            template['components'] = [{'type': 'body', 'parameters': [{'type': 'text', 'text': p} for p in params]}]
        return await deliver(row, creds, s['user_id'], phone, bsuid, {'type': 'template', 'template': template}, 'template', shown or body.template)
