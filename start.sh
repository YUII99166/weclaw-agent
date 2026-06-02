#!/bin/bash
# 启动脚本 (Windows Python venv)
set -e
cd "$(dirname "$0")"

VENV_PYTHON="./venv/Scripts/python.exe"

# 检查 .env
if [ ! -f .env ]; then
    echo "复制配置模板..."
    cp .env.example .env
    echo "请编辑 .env 填入 API key"
    exit 1
fi

# 启动服务
echo "启动垂直领域 Agent API..."
$VENV_PYTHON -m uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload
