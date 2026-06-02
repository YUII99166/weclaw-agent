"""小小 - 智能推送调度器 v2
推送类型：
1. 🏠 早安推送 (07:30) - 天气 + 今日行程 + AI新闻
2. ⏰ 行程提醒 (早上列出 + 提前20分钟)
3. 🔧 工具推荐 (12:00)
4. 🌧 下雨提醒 (提前20分钟)
"""
import os
import time
import subprocess
import json
import logging
import re
from datetime import datetime, timezone, timedelta

logger = logging.getLogger("小小-调度器")

TARGETS = []
REMIND_BEFORE_MINUTES = 20

# 缓存
_weather_cache = None
_weather_cache_time = 0
CACHE_TTL = 600

# 提醒记录 (避免重复)
_reminded_items = set()
_rain_reminded_hours = set()  # 已提醒过的下雨小时

# 每日重置
_last_reset_date = ""


def send_wechat(to_user: str, text: str) -> bool:
    weclaw_api = os.getenv("WECLAW_API_ADDR", "http://127.0.0.1:18011")
    data = json.dumps({"to": to_user, "text": text}).encode("utf-8")
    req = __import__('urllib.request', fromlist=['Request']).Request(
        f"{weclaw_api}/api/send", data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with __import__('urllib.request', fromlist=['urlopen']).urlopen(req, timeout=30) as resp:
            return True
    except Exception as e:
        logger.error(f"发送失败: {e}")
        return False


def broadcast(text: str):
    for t in TARGETS:
        send_wechat(t, text)
        time.sleep(2)


# ============ 天气 ============

def get_weather() -> dict:
    global _weather_cache, _weather_cache_time
    now = time.time()
    if _weather_cache and (now - _weather_cache_time) < CACHE_TTL:
        return _weather_cache
    try:
        import urllib.request, urllib.parse, json as _json
        # 成都温江坐标
        url = ("https://api.open-meteo.com/v1/forecast?"
               "latitude=30.68&longitude=103.85"
               "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
               "&hourly=temperature_2m,weather_code,precipitation_probability"
               "&daily=weather_code,temperature_2m_max,temperature_2m_min"
               "&timezone=Asia/Shanghai&forecast_days=1")
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read().decode())
        _weather_cache = data
        _weather_cache_time = now
        return data
    except Exception as e:
        logger.error(f"天气获取失败: {e}")
    return _weather_cache or {}


WMO_CODES = {
    0: ('晴', '☀'), 1: ('大部晴', '🌤'), 2: ('多云', '⛅'), 3: ('阴', '☁'),
    45: ('雾', '🌫'), 48: ('雾凇', '🌫'), 51: ('小毛毛雨', '🌧'), 53: ('毛毛雨', '🌧'),
    55: ('大毛毛雨', '🌧'), 61: ('小雨', '🌧'), 63: ('中雨', '🌧'), 65: ('大雨', '🌧'),
    71: ('小雪', '❄'), 73: ('中雪', '❄'), 75: ('大雪', '❄'),
    80: ('小阵雨', '🌧'), 81: ('阵雨', '🌧'), 82: ('大阵雨', '🌧'),
    95: ('雷暴', '⛈'), 96: ('雷暴冰雹', '⛈'), 99: ('雷暴大冰雹', '⛈'),
}

def format_weather(data: dict, city: str = "成都温江") -> str:
    if not data:
        return "天气获取失败"
    c = data['current']
    h_temp = data['hourly']['temperature_2m']
    h_code = data['hourly']['weather_code']
    h_rain = data['hourly']['precipitation_probability']

    desc, icon = WMO_CODES.get(c['weather_code'], ('未知', '🌤'))
    txt = f"📍 {city}\n"
    txt += f"🌡 {c['temperature_2m']}°C {icon} {desc} 💧{c['relative_humidity_2m']}%"

    rain_hours = [i for i in range(24) if h_rain[i] >= 40 or h_code[i] in (51,53,55,61,63,65,80,81,82)]
    if rain_hours:
        txt += f" 🌧有雨" + ",".join([f"{h}点" for h in rain_hours]) + "☂"

    return txt


def check_rain_alert(data: dict) -> str:
    """检查是否需要下雨提醒 (提前20分钟)"""
    if not data:
        return ""
    now = datetime.now(timezone(timedelta(hours=8)))
    h_rain = data.get('hourly', {}).get('precipitation_probability', [])
    h_code = data.get('hourly', {}).get('weather_code', [])

    for i in range(min(24, len(h_rain))):
        if i == now.hour or i == now.hour + 1:
            chance = h_rain[i] if i < len(h_rain) else 0
            code = h_code[i] if i < len(h_code) else 0
            is_rain = chance >= 50 or code in (51,53,55,61,63,65,80,81,82,95,96,99)
            if is_rain:
                if i == now.hour:
                    return f"🌧 正在下雨呢，出门记得带伞哦~"
                else:
                    minutes_away = 60 - now.minute
                    if minutes_away <= 20:
                        return f"🌧 预计{minutes_away}分钟后下雨\n☂ 客官出门记得带伞~"
    return ""


