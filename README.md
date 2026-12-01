# Elevate Mines content pipeline

Snapshot of everything that runs on the Hostinger VPS (`srv1564446`, KVM 2, Ubuntu 24.04 + Docker),
imported 1 Dec 2026. Secrets were stripped before commit: real values live only in the `.env`
files on the server, which are git-ignored. Placeholders look like `<REDACTED:NAME>`.

## What runs where

| Piece | Where | Repo path | Role |
|---|---|---|---|
| **n8n** (+ Postgres) | Docker `n8n`, `n8n.elevateminesholdings.cloud` | `infra/n8n`, `n8n/workflows` | Scheduler and glue (workflows below) |
| **Directus** | Docker `publisher-stack`, `directus.elevateminesholdings.cloud` | `directus/schema-snapshot.yaml` | CMS: `brands`, `trend_data`, `content_queue`, files and brand-assets folders |
| **publisher** (FastAPI :8787) | Docker `publisher-stack` | `publisher-stack/publisher` | Forwards a post to Buffer / custom webhook |
| **image_service.py** | host (pm2) | `server/root/image_service.py` | Static image route: Cloudflare Flux, then Pollinations as a fallback, adds the brand style and logo overlay, uploads to Directus |
| **Telegram bot** | host (pm2) `/opt/elevate-mines/bot` | `server/opt-elevate-mines/bot` | Approve, reject and publish drafts; trigger generation; X posting; comment replies |
| **Caddy** | Docker `caddy` | `server/caddy/Caddyfile` | HTTPS for directus.* and n8n.* |
| **OpenClaw** | Docker `openclaw-ywtg` | `infra/openclaw-ywtg` | Hostinger's AI agent container |
| cron | host | see `_inventory/files.txt` | 03:30 Directus backup, 03:40 n8n backup, 06:00 IG token refresh |
| video-fallback (archived 31 Oct) | `/root/archive` | `server/archive-video-fallback` | Old AI-video route (Veo, Runway, Replicate) |

### n8n workflows
- **A - Trend Scraper**: daily 00:00. Pulls trends per brand and writes `trend_data`.
- **B - Content Engine**: daily 07:00. For each brand: AI Router, then saves drafts to `content_queue`.
- **ROUTER - AI Fallback** (`/webhook/ai-generate`): LLM provider fallback chain.
- **ROUTER - Image Fallback** (`/webhook/image-generate`): calls `image_service.py`.
- **C - Publisher**: webhook. Fetches the post, routes by platform, posts to Instagram, marks it published.
- **Telegram approval - Instagram**: the approve/reject buttons.

## Planned additions (work in progress)
- `render/`: one **edit spec** (JSON) per piece of content, with adapters:
  - `ffmpeg`: server-side render (fallback, fully automatic)
  - `premiere`: FCP7 XML sequence, 16:9 and 9:16, imported on the Mac (preferred video route)
  - `aftereffects`: ExtendScript `.jsx` that builds comps with live text layers
  - `photoshop`: `.jsx` that fills a PSD template and exports sizes
  - `figma` / `canva`: bulk-fill templates for static graphics
- `mac-agent/`: watch-folder runner on the Mac that opens jobs in Premiere, AE or Photoshop.
- `metrics/`: post-performance store (Directus collections + collectors per platform), feeding
  back into the Content Engine.
