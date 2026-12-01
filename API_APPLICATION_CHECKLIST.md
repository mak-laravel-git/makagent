# MakAgent — API key / App Review application checklist

**Domain:** `https://makagent.maktechgroup.com` · **Check kora hoyeche:** 1 December 2026
Provider-er niyom, price ar timeline bodlay. Submit korar age dashboard-e abar milie niben.

> Secret / token / password kokhono chat, Git ba screenshot-e diben na. Sudhu server-er environment-e rakhben.

---

## 0. Age ei blocker gulo thik korte hobe

Live site ar code check kore ja paoa gelo. Egulo thakle Meta App Review pass korar somvabona khub kom.

| # | Somossa | Ki korte hobe |
|---|---|---|
| 1 | `/api/health` live-e **500** dey. Python backend chalu na / connected na. | Backend deploy (section 5) |
| 2 | Message receive/send, webhook, posting **toiri hoyni**. Backend sudhu account connect + verify kore (`publishing_enabled: false`). | Feature build korte hobe |
| 3 | AI agent rule-based demo. Kono AI model API jukto nei. | LLM integration |
| 4 | Login/signup demo ("Any demo credentials work"). **"Enter as Admin" public-e khola.** Reviewer-ke debar moto real test account nei. | Real auth, demo button soran |
| 5 | Site-e "Interactive preview · no real messages are sent" lekha. | Production-e soran |
| 6 | Data-deletion page `/api/meta/data-deletion` callback-er kotha bole, kintu code-e **ei route nei**. | Route banan, othoba lekha soran (instructions URL dileo chole) |
| 7 | Page-e "Settings → API & data" lekha, app-e ache "Settings → Data & safety". "Demo controls" ar "Use them for Meta App Review" lekhao ache. | Lekha thik korun |
| 8 | Privacy Policy AI processing, webhook, retention-er dabi kore ja ekhono bastobe nei. | Feature banan, othoba policy-te sudhu ja sotti ta rakhun |

---

## 1. Company documents (apnar kache joma korun)

- [ ] Trade license (valid / renewed)
- [ ] Company hole: Certificate of Incorporation, MoA/AoA
- [ ] TIN certificate, VAT/BIN certificate (thakle)
- [ ] Business name soho address / phone proof (utility bill sudhu sohayok proof; business name thakte hobe)
- [ ] Authorized signatory-r NID / passport
- [ ] Business bank account + cheque leaf
- [ ] Legal business name, address, phone **sob document, website ar Meta-te hubohu ek**

Format: PDF/PNG/JPG, porishkar, meyad ache. Bangladesh-er jonno exact accepted list ami nischit korte parini; Meta dashboard-e ja chaibe ta follow korun.

## 2. Domain, email, branding

- [ ] `maktechgroup.com`-er **DNS access** (domain verification: TXT record / meta tag)
- [ ] Company website HTTPS-e load hoy; footer/contact-e legal name, address, phone ache
- [ ] Mailbox chalu ache ar test mail ase: `support@`, `privacy@`, `legal@maktechgroup.com`
- [ ] App icon **1024×1024** (Meta/Facebook-er logo ba trademark chara)
- [ ] Privacy: `https://makagent.maktechgroup.com/privacy`
- [ ] Terms: `https://makagent.maktechgroup.com/terms`
- [ ] Data deletion: `https://makagent.maktechgroup.com/data-deletion`
- [ ] App category, 1–2 line product description (English)

## 3. Account gulo

- [ ] Personal Facebook account (real naam, 2FA on)
- [ ] Meta Business Portfolio (apnar **Full control**)
- [ ] developers.facebook.com developer account
- [ ] Facebook Page (nijer company-r) + linked Instagram **Professional** account
- [ ] WhatsApp-er jonno ekta business phone number (SMS/call receive kore)
- [ ] Company Google account
- [ ] LinkedIn **Company Page** (apni super admin)
- [ ] X account + international card
- [ ] AI provider account + international card
- [ ] 2–3 jon teammate-er account (app-e tester role dite)

