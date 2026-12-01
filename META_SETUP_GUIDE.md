# MakAgent — Facebook, Instagram, WhatsApp setup (step by step)

**Domain:** `https://makagent.maktechgroup.com` · **Meta docs check:** 1 December 2026 · **Latest Graph API:** `v27.0`
Meta-r dashboard-er menu-r naam bodlate pare.

> App Secret, access token, password kokhono chat / Git / screenshot-e diben na.

## Age ei 3 ta kotha

| Channel | Nijer business-er jonno | Onno client-der jonno |
|---|---|---|
| WhatsApp | App Review **lage na** (Direct Developer, Standard Access) | Business Verification + App Review + Tech Provider |
| Messenger | Standard Access-e sudhu app-e role thaka manusher message ase. **Real customer-er jonno Advanced Access + App Review lage** | Same |
| Instagram | Same as Messenger | Same |

- Webhook pete app **Publish (Live)** korte hoy. Publish korte verified business lagte pare.
- Tai shuru korun **WhatsApp** diye.

---

## Step 1 — Account ar business (apni, ajkei)

- [ ] Personal Facebook account-e 2FA on
- [ ] business.facebook.com → **Business Portfolio** (apnar Full control)
- [ ] Security Centre → **Start verification**: legal name, address, phone, website; chaile trade license / incorporation paper upload. 14 working day porjonto lagte pare
- [ ] developers.facebook.com → developer registration
- [ ] Company **Facebook Page**
- [ ] Instagram account → **Professional (Business)** → oi Page-er sathe link
- [ ] Instagram → Settings → Messages and story replies → Message controls → Connected tools → **Allow access to messages** on
- [ ] WhatsApp-er jonno **notun ekta number** (SMS/call receive kore, kono WhatsApp app-e use hocche na)
- [ ] Test-er jonno apnar personal WhatsApp number
- [ ] International card (WhatsApp billing)

## Step 2 — Meta app toiri

developers.facebook.com → My Apps → **Create App**

- [ ] App name `MakAgent`, contact email
- [ ] Use case: **Connect with customers through WhatsApp**
- [ ] Use case: **Engage with customers on Messenger from Meta**
  - Ek app-e duita add korte na dile WhatsApp-er jonno alada app banan
- [ ] Business Portfolio connect

**App settings → Basic**

| Field | Value |
|---|---|
| App domains | `makagent.maktechgroup.com` |
| Privacy Policy URL | `https://makagent.maktechgroup.com/privacy` |
| Terms URL | `https://makagent.maktechgroup.com/terms` |
| Data deletion instructions URL | `https://makagent.maktechgroup.com/data-deletion` |
| App icon | 1024×1024, Meta-r logo chara |
| Category, contact email | company-r |

- [ ] Developer / tester role-e teammate-der add korun

## Step 3 — WhatsApp (code chara-i test kora jay)

1. [ ] Use case → Customize → **API Setup**: WhatsApp Business (Messaging) account select/create
2. [ ] Temporary token generate → Meta-r test number theke nijer number-e message pathan → reply din
3. [ ] Nijer business number **add + OTP verify**, display name din
4. [ ] Business Settings → **System users** → Add
5. [ ] Assign assets: app (Manage app) + WhatsApp account (Manage), dutoi Full control
6. [ ] Generate token, permission: `business_management`, `whatsapp_business_messaging`, `whatsapp_business_management`
7. [ ] Safe jaygay rakhun: **token**, **WABA / Messaging account ID**, **Phone number ID**
8. [ ] WhatsApp account-e payment method add

**Khoroch (1 October 2026 theke):** customer-er pathano message free. Business-er delivered message-e taka: template (marketing / utility / authentication) paid; service reply protita business number-e **masey prothom 1,000 ta free**, tarpor paid. Click-to-WhatsApp ad theke asha chat-e free window ache. Rate desh onujayi (rate card dekhun).

**Policy:** general-purpose AI chatbot WhatsApp Business Platform-e nishiddho; nijer product/order niye customer service AI cholbe.

## Step 4 — Facebook Messenger + Instagram

1. [ ] Messenger use case-e permission add:
   - `pages_show_list`, `pages_manage_metadata`, `pages_messaging`, `business_management`, `public_profile`
   - `instagram_basic`, `instagram_manage_messages`
   - `pages_read_engagement` (ekhonkar code chay)
2. [ ] Messenger API Setup → Generate access tokens → **Connect** → apnar Page
3. [ ] **Facebook Login for Business → Settings** → Valid redirect URI:
   `https://makagent.maktechgroup.com/api/oauth/meta/callback`
4. [ ] Comment reply feature pore lagle tokhon `instagram_manage_comments`, `pages_manage_engagement`. Ekhon chaiben na

