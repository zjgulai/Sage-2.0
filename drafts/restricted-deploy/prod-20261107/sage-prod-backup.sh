#!/bin/sh
# sage_preview 每日逻辑备份 + 30 天保留。恢复演练按验收方案第 7 节：先恢复到独立卷验证。
set -eu
P=/opt/sage-docker-preview
DEST=$P/backups/daily
STAMP=$(date -u +%Y%m%d-%H%M%S)
mkdir -p "$DEST"
docker exec sage-preview-db-1 pg_dump -U postgres -d sage_preview -Fc > "$DEST/sage_preview_$STAMP.dump"
chmod 600 "$DEST/sage_preview_$STAMP.dump"
sha256sum "$DEST/sage_preview_$STAMP.dump" >> "$DEST/SHA256SUMS"
# 30 天保留（按 mtime）
find "$DEST" -name 'sage_preview_*.dump' -mtime +30 -delete
# 备份有效性快速校验（TOC 可读）
pg_restore -l "$DEST/sage_preview_$STAMP.dump" >/dev/null 2>&1 || {
    echo "$(date -Is) BACKUP INVALID $STAMP" >> /var/log/sage-cron.log; exit 1; }
echo "$(date -Is) BACKUP OK $STAMP ($(stat -c%s "$DEST/sage_preview_$STAMP.dump") bytes)" >> /var/log/sage-cron.log
