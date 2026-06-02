# 小小 - 微信 AI 管家

基于 LangChain + LangGraph 的智能微信助手，通过 WeClaw 接入微信，提供天气查询、行程管理、高铁票查询等功能。

## 功能特性

- 🌤 **天气查询** - 实时天气、降雨预报
- ⏰ **行程管理** - 添加/查看/删除行程，智能提醒（20分钟和8分钟前提醒）
- 🚄 **高铁票查询** - 查询车次、票价信息
- 🔍 **网络搜索** - 搜索互联网获取信息
- 📰 **新闻推送** - 每日 AI 新闻精选
- 🍎 **饮食建议** - 每日水果推荐
- 📷 **OCR 识别** - 图片文字识别
- 💬 **自然对话** - 智能问答

## 架构

```
用户微信 → WeClaw → Agent Server (FastAPI) → LLM (MiMo/GPT)
                ↓
         定时推送调度器
         ├── 早安推送 (天气+新闻+行程)
         ├── 行程提醒 (20分钟/8分钟前)
         ├── 下雨提醒
         └── 饮食建议
```

## 快速开始

### 1. 安装依赖

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入你的配置
```

主要配置项：
- `LLM_API_KEY` - LLM API 密钥
- `LLM_BASE_URL` - LLM API 地址
- `SCHEDULER_TARGETS` - 微信推送目标 (格式: user_id@im.wechat)
- `WECLAW_API_ADDR` - WeClaw API 地址

### 3. 启动服务

```bash
# 开发模式
python run.py

# 或使用 uvicorn
uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload
```

### 4. 配置 WeClaw

在 WeClaw 的 `config.json` 中添加 Agent：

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

## 项目结构

```
xiaoxiao-agent/
├── api/
│   ├── __init__.py
│   └── server.py          # FastAPI 服务 + 定时推送
├── chains/
│   ├── __init__.py
│   ├── agent.py           # Agent 核心引擎
│   ├── classifier.py      # 消息分类器
│   ├── memory.py          # 两级记忆系统
│   └── scheduler.py       # 定时推送调度器
├── config/
│   ├── __init__.py
│   └── settings.py        # 配置模型
├── tools/
│   ├── __init__.py
│   ├── registry.py        # 工具注册中心
│   └── train_query.py     # 高铁票查询
├── .env.example           # 环境变量模板
├── .gitignore
├── requirements.txt       # Python 依赖
├── run.py                 # 启动入口
└── README.md
```

## 定时推送说明

调度器每30秒检查一次，推送规则：

| 推送类型 | 触发条件 | 说明 |
|---------|---------|------|
| 早安推送 | 每天 09:00 | 天气 + AI新闻 + 今日行程 |
| 行程提醒 | 提前20分钟 | 第一次提醒 |
| 行程提醒 | 提前8分钟 | 第二次提醒 |
| 下雨提醒 | 每10分钟检查 | 检测到降雨时推送 |
| 饮食建议 | 每天 10:00 | 推荐今日水果 |

## API 接口

- `POST /v1/chat/completions` - 聊天接口 (OpenAI 兼容格式)
- `POST /v1/schedule/add` - 添加行程
- `POST /v1/ocr` - OCR 识别
- `POST /v1/clear` - 清空对话历史
- `GET /health` - 健康检查

## 依赖

- Python 3.10+
- LangChain / LangGraph
- FastAPI
- WeClaw (微信机器人框架)

## License

MIT
