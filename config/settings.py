"""小小 - 配置模型"""
from pydantic import BaseModel


class LLMConfig(BaseModel):
    provider: str = "openai"
    model: str = "mimo-v2.5"
    api_key: str = ""
    base_url: str = ""
    temperature: float = 0.7
    max_tokens: int = 2048


class AgentConfig(BaseModel):
    name: str = "小小"
    description: str = "垂直领域 AI Agent"
    system_prompt: str = "你是小小，一个专业的垂直领域AI助手。"
    llm: LLMConfig = LLMConfig()
    tools: list[str] = []
    max_history: int = 10
