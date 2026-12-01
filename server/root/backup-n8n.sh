#!/bin/bash
set -e
umask 077
DEST=/root/backups/n8n
STAMP=$(date +%Y%m%d-%H%M)
WORK="$DEST/n8n-$STAMP"
mkdir -p "$WORK"
docker exec n8n-postgres-1 pg_dump -U n8n -d n8n > "$WORK/n8n.sql"
test -s "$WORK/n8n.sql"
cp /var/lib/docker/volumes/n8n_n8n_data/_data/config "$WORK/n8n-config"
tar -czf "$WORK.tar.gz" -C "$DEST" "n8n-$STAMP"
rm -rf "$WORK"
set -a; . /root/.b2-backup.env; set +a
openssl enc -aes-256-cbc -pbkdf2 -salt -in "$WORK.tar.gz" -out "$WORK.tar.gz.enc" -pass file:/root/.backup-passphrase
rclone copyto "$WORK.tar.gz.enc" "B2:$B2_BUCKET/n8n/n8n-$STAMP.tar.gz.enc"
rm -f "$WORK.tar.gz.enc"
find "$DEST" -name 'n8n-*.tar.gz' -mtime +14 -delete
rclone delete "B2:$B2_BUCKET/n8n" --min-age 30d
echo "n8n backup ok: $STAMP"