---

## 4. Platform onujayi

### Callback URL (hubohu register korun)

```text
https://makagent.maktechgroup.com/api/oauth/meta/callback
https://makagent.maktechgroup.com/api/oauth/linkedin/callback
https://makagent.maktechgroup.com/api/oauth/youtube/callback
https://makagent.maktechgroup.com/api/oauth/threads/callback
https://makagent.maktechgroup.com/api/oauth/x/callback
```

### 4.1 Facebook + Instagram (Meta)

- Env: `META_CLIENT_ID`, `META_CLIENT_SECRET`, `META_GRAPH_VERSION` (dashboard theke), optional `META_LOGIN_CONFIG_ID`
- Code ekhon chay: `pages_show_list`, `pages_read_engagement`, `instagram_basic`
- AI sales agent-er jonno pore lagbe: `pages_messaging`, `pages_manage_metadata`, `instagram_manage_messages`, `instagram_manage_comments`, comment reply / post korle `pages_manage_engagement`, `pages_manage_posts`, `instagram_content_publishing`
- Standard Access-e sudhu app-e role thaka manusher (admin/developer/tester) message-er webhook ase. **Real customer-er message pete nijer Page/IG holeo Advanced Access + App Review lage** (dekhun `META_SETUP_GUIDE.md`)
- **Onno client-der** account connect korle: Business Verification + App Review (Advanced Access)

Business Verification:
- [ ] Meta Business Suite → Security Centre → Start verification
- [ ] Legal name, address, phone, website din; record na paile document upload
- [ ] Confirm: email / phone / SMS / WhatsApp / domain
- Somoy: **14 working day porjonto**

App Review-e lagbe:
- [ ] Icon, privacy URL, category, business email
- [ ] App baire theke load ar test kora jay
- [ ] Reviewer-er jonno step-by-step English instruction + **test login**
- [ ] Protita permission-er alada description + **screencast** (login button theke shuru kore puro use case)
- [ ] Kichu permission-er age kompokkhe 1 ta successful API call
- [ ] Je permission use koren na ta chaiben na (reject hobe)
- [ ] Facebook Login othoba Instagram Login — ekta (code Facebook Login use kore)

### 4.2 WhatsApp Business

- [ ] Meta app-e WhatsApp use case + verified business portfolio
- [ ] Business phone number add + verify, display name
- [ ] System user + token, WABA ID, Phone Number ID (Connections page-e din)
- [ ] Client onboard korte (Tech Provider): Advanced Access `whatsapp_business_messaging`, `whatsapp_business_management`
- [ ] Video 1: message pathano → WhatsApp-e receive
- [ ] Video 2: message template toiri
  - App ready na hole Meta-r API Setup cURL ar WhatsApp Manager-er screen recording-o grohonjoggo
- [ ] Message pathano/neoar age webhook setup
- [ ] Onboard howa client-ke nijer WhatsApp account-e card add korte hoy
- Note: ekhonkar app-e Embedded Signup nei

### 4.3 Threads
- [ ] Meta app-e Threads use case; **alada Threads app ID/secret**: `THREADS_CLIENT_ID`, `THREADS_CLIENT_SECRET`
- [ ] Scope `threads_basic`; test profile-ke tester hisebe add
- [ ] Public user-er jonno App Review

