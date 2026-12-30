#!/usr/bin/env bash
# deploy.sh — rsync 文件同步 + 远程命令执行
# 用法:
#   ./deploy.sh              仅同步文件到远程服务器
#   ./deploy.sh "命令"       同步文件后在远程执行指定命令
#
# 服务器信息通过环境变量提供，避免将凭据写入仓库。
# 认证只用 SSH 密钥（不再支持 sshpass 密码登录）：
#   REMOTE_USER / REMOTE_HOST / REMOTE_DIR  必填
#   SSH_KEY        可选，私钥路径（默认走 ssh-agent / ~/.ssh/config）
#   DEPLOY_USE_SUDO=true  可选，远程 rsync/命令需要 sudo 时显式开启（默认关闭）
: "${REMOTE_USER:?请设置 REMOTE_USER}"
: "${REMOTE_HOST:?请设置 REMOTE_HOST}"
: "${REMOTE_DIR:?请设置 REMOTE_DIR}"
# ──────────────────────────────────────────────

set -euo pipefail

LOCAL_DIR="$(cd "$(dirname "$0")" && pwd)"
# accept-new：首次连接记录主机指纹，之后指纹变化会拒绝（防中间人）
SSH_OPTS=(-o StrictHostKeyChecking=accept-new -o ControlMaster=auto
          -o ControlPath=/tmp/click-deploy-%C -o ControlPersist=60s)
if [[ -n "${SSH_KEY:-}" ]]; then
  SSH_OPTS+=(-i "$SSH_KEY" -o IdentitiesOnly=yes)
fi
SSH_CMD=(ssh "${SSH_OPTS[@]}")

EXCLUDES=(
  --exclude='.git/'
  --exclude='frontend/'            # 前端不部署到服务器（微信小程序平台）
  --exclude='backend/venv/'
  --exclude='backend/__pycache__/'
  --exclude='backend/.pytest_cache/'
  --exclude='backend/test.db'
  --exclude='.env'
  --exclude='*.pyc'
  --exclude='__pycache__'
  --exclude='.claude/'
  --exclude='CLAUDE.md'
  --exclude='deploy.sh'
)

RSYNC_ARGS=(-az --delete --info=progress2 "${EXCLUDES[@]}" -e "${SSH_CMD[*]}")
if [[ "${DEPLOY_USE_SUDO:-false}" == "true" ]]; then
  RSYNC_ARGS+=(--rsync-path="sudo rsync")
fi

echo "📦 同步文件到 ${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR} ..."
rsync "${RSYNC_ARGS[@]}" \
  "$LOCAL_DIR/" "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/"
echo "✅ 文件同步完成"

if [[ $# -gt 0 ]]; then
  CMD="$*"
  echo "🚀 远程执行: $CMD"
  if [[ "${DEPLOY_USE_SUDO:-false}" == "true" ]]; then
    CMD="sudo $CMD"
  fi
  "${SSH_CMD[@]}" "${REMOTE_USER}@${REMOTE_HOST}" "cd ${REMOTE_DIR} && $CMD"
fi
