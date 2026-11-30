# Deployment

The app runs on Railway: a project named `atelier` with two environments. This repository is a fork; the
upstream repository has a Railway project and a Supabase project of its own, and this page describes the
fork's. Sources: `frontend/Caddyfile`, `frontend/Dockerfile`, `frontend/.dockerignore`,
`backend/.python-version`, commits `39f968f`, `c67280b`, `c479071`.
Ids, keys, domains and Supabase references are not recorded here; they are in the dashboards.

## State on 2026-11-30

| Environment | Git branch | State |
|---|---|---|
| `dev` | `dev` | both services run `c479071` (backend) and `f451b96` (frontend); `test_deployed.py` passes |
| `production` | `main` | both deployments failed; settings and branch not yet updated ([open-items](open-items.md)) |

Both environments use one Supabase project, created for the fork on 2026-11-30 ([decisions](decisions.md)), so
`production` is not isolated from `dev` and is not open to real users.

All four service instances are in Railway's US West region; the intended region is EU West, next to Supabase.

A push to `dev` did not start a deployment on 2026-11-30. Start one from the latest commit with
`railway redeploy --service <service> --environment <env> --from-source`. Changing a service setting
redeploys the previously deployed commit, not the latest one.

## Backend service

- Root directory `/backend`, built by Railpack from `pyproject.toml` and `uv.lock` (`uv sync --locked --no-dev`).
  `backend/.python-version` pins Python 3.13.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Health check: `GET /health`, timeout 120 s. Restart on failure, at most 10 times.
- Variables: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `OPENAI_MODEL`, and
  `ALLOWED_ORIGINS`, a reference to the same environment's frontend domain
  (`https://${{frontend.RAILWAY_PUBLIC_DOMAIN}}`). `OPENAI_API_KEY` is not set, so the consultant answers 503.

## Frontend service

- Root directory `/frontend`, built from `frontend/Dockerfile`: Caddy 2.11.9, pinned by tag and digest.
  The image holds only `*.html`, `css`, `img`, `js`, `vendor`; `.dockerignore` is an allow-list. A new
  top-level site folder must be added to both files.
- `js/config.js` is git-ignored and is not in the image. Caddy answers `/js/config.js` itself from the
  variables `API_URL`, `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`, read when Caddy starts, so a changed
  variable needs a redeploy. All three are public values. An unset one becomes an empty string and the
  health check still passes.
- `API_URL` is a reference to the same environment's backend domain. The two Supabase variables hold their own
  values in the fork (upstream makes them references to the backend's). The frontend never holds the secret key.
- Headers on every response: `Content-Security-Policy: frame-ancestors 'none'`, `X-Frame-Options: DENY`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Strict-Transport-Security`, `Permissions-Policy`.
  Static files are sent with `Cache-Control: no-cache` (no build step, so file names carry no version) and
  are compressed. Dotfiles and anything outside the copied folders return 404.
- Builder `DOCKERFILE`, no build command, health check `GET /`, timeout 60 s (set in `dev`; `production`
  still has Railpack, `npm run build` and `/health`).

## Settings live in Railway, not in the repository

Railway no longer reads `railway.json` for new services (it points to `.railway/railway.ts`), so the builder,
start command, health checks, watch patterns, region and restart policy are set on the service instances.
`railway environment edit` accepts a JSON patch on standard input; its dot-path flags reported
"No changes to apply" with CLI 5.75.0.

## Rules

- Secrets are typed into the Railway dashboard by the owner. Claude does not read, list or print service
  variables (`railway variables`, `railway run` and `railway shell` are not used).
- Each environment has its own Supabase secret key and the OpenAI key is a dedicated one with a spend
  limit, so each can be revoked alone. Not yet true in the fork: both environments hold the same Supabase
  secret key, loaded from `backend/.env` before these rules were merged into the fork
  ([open-items](open-items.md)).
- Pull-request environments stay off: the repository is public and they would run a pull request's code
  with the service key.
- "Wait for CI" is off while the CI `backend` job is red ([open-items](open-items.md)).

## Checking a deployment

```sh
cd backend && DEPLOYED_SITE=https://<frontend> DEPLOYED_API=https://<backend> uv run pytest tests/test_deployed.py
```

It creates test accounts in the Supabase project from `backend/.env`, which must be the one the environment
uses, and deletes them afterwards.

## Roll back

In the Railway dashboard, open the service, pick the last good deployment and redeploy it; or revert the
commit on the branch and push.
