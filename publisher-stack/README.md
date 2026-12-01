1. Copy .env.example to .env
2. Fill in your Buffer token / webhook URL / secret
3. Run: docker compose up -d --build
4. Check: docker compose ps
5. Check logs: docker compose logs -f publisher
6. Health test: curl http://127.0.0.1:8787/health