# ============ 行程管理 ============

def load_schedules() -> list:
    schedule_file = os.path.expanduser("~/.weclaw/schedules.json")
    try:
        if os.path.exists(schedule_file):
            with open(schedule_file, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return []


def save_schedules(schedules: list):
    schedule_file = os.path.expanduser("~/.weclaw/schedules.json")
    os.makedirs(os.path.dirname(schedule_file), exist_ok=True)
    with open(schedule_file, 'w', encoding='utf-8') as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)


def parse_schedule_time(time_str: str) -> datetime:
    """解析行程时间"""
    now = datetime.now(timezone(timedelta(hours=8)))
    time_str = time_str.strip()

    # "2024-01-15 15:00" 格式
    for fmt in ["%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%m-%d %H:%M", "%m/%d %H:%M"]:
        try:
            dt = datetime.strptime(time_str, fmt)
            if dt.year == 1900:
                dt = dt.replace(year=now.year)
            return dt.replace(tzinfo=timezone(timedelta(hours=8)))
        except ValueError:
            continue

    # "明天下午3点" 格式
    base = now
    if "明天" in time_str:
        base = now + timedelta(days=1)
    elif "后天" in time_str:
        base = now + timedelta(days=2)

    hour_match = re.search(r'(\d{1,2})[点时:](\d{0,2})', time_str)
    if hour_match:
        hour = int(hour_match.group(1))
        minute = int(hour_match.group(2)) if hour_match.group(2) else 0
        if "下午" in time_str and hour < 12:
            hour += 12
        return base.replace(hour=hour, minute=minute, second=0, microsecond=0)

    return None


def get_today_schedules() -> list:
    """获取今日行程"""
    now = datetime.now(timezone(timedelta(hours=8)))
    today_str = now.strftime("%Y-%m-%d")
    schedules = load_schedules()
    today = []
    for s in schedules:
        time_str = s.get('time', '')
        if today_str in time_str or "今天" in time_str:
            today.append(s)
        else:
            dt = parse_schedule_time(time_str)
            if dt and dt.date() == now.date():
                today.append(s)
    return today


def check_schedule_reminders():
    """检查行程提醒 - 只提醒两次：提前20分钟和8分钟"""
    global _reminded_items
    now = datetime.now(timezone(timedelta(hours=8)))
    schedules = load_schedules()
    updated = False

    for s in schedules:
        schedule_id = s.get('id')
        title = s.get('title', '')
        remind_key_20 = f"{schedule_id}_{title}_20min"
        remind_key_8 = f"{schedule_id}_{title}_8min"

        # 检查是否已经提醒过（从文件和内存双重检查）
        reminded_20 = s.get('reminded_20', False) or remind_key_20 in _reminded_items
        reminded_8 = s.get('reminded_8', False) or remind_key_8 in _reminded_items

        # 如果两次提醒都已经完成，跳过
        if reminded_20 and reminded_8:
            continue

        schedule_time = parse_schedule_time(s.get('time', ''))
        if not schedule_time:
            continue

        diff_minutes = (schedule_time - now).total_seconds() / 60

        # 提前20分钟提醒（只提醒一次）
        if 0 < diff_minutes <= 20 and not reminded_20:
            loc = f"\n📍 {s['location']}" if s.get('location') else ""
            note = f"\n📝 {s['notes']}" if s.get('notes') else ""
            msg = f"⏰ 小小为您提醒\n\n"
            msg += f"📋 {s['title']}\n"
            msg += f"🕐 {s['time']}{loc}{note}\n\n"
            msg += f"⏱ 还有约{int(diff_minutes)}分钟开始，记得准备哦~"
            broadcast(msg)
            _reminded_items.add(remind_key_20)
            s['reminded_20'] = True
            updated = True
            logger.info(f"行程提醒(20分钟): {s['title']}")

        # 提前8分钟提醒（只提醒一次）
        if 0 < diff_minutes <= 8 and not reminded_8:
            loc = f"\n📍 {s['location']}" if s.get('location') else ""
            note = f"\n📝 {s['notes']}" if s.get('notes') else ""
            msg = f"⏰ 小小再次提醒\n\n"
            msg += f"📋 {s['title']}\n"
            msg += f"🕐 {s['time']}{loc}{note}\n\n"
            msg += f"⏱ 还有约{int(diff_minutes)}分钟开始，马上就要开始啦~"
            broadcast(msg)
            _reminded_items.add(remind_key_8)
            s['reminded_8'] = True
            updated = True
            logger.info(f"行程提醒(8分钟): {s['title']}")

        # 已过期
        if diff_minutes < -30:
            s['reminded'] = True
            updated = True

    if updated:
        save_schedules(schedules)