## Step 5 — Server (developer)

`compose.coolify.yaml` ek sathe website (`web`) ar Python backend (`makagent-api`) chalay. `/api/*` website nijei backend-e pathay, tai Coolify proxy-te alada route lage na. (Coolify-r menu-r naam version onujayi bodlate pare.)

- [ ] Code `main`-e merge + push
- [ ] Encryption key banan, safe jaygay backup rakhun (hariye gele save kora connection ar message pora jabe na):
  ```powershell
  python -c "import base64,os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
  ```
- [ ] Coolify → **New resource** → ei Git repo, branch `main` → Build Pack **Docker Compose** → Compose file `/compose.coolify.yaml`
- [ ] Environment variables (`APP_ENV`, `MAKAGENT_DATA_DIR`, `FORWARDED_ALLOW_IPS` compose file-ei set kora):
  ```text
  PUBLIC_BASE_URL=https://makagent.maktechgroup.com
  TOKEN_ENCRYPTION_KEY=<upore banano key>
  META_GRAPH_VERSION=v27.0
  META_CLIENT_ID=<App ID>
  META_CLIENT_SECRET=<App Secret>
  WHATSAPP_VERIFY_TOKEN=<nijer banano lomba random string>
  WHATSAPP_APP_SECRET=<WhatsApp app alada hole tar App Secret>
  ```
  Prothom deploy-e shudhu prothom 3 ta dilei backend chalu hobe; Meta-r value pore dite parben.
- [ ] Purono website resource theke domain soran (stop korun), notun resource-er **`web`** service-e din: `https://makagent.maktechgroup.com:3000`. `makagent-api`-te **kono domain ba port publish korben na**
- [ ] Deploy
- [ ] Coolify → Terminal → `makagent-api` container:
  ```sh
  python -m backend.manage create-owner --email <email>
  ```
- [ ] `https://makagent.maktechgroup.com/api/health` → 200

### WhatsApp chalu kora

1. [ ] Connections page: WhatsApp Business → token, WABA ID, Phone number ID → Verify & save
2. [ ] Meta dashboard → WhatsApp → Configuration:
   - Callback URL: `https://makagent.maktechgroup.com/api/webhooks/whatsapp`
   - Verify token: `WHATSAPP_VERIFY_TOKEN`-er same value
   - Webhook field **messages** subscribe
3. [ ] App → `/app/whatsapp` → **Subscribe webhooks**
4. [ ] App **Publish** (unpublished app-e sob webhook ase na)
5. [ ] Nijer phone theke business number-e message → inbox-e asbe → reply din
6. [ ] 24 ghonta par hole sudhu approved template (opt-in soho)

## Step 6 — Code-er obostha

Toiri (mock Meta diye test kora; **live Meta account diye ekhono test hoyni**):

- [x] WhatsApp webhook: verify token, `X-Hub-Signature-256`, duplicate ignore
- [x] WhatsApp text receive, text reply, approved text template, delivery/read status
- [x] Encrypted message storage, retention, `/app/whatsapp` inbox

Baki:

- [ ] Facebook Messenger + Instagram webhook, receive + send, Page subscribe
- [ ] WhatsApp media (chobi / voice) download ar pathano
- [ ] AI agent diye auto reply (AI model integration)
- [ ] Real login (reviewer test account), "Enter as Admin" ar demo lekha soran
- [ ] Legal page-er bhul dabi thik, Meta data-deletion callback (na korle lekha soran)

## Step 7 — Live

1. [ ] App **Publish**
2. [ ] WhatsApp: nijer number diye live
3. [ ] Messenger + Instagram: app role thaka account diye test
4. [ ] Protita permission-er screencast + English instruction + test login
5. [ ] **App Review** (Advanced Access) → approve hole real customer

## Pore: onno client onboard

Tech Provider onboarding, `whatsapp_business_messaging` + `whatsapp_business_management` Advanced Access (2 ta video), Embedded Signup.

## Sources

- https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started
- https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing
- https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview
- https://developers.facebook.com/documentation/business-messaging/whatsapp/solution-providers/get-started-for-tech-providers
- https://developers.facebook.com/documentation/business-messaging/messenger-platform/create-an-app
- https://developers.facebook.com/documentation/business-messaging/messenger-platform/webhooks
- https://developers.facebook.com/documentation/business-messaging/instagram-messaging/get-started
- https://developers.facebook.com/documentation/instagram-platform/create-an-instagram-app
- https://developers.facebook.com/documentation/development/graph-api/changelog
- https://www.facebook.com/business/help/2058515294227817
- https://techcrunch.com/2025/10/18/whatssapp-changes-its-terms-to-bar-general-purpose-chatbots-from-its-platform/
