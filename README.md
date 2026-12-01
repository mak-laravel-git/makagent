# MakAgent (makagent)

Next.js 15 · React 19 · TypeScript · Tailwind CSS v4

## Run locally

```sh
npm install
npm run dev        # http://localhost:3100
npm run build && npm start   # http://localhost:3000
```

Log in with **Enter as Client** or **Enter as Admin**. Demo state lives in `localStorage` (`makagent.next.v3`).

## Optional Python backend

Real Connections hub lives in `backend/`. Proxied same-origin by `src/app/api/[...path]/route.ts`: `/api/*` → `BACKEND_URL` (read at run time, default `http://localhost:8082`).

```sh
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app:create_app --factory --host 0.0.0.0 --port 8082 --no-access-log
```

See [INTEGRATIONS.md](INTEGRATIONS.md), [PROVIDER_SETUP.md](PROVIDER_SETUP.md), and [SECURITY.md](SECURITY.md).

## Coolify

Use a **Docker Compose** resource with `compose.coolify.yaml`. It runs the website (`web`, built from `Dockerfile.web`) and the backend (`makagent-api`, built from `Dockerfile`).

- Set `PUBLIC_BASE_URL` and `TOKEN_ENCRYPTION_KEY` (provider values are optional).
- Give the domain to `web` only, port `3000`. Never publish the backend: it trusts the headers `web` sends.
- Steps: [META_SETUP_GUIDE.md](META_SETUP_GUIDE.md), step 5.

A website-only deploy (build `npm run build`, start `npm run start`, port `3000`) also works, but `/api/*` returns 502 until `BACKEND_URL` points at a running backend.