# ============ 新闻 ============

def fetch_news() -> str:
    import subprocess, re
    news_items = []
    sources = [
        ("36氪", "https://36kr.com/feed"),
        ("HackerNews", "https://hnrss.org/newest?q=AI+OR+LLM+OR+GPT+OR+Claude+OR+DeepSeek"),
    ]
    keywords = ['OpenAI', 'GPT', 'Claude', 'Anthropic', 'DeepSeek', 'Gemini',
                'Llama', 'AI', 'LLM', '模型', '强化学习', 'Agent', '推理']
    for name, url in sources:
        try:
            result = subprocess.run(
                ['curl', '-s', '-L', '--max-time', '10', url],
                capture_output=True, timeout=15
            )
            if result.returncode == 0 and result.stdout:
                content = result.stdout.decode('utf-8', errors='ignore')
                items = re.findall(r'<item>.*?</item>', content, re.DOTALL)
                for item in items[:10]:
                    title_m = re.search(r'<title>(.*?)</title>', item, re.DOTALL)
                    if title_m:
                        t = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', title_m.group(1)).strip()
                        t = re.sub(r'<[^>]+>', '', t).strip()
                        if any(k.lower() in t.lower() for k in keywords):
                            news_items.append(f"[{name}] {t}")
        except Exception:
            pass
    raw = "\n".join([f"- {n}" for n in news_items[:5]]) if news_items else ""
    if raw:
        translated = translate_news(raw)
        # 按分号拆分为独立行
        lines = []
        for line in (translated or raw).split("\n"):
            line = line.lstrip("- ").strip()
            if not line:
                continue
            # 拆分中英文分号
            parts = []
            for part in re.split(r'[;；]', line):
                part = part.strip()
                if part:
                    # 保留 [来源] 前缀
                    if parts and not part.startswith("["):
                        part = parts[0].split("]")[0] + "] " + part
                    parts.append(part)
            lines.extend(parts)
        return "\n".join([f"- {l}" for l in lines[:6]])
    return ""


def call_llm(agent_factory, prompt: str) -> str:
    try:
        agent = agent_factory()
        return agent.generate_report(prompt)
    except Exception as e:
        logger.error(f"LLM调用失败: {e}")
        return ""


