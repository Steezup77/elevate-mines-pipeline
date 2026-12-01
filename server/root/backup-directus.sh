#!/bin/bash
set -e
SRC=/root/publisher-stack/database/database.sqlite
DEST=/root/backups/directus
mkdir -p "$DEST"
OUT="$DEST/directus-$(date +%Y%m%d-%H%M).sqlite"
sqlite3 "$SRC" ".backup '$OUT'"
sqlite3 "$OUT" "PRAGMA integrity_check;" | grep -q '^ok$'
find "$DEST" -name 'directus-*.sqlite' -mtime +14 -delete

set -a; . /root/.b2-backup.env; set +a
ENC="$OUT.enc"
openssl enc -aes-256-cbc -pbkdf2 -salt -in "$OUT" -out "$ENC" -pass file:/root/.backup-passphrase
rclone copyto "$ENC" "B2:$B2_BUCKET/directus/$(basename "$ENC")"
rm -f "$ENC"
rclone delete "B2:$B2_BUCKET/directus" --min-age 30d
echo "backup ok + uploaded: $OUT"
