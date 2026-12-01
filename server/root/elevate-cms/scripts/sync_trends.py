import os
from pathlib import Path

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

APIFY_TOKEN = os.getenv("APIFY_TOKEN")
DIRECTUS_URL = os.getenv("DIRECTUS_URL", "http://localhost:8055")
DIRECTUS_TOKEN = os.getenv("DIRECTUS_TOKEN")
APIFY_ACTOR_ID = os.getenv("APIFY_ACTOR_ID")

if not APIFY_TOKEN:
 raise SystemExit("Missing required environment variable: APIFY_TOKEN")

if not DIRECTUS_TOKEN:
 raise SystemExit("Missing required environment variable: DIRECTUS_TOKEN")

if not APIFY_ACTOR_ID:
 raise SystemExit("Missing required environment variable: APIFY_ACTOR_ID")

def get_apify_results(actor_id):
 url = f"https://api.apify.com/v2/acts/{actor_id}/runs/last/dataset/items?token={APIFY_TOKEN}"
 response = requests.get(url, timeout=60)
 response.raise_for_status()
 return response.json()

def push_to_directus(trend_data):
 url = f"{DIRECTUS_URL}/items/trends"
 headers = {"Authorization": f"Bearer {DIRECTUS_TOKEN}"}
 response = requests.post(url, json=trend_data, headers=headers, timeout=60)
 response.raise_for_status()

results = get_apify_results(APIFY_ACTOR_ID)
items = results.get("items", []) if isinstance(results, dict) else results

for item in items[:20]:
 trend = {
 "title": item.get("title", ""),
 "platform": "Reddit",
 "url": item.get("url", ""),
 "status": "New",
 }
 push_to_directus(trend)

print("Sync complete!")
