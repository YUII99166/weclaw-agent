"""消息分类器 - 判断消息类型决定回复策略"""
import re


# 消息类型
MSG_GREETING = "greeting"      # 打招呼 - 直接回复
MSG_SIMPLE = "simple"          # 简单问题 - 直接回复
MSG_COMPLEX = "complex"        # 复杂任务 - 收到+超时提醒
MSG_IMAGE = "image"            # 图片 - 收到+处理
MSG_SCHEDULE = "schedule"      # 行程 - 直接回复
MSG_COMMAND = "command"        # 命令 - 直接回复

# 打招呼关键词
GREETING_PATTERNS = [
    r'^(你好|hi|hello|hey|嗨|哈喽|在吗|在不在|早|晚安|早上好|下午好|晚上好|吃了吗|干嘛|干啥)[\s!！.。~～]*$',
    r'^(hi|hello|hey|yo|sup)\s*$',
]

# 简单问题关键词
SIMPLE_PATTERNS = [
    r'(天气|温度|几度|下雨)',
    r'(几点|时间|日期|今天.*号)',
    r'(谢谢|感谢|thanks|thx|辛苦)',
    r'(好的|ok|嗯|知道了|明白|收到)',
    r'(你是谁|叫什么|介绍.*自己)',
    r'(能.*什么|功能|帮助)',
]

# 复杂任务关键词
COMPLEX_PATTERNS = [
    r'(写.*代码|编程|程序|函数|算法)',
    r'(分析|研究|总结|整理|报告)',
    r'(翻译|translate)',
    r'(搜索|查找|查询|找.*资料)',
    r'(设计|架构|方案|规划)',
    r'(对比|比较|评估|推荐)',
    r'(解释|说明|讲解|原理)',
    r'(优化|改进|重构)',
]

# 行程相关关键词
SCHEDULE_PATTERNS = [
    r'(行程|日程|安排|提醒|会议|上课|约会)',
    r'(添加.*行程|记录.*提醒|帮我.*记住)',
    r'(明天.*什么|今天.*什么|后天.*什么)',
    r'(什么时候|几点.*有)',
]

# 命令
COMMAND_PATTERNS = [
    r'^/',
]


def classify_message(text: str) -> str:
    """分类消息类型"""
    if not text:
        return MSG_SIMPLE

    text = text.strip().lower()

    # 命令
    for pattern in COMMAND_PATTERNS:
        if re.match(pattern, text, re.IGNORECASE):
            return MSG_COMMAND

    # 打招呼 (短消息 + 匹配模式)
    if len(text) <= 10:
        for pattern in GREETING_PATTERNS:
            if re.match(pattern, text, re.IGNORECASE):
                return MSG_GREETING

    # 行程相关
    for pattern in SCHEDULE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return MSG_SCHEDULE

    # 复杂任务 (优先级高，因为可能包含简单关键词)
    for pattern in COMPLEX_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return MSG_COMPLEX

    # 简单问题
    for pattern in SIMPLE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return MSG_SIMPLE

    # 默认: 根据长度判断
    if len(text) <= 20:
        return MSG_SIMPLE
    return MSG_COMPLEX


def should_ack_immediately(msg_type: str) -> bool:
    """是否需要立即回复"收到" """
    return msg_type in (MSG_COMPLEX, MSG_IMAGE)


def should_send_timeout(msg_type: str) -> bool:
    """是否需要超时提醒 """
    return msg_type in (MSG_COMPLEX, MSG_IMAGE)


def get_ack_message(msg_type: str) -> str:
    """获取确认消息 """
    if msg_type == MSG_IMAGE:
        return "📷 图片收到，正在识别..."
    if msg_type == MSG_COMPLEX:
        return "收到！小小正在处理..."
    return ""


def get_timeout_message(msg_type: str) -> str:
    """获取超时提醒消息 """
    if msg_type in (MSG_COMPLEX, MSG_IMAGE):
        return "还在处理中，请稍候..."
    return ""