def translate_news(news_text: str) -> str:
    """将英文新闻翻译成中文"""
    if not news_text:
        return ""
    import urllib.request
    api_key = os.getenv("LLM_API_KEY", "")
    base_url = os.getenv("LLM_BASE_URL", "https://api.xiaomimimo.com/v1")
    if not api_key:
        return news_text

    prompt = f"将以下新闻标题翻译成中文，保留[来源]前缀，每条一行，不要加其他内容:\n{news_text}"
    data = json.dumps({
        "model": os.getenv("LLM_MODEL", "mimo-v2.5"),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 500,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url}/chat/completions", data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.error(f"翻译失败: {e}")
        return news_text


# ============ 饮食建议 ============

def generate_diet_suggestion(agent_factory=None) -> str:
    """生成每日饮食建议"""
    now = datetime.now(timezone(timedelta(hours=8)))
    weekday = now.strftime("%A")
    weekdays_cn = {
        "Monday": "周一", "Tuesday": "周二", "Wednesday": "周三",
        "Thursday": "周四", "Friday": "周五", "Saturday": "周六", "Sunday": "周日"
    }
    day_cn = weekdays_cn.get(weekday, weekday)

    weather = get_weather()
    weather_hint = ""
    if weather:
        temp = weather.get('current', {}).get('temperature_2m', 25)
        if temp > 30:
            weather_hint = "天气炎热，建议清淡饮食"
        elif temp < 10:
            weather_hint = "天气寒冷，建议温热食物"
        else:
            weather_hint = "天气宜人"

    prompt = f"""今天是{day_cn}，{weather_hint}。
请用以下格式推荐一种水果（不要用markdown）：

管家小小为您推荐

🍎 今日水果：XX
• 理由1（简短）
• 理由2（简短）
• 理由3（简短）

要求：
1. 只推荐一种水果
2. 三条理由各一句话，10字以内
3. 语气亲切自然"""

    try:
        import urllib.request
        api_key = os.getenv("LLM_API_KEY", "")
        base_url = os.getenv("LLM_BASE_URL", "https://api.xiaomimimo.com/v1")
        model = os.getenv("LLM_MODEL", "mimo-v2.5")

        data = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 800,
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{base_url}/chat/completions", data=data,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.error(f"饮食建议生成失败: {e}")
        return ""


# ============ 主调度器 ============

def run_scheduler(agent_factory):
    global TARGETS, _reminded_items, _last_reset_date

    enabled = os.getenv("SCHEDULER_ENABLED", "false").lower() == "true"
    if not enabled:
        return

    TARGETS = [t.strip() for t in os.getenv("SCHEDULER_TARGETS", "").split(",") if t.strip()]
    if not TARGETS:
        return

    daily_time = os.getenv("DAILY_REPORT_TIME", "07:30")
    tool_time = os.getenv("TOOL_RECOMMEND_TIME", "12:00")
    diet_time = os.getenv("DIET_SUGGESTION_TIME", "10:00")

    logger.info("===== 小小调度器 v2 =====")
    logger.info(f"早安推送: {daily_time}")
    logger.info(f"工具推荐: {tool_time}")
    logger.info(f"饮食建议: {diet_time}")
    logger.info(f"行程提醒: 提前{REMIND_BEFORE_MINUTES}分钟")

    last_daily = ""
    last_tools = ""
    last_diet = ""
    last_rain_check = -1

    while True:
        now = datetime.now(timezone(timedelta(hours=8)))
        today = now.strftime("%Y-%m-%d")
        current_time = now.strftime("%H:%M")

        # 每日重置提醒记录
        if _last_reset_date != today:
            _reminded_items = set()
            _rain_reminded_hours.clear()
            _last_reset_date = today

        # ===== 1. 行程提醒 (每分钟检查) =====
        check_schedule_reminders()

        # ===== 2. 下雨提醒 (每10分钟检查) =====
        if now.minute % 10 == 0 and now.minute != last_rain_check:
            last_rain_check = now.minute
            weather = get_weather()
            alert = check_rain_alert(weather)
            if alert and now.hour not in _rain_reminded_hours:
                broadcast("客官，小小提醒您~")
                time.sleep(3)
                broadcast(alert)
                _rain_reminded_hours.add(now.hour)

        # ===== 3. 早安推送 (天气+新闻一条，日程一条) =====
        if current_time == daily_time and last_daily != today:
            logger.info("生成早安推送...")

            # 问候语
            broadcast("早上好呀客官~ 小小小来给您请安啦")
            time.sleep(3)

            weather = get_weather()
            weather_text = format_weather(weather)

            news = fetch_news()
            if not news:
                news = call_llm(agent_factory, "用1句话介绍今天最重要的1条AI新闻。")

            # 第一条：天气+新闻
            msg1 = f"🏠 管家小小为您播报\n"
            msg1 += f"⏰ {now.strftime('%m月%d日 %H:%M')}\n\n"
            msg1 += f"【天气】\n{weather_text}\n\n"
            msg1 += f"【AI动态】\n{news if news else '暂无新闻'}"
            broadcast(msg1)
            logger.info("天气+新闻已发送")
            time.sleep(10)

            # 第二条：日程
            today_schedules = get_today_schedules()
            if today_schedules:
                broadcast("客官，小小来提醒您今天的安排啦~")
                time.sleep(3)
                msg2 = ""
                for s in today_schedules:
                    msg2 += f"📌 {s['title']}\n"
                    msg2 += f"🕐 {s['time']}\n"
                    if s.get('location'):
                        msg2 += f"📍 {s['location']}\n"
                    if s.get('notes'):
                        msg2 += f"📝 {s['notes']}\n"
                broadcast(msg2.strip())
                logger.info("日程已发送")
            else:
                logger.info("今日无行程，跳过日程推送")

            last_daily = today
            logger.info("早安推送完成")

        # ===== 4. 工具推荐 =====
        if current_time == tool_time and last_tools != today:
            logger.info("生成工具推荐...")
            broadcast("客官，小小来给您推荐好用的工具啦~")
            time.sleep(3)
            report = call_llm(agent_factory, "推荐3个AI工具或开源项目，每个2句话，附链接。")
            if report:
                broadcast(f"🔧 工具推荐\n\n{report}")
            last_tools = today

        # ===== 5. 饮食建议 =====
        if current_time == diet_time and last_diet != today:
            logger.info("生成饮食建议...")
            broadcast("客官，小小来给您推荐今日水果啦~")
            time.sleep(3)
            suggestion = generate_diet_suggestion(agent_factory)
            if suggestion:
                broadcast(suggestion)
                logger.info("饮食建议已发送")
            last_diet = today

        time.sleep(30)
