"""小小 - HTTP API 服务 + 定时推送"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import uvicorn
import os
import logging
import threading
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(message)s",
    handlers=[logging.StreamHandler()]
)

from chains.agent import XiaoXiaoAgent
from chains.scheduler import run_scheduler
from config.settings import AgentConfig, LLMConfig

app = FastAPI(title="小小 Agent API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

agent: Optional[XiaoXiaoAgent] = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = "xiao-xiao"
    messages: list[ChatMessage]
    temperature: float = 0.7
    max_tokens: int = 2048
    stream: bool = False


class ChatChoice(BaseModel):
    index: int = 0
    message: ChatMessage
    finish_reason: str = "stop"


class ChatResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    model: str
    choices: list[ChatChoice]


def create_agent() -> XiaoXiaoAgent:
    config = AgentConfig(
        name=os.getenv("AGENT_NAME", "小小"),
        system_prompt=os.getenv("AGENT_SYSTEM_PROMPT", "你是小小，一个专业的垂直领域AI助手。"),
        llm=LLMConfig(
            provider=os.getenv("LLM_PROVIDER", "openai"),
            model=os.getenv("LLM_MODEL", "mimo-v2.5"),
            api_key=os.getenv("LLM_API_KEY", ""),
            base_url=os.getenv("LLM_BASE_URL", ""),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.7")),
        ),
        tools=os.getenv("AGENT_TOOLS", "").split(",") if os.getenv("AGENT_TOOLS") else [],
    )
    return XiaoXiaoAgent(config)


def get_agent() -> XiaoXiaoAgent:
    global agent
    if agent is None:
        agent = create_agent()
    return agent


def _looks_like_ocr(text: str) -> bool:
    """判断消息是否是OCR识别结果（而非用户手动输入）"""
    if not text or len(text) < 10:
        return False
    lines = text.strip().split('\n')
    if len(lines) >= 3:
        return True
    if len(text) > 50 and any(c in text for c in '，。、：；！？'):
        return True
    return False


def _send_via_weclaw_api(to_user: str, text: str):
    """通过 weclaw API 直接发送消息给用户"""
    import urllib.request
    import json as _json
    weclaw_api = os.getenv("WECLAW_API_ADDR", "http://127.0.0.1:18011")
    data = _json.dumps({"to": to_user, "text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"{weclaw_api}/api/send", data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return True
    except Exception as e:
        logging.error(f"发送失败: {e}")
        return False


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatRequest):
    try:
        ag = get_agent()
        user_message = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_message = msg.content
                break
        if not user_message:
            raise HTTPException(status_code=400, detail="缺少用户消息")

        ocr_prefix = "[系统：以下是微信图片OCR识别结果，请直接分析内容回复用户。重要：不要调用ocr_image工具，不要自动调用add_schedule工具，如果内容涉及行程/课程/会议，只提一下并问用户要不要记下来，等用户确认后才能添加]\n\n"
        if _looks_like_ocr(user_message):
            user_message = ocr_prefix + user_message
            response = ag.chat(user_message)
            target = os.getenv("SCHEDULER_TARGETS", "").split(",")[0].strip()
            if target:
                _send_via_weclaw_api(target, response)
            return ChatResponse(
                id="chatcmpl-xiao-xiao",
                model=request.model,
                choices=[ChatChoice(message=ChatMessage(role="assistant", content="已处理"))],
            )

        response = ag.chat(user_message)
        return ChatResponse(
            id="chatcmpl-xiao-xiao",
            model=request.model,
            choices=[ChatChoice(message=ChatMessage(role="assistant", content=response))],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/v1/clear")
async def clear_history():
    ag = get_agent()
    ag.clear_history()
    return {"status": "ok", "message": "历史已清空"}


@app.get("/health")
async def health():
    ag = get_agent()
    return {"status": "ok", "agent": ag.config.name, "tools": ag.tools}


class OCRRequest(BaseModel):
    image_path: str = ""
    image_base64: str = ""


class OCRResponse(BaseModel):
    text: str
    success: bool


@app.post("/v1/ocr")
async def ocr_image(request: OCRRequest):
    """OCR 识别图片文字 (支持文件路径或base64)"""
    try:
        from rapidocr_onnxruntime import RapidOCR
        import base64, tempfile
        ocr = RapidOCR()

        if request.image_base64:
            # 解码 base64 到临时文件
            img_data = base64.b64decode(request.image_base64)
            with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
                f.write(img_data)
                tmp_path = f.name
            result, _ = ocr(tmp_path)
            os.unlink(tmp_path)
        elif request.image_path:
            result, _ = ocr(request.image_path)
        else:
            return OCRResponse(text="请提供 image_path 或 image_base64", success=False)

        if result:
            texts = [line[1] for line in result]
            return OCRResponse(text="\n".join(texts), success=True)
        return OCRResponse(text="图片中未识别到文字", success=True)
    except Exception as e:
        return OCRResponse(text=str(e), success=False)


class ScheduleRequest(BaseModel):
    title: str
    time_str: str
    location: str = ""
    notes: str = ""


@app.post("/v1/schedule/add")
async def add_schedule(request: ScheduleRequest):
    """添加行程"""
    import json, os
    from datetime import datetime, timezone, timedelta
    schedule_file = os.path.expanduser("~/.weclaw/schedules.json")
    schedules = []
    try:
        if os.path.exists(schedule_file):
            with open(schedule_file, 'r', encoding='utf-8') as f:
                schedules = json.load(f)
    except Exception:
        pass
    schedule = {
        "id": len(schedules) + 1,
        "title": request.title,
        "time": request.time_str,
        "location": request.location,
        "notes": request.notes,
        "created": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
        "reminded": False,
    }
    schedules.append(schedule)
    os.makedirs(os.path.dirname(schedule_file), exist_ok=True)
    with open(schedule_file, 'w', encoding='utf-8') as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)
    return {"status": "ok", "schedule": schedule}


@app.on_event("startup")
async def startup_event():
    t = threading.Thread(target=run_scheduler, args=(create_agent,), daemon=True)
    t.start()


if __name__ == "__main__":
    uvicorn.run(
        "api.server:app",
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=False,
    )
