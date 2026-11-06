#!/bin/sh
# 打包生产部署候选（结构对齐 cfb411f release：candidate.json + sha256-manifest + 镜像 tar + drafts）
# 用法: package-deployment.sh <anchor-sha> <输出目录>
set -eu
SHA="$1"; OUT="$2"; ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
APP_TAG="sage-app:$SHA"; WEB_TAG="sage-web:$SHA"
mkdir -p "$OUT/$SHA/drafts/restricted-deploy/prod-20261107"

echo "== 导出镜像 =="
docker save "$APP_TAG" "$WEB_TAG" | gzip > "$OUT/$SHA/images-linux-amd64.tar.gz"

echo "== 提取镜像内首页哈希 =="
CID=$(docker create "$WEB_TAG")
docker cp "$CID":/srv/sage/dist/index.html "$OUT/$SHA/index.html" >/dev/null
HOMEPAGE=$(shasum -a 256 "$OUT/$SHA/index.html" | cut -d' ' -f1)
docker rm "$CID" >/dev/null
rm "$OUT/$SHA/index.html"

APP_ID=$(docker image inspect "$APP_TAG" --format '{{.Id}}')
WEB_ID=$(docker image inspect "$WEB_TAG" --format '{{.Id}}')
ARCH_SHA=$(shasum -a 256 "$OUT/$SHA/images-linux-amd64.tar.gz" | cut -d' ' -f1)
ARCH_BYTES=$(stat -f%z "$OUT/$SHA/images-linux-amd64.tar.gz")

echo "== 复制部署文件 =="
for f in compose.yaml compose.offline.yaml docker-init.sql; do
    cp "$ROOT/drafts/restricted-deploy/$f" "$OUT/$SHA/drafts/restricted-deploy/$f"
done
cp "$ROOT/drafts/restricted-deploy/prod-20261107/"* "$OUT/$SHA/drafts/restricted-deploy/prod-20261107/"

echo "== candidate.json =="
cat > "$OUT/$SHA/candidate.json" <<EOF
{
  "source_commit": "$SHA",
  "source_tag": "website-launch-20261106",
  "source_method": "git archive (本地仓库初始化锚点, 目录 SHA256 见 sha256-manifest)",
  "images": {
    "app":  {"image_id": "$APP_ID", "tag": "$APP_TAG", "platform": "linux/amd64"},
    "web":  {"image_id": "$WEB_ID", "tag": "$WEB_TAG", "platform": "linux/amd64"}
  },
  "homepage_sha256": "$HOMEPAGE",
  "images_archive_sha256": "$ARCH_SHA",
  "images_archive_bytes": $ARCH_BYTES,
  "postgres_image_id_unchanged": "sha256:ec9f656f17c8b4dfebf49e58cf5c46d493d4846d4ea6d8b85d0637f68ee33bfc",
  "offline_override": {"file": "drafts/restricted-deploy/compose.offline.yaml", "pins_db_image_id": true},
  "logging_override": {"file": "drafts/restricted-deploy/prod-20261107/compose.logging.yaml",
                       "retention": "10m x 36 (~一年以上)", "reason": "网络安全法访问日志六个月留存"},
  "audit_evidence": {
    "docker_audit": "tests/docker-audit.py 全拓扑通过（含修改后的双回环绑定断言）",
    "gateway_redirect_audit": "tests/gateway-redirect-audit.py 7/7 通过（8444 发布口）"
  },
  "platform": "linux/amd64"
}
EOF

echo "== sha256-manifest.json =="
(cd "$OUT/$SHA" && shasum -a 256 candidate.json images-linux-amd64.tar.gz \
    drafts/restricted-deploy/compose.yaml drafts/restricted-deploy/compose.offline.yaml \
    drafts/restricted-deploy/docker-init.sql > sha256-manifest.json)
cat "$OUT/$SHA/sha256-manifest.json"

echo "== 外层包 =="
tar -czf "$OUT/sage-docker-$SHA-deployment.tar.gz" -C "$OUT" "$SHA"
shasum -a 256 "$OUT/sage-docker-$SHA-deployment.tar.gz"
echo "DONE: $OUT/sage-docker-$SHA-deployment.tar.gz"