### 4.4 YouTube (Google)
- [ ] Google Cloud project, **YouTube Data API v3** enable
- [ ] OAuth consent screen: app name, logo, support email, homepage, privacy, terms, authorized domain
- [ ] Search Console-e domain verify
- [ ] OAuth client (Web application): `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- [ ] Scope `youtube.readonly` (Console sensitive dekhale verification): demo video + scope-er karon
- Testing mode-e nijer test user diye age chalano jay (token alpo din-e expire hote pare)

### 4.5 LinkedIn
- [ ] Developer app, Company Page-er sathe jukto, Page verify
- [ ] Products tab → "Sign In with LinkedIn using OpenID Connect"
- [ ] `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` (scope `openid profile email`)
- Post korte hole alada product/permission

### 4.6 X (Twitter)
- [ ] Developer app, OAuth 2.0, confidential Web app: `X_CLIENT_ID`, `X_CLIENT_SECRET`
- [ ] Credit kinte hobe (pay-per-use, subscription nei): post read $0.005, user read $0.010, post create $0.015, URL soho post $0.20
- [ ] Console-e spending limit set korun

### 4.7 Approval chara (sathe sathei)
- [ ] Telegram: BotFather → bot token; bot-ke channel-e admin korun
- [ ] Discord: channel → Integrations → Webhook URL
- [ ] WordPress: Application Password; hostname `WORDPRESS_ALLOWED_HOSTS`-e din

### 4.8 AI model API (agent-ke real korte)
- [ ] Anthropic ba OpenAI account, billing card, monthly spend limit
- [ ] Review lage na; kintu code-e integration baki
- [ ] Privacy Policy-te provider-er naam ar data retention milan

### 4.9 Payment (online payment nile)
- SSLCommerz: TIN, trade license, VAT, DBID, merchant enrollment form, signatory NID + photo, bank account + cheque leaf; company hole incorporation paper + board resolution
- bKash merchant: NID, trade license, bank account, website
- App-e ekhono payment integration nei

---

## 5. Server (developer-er kaj)

- [ ] Coolify-te alada service: repo-r `Dockerfile` (Python backend, port 8000)
- [ ] Persistent volume `/data`
- [ ] Env:
  ```text
  APP_ENV=production
  PUBLIC_BASE_URL=https://makagent.maktechgroup.com
  TOKEN_ENCRYPTION_KEY=<generate>
  MAKAGENT_DATA_DIR=/data
  FORWARDED_ALLOW_IPS=127.0.0.1,<proxy IP>
  ```
- [ ] Key generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` — alada backup rakhun
- [ ] **`/api/*` Coolify proxy theke sorasori backend-e route korun** (same domain, Host ar HTTPS header soho). Next.js rewrite diye production-e backend-er Host check atke dewar somvabona beshi (test kora hoyni). Rewrite use korle `BACKEND_URL` **build time-e** dite hoy.
- [ ] Container terminal: `python -m backend.manage create-owner --email <apnar email>`
- [ ] `https://makagent.maktechgroup.com/api/health` → 200
- [ ] Database + key backup

---

## 6. Kon order-e korben

1. **Ekhoni:** document joma, mailbox + DNS check, Meta Business Portfolio, **Business Verification submit**
2. **Ekhoni:** Telegram, Discord, WordPress, LinkedIn
3. Backend deploy → `/api/health` thik
4. Nijer Page / IG / WhatsApp number diye test (Standard Access)
5. Messaging, webhook, AI, real login build; legal page thik
6. Screencast record → Meta App Review, Google verification
7. Approval-er por client onboard

---

## Sources

- Meta, App Review for Instagram API: https://developers.facebook.com/documentation/instagram-platform/app-review
- Meta, Become a Tech Provider (WhatsApp): https://developers.facebook.com/documentation/business-messaging/whatsapp/solution-providers/get-started-for-tech-providers
- Meta, Verify your business: https://www.facebook.com/business/help/2058515294227817
- Meta, Privacy Policy expectations: https://developers.facebook.com/documentation/development/terms-and-policies/privacy-policy
- Google, Sensitive scope verification: https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification
- LinkedIn, Sign In with OpenID Connect: https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/sign-in-with-linkedin-v2
- X API pricing: https://docs.x.com/x-api/getting-started/pricing
- SSLCommerz onboarding: https://sslcommerz.com/onboarding-requirements/
- Repo: `PROVIDER_SETUP.md`, `INTEGRATIONS.md`, `SECURITY.md`
