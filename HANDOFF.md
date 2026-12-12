# Handoff — continue the Elevate Mines pipeline on the Mac

Start a new Claude chat in the Claude desktop app **on the MacBook Air (M4, 24 GB)**, add these folders
(+ → Add folder), then say: *"Continue the Elevate Mines pipeline from HANDOFF.md."*

- `~/elevate-mines-pipeline` (this repo)
- `~/ElevateMines` (render inbox + outputs)
- `/Volumes/My Passport/Videos` (footage)
- `~/Brands` (create it; see "Brands" below)

## What works today (as of 2026-12-12)
- **Render agent** on the Mac (launchd `com.elevatemines.render-agent`, log `~/Library/Logs/elevate-render-agent.log`).
  Polls Directus `render_jobs`, plans the edit (`render/emrender`), writes Premiere XML + After Effects JSX + ffmpeg preview,
  uploads the 9:16 preview. Python `.venv-agent` has Full Disk Access (needed for the external drive).
- **Telegram bot** (VPS, pm2 `elevate-bot`) has `/video`, `/jobs`, `/rerun` and Approve / Redo / Reject on previews
  (`server/opt-elevate-mines/bot/render-jobs.js`). Installed via `server/deploy/install-render-jobs.sh` pasted in the hPanel terminal
  (VPS root SSH accepts keys only).
- **Directus**: https://directus.elevateminesholdings.cloud — collection `render_jobs`. Credentials live only in `/root/.elevate.env` on the VPS and `~/.elevate-agent.env` on the Mac.
- **Figma**: "Elevate Mines — Templates & Storyboards" https://www.figma.com/design/6R248KrznQYGvJ2OaVgXNh
  (Starter plan: max 3 pages). Pages: README / Ideas (naming guide + 12 social trends 2026 with pipeline notes),
  UEFA / Templates (card_9x16, card_16x9, stat_9x16, endcard_9x16, lower_third_16x9, logo_bug; `#text @image $data`; Brand colour variables),
  Storyboard / What we do 03 (component `storyboard/beat`, frames 01–08 with `#vo #caption tags dur energy gfx`).

## Next steps (in order)
1. **Brands folder** — nested, sub-brands inherit from parent, client brands do not:
   ```
   Brands/UEFA/brand/ … Brands/UEFA/Sub-brands/Champions League/brand/
   Brands/Steveminescreative/brand/ … Brands/Steveminescreative/Client brands/<Client>/brand/
   ```
   Each `brand/`: logos (SVG/PNG light+dark), colours (hex), fonts, tone notes, handles. Referenced as `brand: UEFA / Champions League`.
   Then: add a Figma colour mode per brand + brand entries the planner reads.
2. **Motion/energy scoring** in `render/emrender/library.py` (per-second motion score; prefer high-energy in-points, short breathers on wide stadium shots, faster cuts on strong beats) + **branded graphics slots** (logo bug on drops, one mid card, end card).
3. **Figma storyboard reader**: `/video … storyboard: <figma link>` → read frames 01…n via Figma REST API (read-only token), export `gfx` frames as PNG overlays, build the timeline beat by beat.
4. **3D route (free first)**: Blender CLI (`blender -b file.blend -P script.py`) with reusable branded templates (turntable, logo reveal, stage); Hunyuan3D 2.1 Mac port for image→3D props (check licence for client use); Tripo API credits only when quality needs it (free Tripo plan is not cleared for commercial use). M4 Air is fanless — keep renders short.
5. Later: InDesign data merge (PDFs/carousels), Photoshop/Illustrator template fill, metrics SaaS, remaining accounts, rotate all secrets.
