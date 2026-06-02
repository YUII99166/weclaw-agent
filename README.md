# 🤖 XiaoXiao - WeChat AI Agent

> 基于 LangChain + LangGraph + MCP 的智能微信管家，通过 WeClaw 接入微信生态

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![LangChain](https://img.shields.io/badge/LangChain-0.3+-green.svg)](https://langchain.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-teal.svg)](https://fastapi.tiangolo.com)
[![MCP](https://img.shields.io/badge/MCP-Compatible-purple.svg)](https://modelcontextprotocol.io)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ✨ Features

| 模块 | 功能 | 说明 |
|------|------|------|
| 🌤 Weather | 天气查询 | Open-Meteo API，实时天气 + 降雨预报 |
| 🚄 Train | 高铁票查询 | 12306 余票查询，支持 MCP 工具调用 |
| 📰 News | AI 科技新闻 | 36氪 + HackerNews，自动翻译英文标题 |
| ⏰ Schedule | 行程管理 | 智能提醒（20min / 8min 双重提醒） |
| 🍎 Diet | 饮食建议 | LLM 生成每日水果推荐 |
| 📷 OCR | 图片识别 | RapidOCR，中英文识别 |
| 🔍 Search | 网络搜索 | Bing 搜索 + 网页抓取 |
| 💾 Memory | 两级记忆 | L1 会话上下文 + L2 SQLite 长期记忆 |

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        WeChat User                          │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                      WeClaw Bridge                           │
│              (微信协议 ↔ HTTP API 转换)                       │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                   XiaoXiao Agent Server                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │ FastAPI   │  │ LangGraph│  │ MCP Tools│  │Scheduler │    │
│  │  Server   │→ │  Agent   │→ │  Bridge  │  │  Engine  │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │
│       │              │             │             │           │
│       ▼              ▼             ▼             ▼           │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐    │
│  │ Message  │  │   LLM    │  │ 12306    │  │  Push    │    │
│  │Classifier│  │  (MiMo)  │  │ Weather  │  │  Worker  │    │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘    │
└─────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### 1. Install

```bash
git clone https://github.com/YUII99166/weclaw-agent.git
cd weclaw-agent

python -m venv venv
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
vim .env  # 填入你的配置
```

```env
# LLM 配置
LLM_API_KEY=sk-your-api-key
LLM_BASE_URL=https://api.xiaomimimo.com/v1
LLM_MODEL=mimo-v2.5

# 推送目标 (微信 OpenID)
SCHEDULER_TARGETS=your_openid@im.wechat

# WeClaw API
WECLAW_API_ADDR=http://127.0.0.1:18011
```

### 3. Run

```bash
# 开发模式
python run.py

# 生产模式
uvicorn api.server:app --host 0.0.0.0 --port 8000 --workers 1
```

### 4. Connect WeClaw

在 WeClaw `config.json` 中注册 Agent：

```json
{
  "agents": {
    "xiao-xiao": {
      "type": "http",
      "model": "xiao-xiao",
      "endpoint": "http://127.0.0.1:8000/v1/chat/completions",
      "api_key": "not-needed"
    }
  }
}
```

## 📡 MCP Integration

支持 MCP (Model Context Protocol) 工具调用，可无缝对接 12306 等外部服务：

```python
# tools/train_query.py - MCP 工具示例
@tool
def query_train_tickets(from_city: str, to_city: str, date: str = "今天") -> str:
    """查询高铁票信息，通过 MCP 协议调用 12306 数据源"""
    # MCP Server → 12306 API → 结构化数据 → LLM 格式化输出
    ...
```

支持的 MCP 工具链：
- `12306-mcp` - 高铁余票查询
- `weather-mcp` - 天气数据获取
- `news-mcp` - 新闻聚合推送

## ⏰ Smart Push System

智能推送引擎，每 30 秒检查一次：

```
┌─────────────────────────────────────────────────┐
│              Scheduler Timeline                  │
├──────┬──────────────────────────────────────────┤
│ 07:30│  ☀️  早安推送 (天气 + AI新闻 + 今日行程)   │
│ 09:00│  📰 AI 科技新闻精选                       │
│ 10:00│  🍎 每日饮食建议                          │
│      │                                          │
│  Any │  ⏰ 行程提醒 (提前 20 分钟)               │
│  Any │  ⏰ 行程提醒 (提前 8 分钟)                │
│  Any │  🌧 下雨预警 (降雨概率 > 50%)             │
└──────┴──────────────────────────────────────────┘
```

### AI 科技新闻推送

自动抓取 36氪 + HackerNews AI 相关新闻，英文标题自动翻译：

```
📰 AI 动态速递

• [36氪] OpenAI 发布 GPT-5，推理能力大幅提升
• [HackerNews] Anthropic announces Claude 4 with 100K context
• [36氪] 小米 MiMo 大模型开源，性能超越 GPT-4o
```

## 🧠 Memory System

两级记忆架构，让 Agent 真正"记住"用户：

```
L1: 会话上下文 (内存)
    └── 最近 N 轮对话 + 实时上下文

L2: 长期记忆 (SQLite)
    ├── 用户画像 (昵称/偏好/习惯)
    ├── 对话摘要 (自动压缩)
    ├── 重要信息 (显式存储)
    └── 历史行程 (归档管理)
```

## 📁 Project Structure

```
xiaoxiao-agent/
├── api/
│   └── server.py           # FastAPI + 定时推送入口
├── chains/
│   ├── agent.py            # LangGraph ReAct Agent
│   ├── classifier.py       # 消息意图分类器
│   ├── memory.py           # 两级记忆系统 (L1/L2)
│   └── scheduler.py        # 智能推送调度器
├── config/
│   └── settings.py         # Pydantic 配置模型
├── tools/
│   ├── registry.py         # 工具注册中心
│   └── train_query.py      # 12306 MCP 查询工具
├── .env.example            # 环境变量模板
├── requirements.txt        # Python 依赖
├── run.py                  # 启动入口
└── README.md
```

## 🛠 Tech Stack

| 组件 | 技术 |
|------|------|
| Agent Framework | LangChain + LangGraph |
| LLM | 小米 MiMo / OpenAI Compatible |
| API Server | FastAPI + Uvicorn |
| MCP Tools | 12306 / Weather / News |
| Memory | SQLite + In-Memory Cache |
| OCR | RapidOCR |
| WeChat Bridge | WeClaw |

## 📄 License

MIT License - feel free to use and modify.

---

<div align="center">
  <b>Built with ❤️ by XiaoXiao AI Agent</b>
</div>
