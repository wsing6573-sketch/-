#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "=== 1/3 重建全库横比总表与看板 ==="
python3 "00_索引与归档/dashboard/build_dashboard.py"

echo "=== 2/3 检查变更（自动跳过所有 PDF）==="
git add -A

if git diff --cached --quiet; then
  echo "没有需要提交的新变更。"
else
  STAMP=$(date "+%Y-%m-%d %H:%M")
  git commit -m "sync: update research workspace ($STAMP)"
fi

echo "=== 3/3 推送至 GitHub 私有仓库 ==="
if git remote get-url origin >/dev/null 2>&1; then
  git push
  echo "同步完成！"
else
  echo "尚未绑定 GitHub 远程仓库（origin）。请先执行："
  echo "  git remote add origin <你的私有仓库URL>"
  echo "  git push -u origin main"
fi
