"""小小 - 垂直领域 AI Agent 核心引擎"""
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from typing import Optional

from config.settings import AgentConfig, LLMConfig
from tools.registry import TOOL_REGISTRY


class XiaoXiaoAgent:
    """小小 - 垂直领域 Agent"""

    def __init__(self, config: AgentConfig):
        self.config = config
        self.history: list = []
        self._llm = None
        self._agent = None
        self._tools = []
        self._init()

    def _init(self):
        """初始化 LLM、工具、Agent"""
        self._setup_llm()
        self._setup_tools()
        self._build_agent()

    def _setup_llm(self):
        cfg = self.config.llm
        self._llm = ChatOpenAI(
            model=cfg.model,
            api_key=cfg.api_key or "sk-placeholder",
            base_url=cfg.base_url or None,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )

    def _setup_tools(self):
        self._tools = []
        for name in self.config.tools:
            if name in TOOL_REGISTRY:
                self._tools.append(TOOL_REGISTRY[name])

    def _build_agent(self):
        if self._tools:
            self._agent = create_react_agent(
                model=self._llm,
                tools=self._tools,
            )
        else:
            self._agent = None

    def chat(self, message: str) -> str:
        """处理用户消息"""
        try:
            messages = self._build_messages(message)

            if self._agent:
                result = self._agent.invoke({"messages": messages})
                response = self._extract_response(result)
            else:
                response = self._llm.invoke(messages).content

            self._update_history(message, response)
            return response
        except Exception as e:
            return f"处理出错: {str(e)}"

    def generate_report(self, prompt: str) -> str:
        """生成报告（用于定时推送）"""
        try:
            messages = [
                SystemMessage(content=self.config.system_prompt),
                HumanMessage(content=prompt),
            ]
            if self._agent:
                result = self._agent.invoke({"messages": messages})
                return self._extract_response(result)
            return self._llm.invoke(messages).content
        except Exception as e:
            return f"报告生成失败: {str(e)}"

    def _build_messages(self, user_message: str) -> list:
        """构建消息列表（含系统提示和历史）"""
        messages = [SystemMessage(content=self.config.system_prompt)]
        for msg in self.history[-self.config.max_history:]:
            messages.append(msg)
        messages.append(HumanMessage(content=user_message))
        return messages

    def _extract_response(self, result: dict) -> str:
        """从 Agent 结果中提取回复"""
        for msg in reversed(result["messages"]):
            if isinstance(msg, AIMessage):
                return msg.content
        return "未获取到回复"

    def _update_history(self, user_msg: str, ai_msg: str):
        """更新对话历史"""
        self.history.append(HumanMessage(content=user_msg))
        self.history.append(AIMessage(content=ai_msg))
        # 限制历史长度
        if len(self.history) > self.config.max_history * 2:
            self.history = self.history[-self.config.max_history * 2:]

    def clear_history(self):
        self.history.clear()

    @property
    def tools(self):
        return [t.name for t in self._tools]
