"""工具注册中心 - 所有 Agent 工具统一管理"""
import subprocess
import urllib.request
import urllib.parse
import json
import ssl
import re
import os
from datetime import datetime, timezone, timedelta
from langchain_core.tools import tool


# ============ 天气工具 (Open-Meteo API) ============

# WMO 天气代码映射
WMO_CODES = {
    0: ('晴', '☀'), 1: ('大部晴', '🌤'), 2: ('多云', '⛅'), 3: ('阴', '☁'),
    45: ('雾', '🌫'), 48: ('雾凇', '🌫'), 51: ('小毛毛雨', '🌧'), 53: ('毛毛雨', '🌧'),
    55: ('大毛毛雨', '🌧'), 61: ('小雨', '🌧'), 63: ('中雨', '🌧'), 65: ('大雨', '🌧'),
    71: ('小雪', '❄'), 73: ('中雪', '❄'), 75: ('大雪', '❄'), 77: ('雪粒', '❄'),
    80: ('小阵雨', '🌧'), 81: ('阵雨', '🌧'), 82: ('大阵雨', '🌧'),
    85: ('小阵雪', '❄'), 86: ('大阵雪', '❄'),
    95: ('雷暴', '⛈'), 96: ('雷暴+小冰雹', '⛈'), 99: ('雷暴+大冰雹', '⛈'),
}

def _geocode(city: str) -> tuple:
    """城市名转经纬度"""
    try:
        url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(city)}&count=1&language=zh"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        if data.get('results'):
            r = data['results'][0]
            return r['latitude'], r['longitude'], r.get('name', city)
        return None, None, city
    except Exception:
        return None, None, city

def _wmo_info(code: int) -> tuple:
    return WMO_CODES.get(code, ('未知', '🌤'))

@tool
def get_weather(city: str = "成都温江") -> str:
    """获取指定城市的天气预报，包括当前天气、早中晚预报、体感温度、紫外线等。
    输入格式：城市名，如 '成都温江'、'北京'、'上海'、'深圳南山'"""
    try:
        lat, lon, name = _geocode(city)
        if lat is None:
            return f"未找到城市: {city}"

        url = (f"https://api.open-meteo.com/v1/forecast?"
               f"latitude={lat}&longitude={lon}"
               f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,uv_index"
               f"&hourly=temperature_2m,weather_code,precipitation_probability"
               f"&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset"
               f"&timezone=Asia/Shanghai&forecast_days=1")
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())

        c = data['current']
        h_temp = data['hourly']['temperature_2m']
        h_code = data['hourly']['weather_code']
        h_rain = data['hourly']['precipitation_probability']
        daily = data['daily']

        cur_desc, cur_icon = _wmo_info(c['weather_code'])
        uv = c.get('uv_index', 0)
        uv_level = '低' if uv <= 2 else '中' if uv <= 5 else '高' if uv <= 7 else '极高'

        # 早中晚 (6点/12点/18点)
        def hour_info(h):
            desc, icon = _wmo_info(h_code[h])
            return f"{h_temp[h]}°C {icon} {desc} 降雨{h_rain[h]}%"

        result = f"📍 {name}\n"
        result += f"🌡 当前: {c['temperature_2m']}°C {cur_icon} {cur_desc}\n"
        result += f"💧 湿度: {c['relative_humidity_2m']}% | 💨 {c['wind_speed_10m']}km/h\n"
        result += f"🤒 体感: {c['apparent_temperature']}°C | 🔆 紫外线: {uv}({uv_level})\n\n"
        result += f"⏰ 早(6:00): {hour_info(6)}\n"
        result += f"🌤 午(12:00): {hour_info(12)}\n"
        result += f"🌙 晚(18:00): {hour_info(18)}\n"

        # 降雨时段
        rain_hours = [i for i in range(24) if h_rain[i] >= 40 or h_code[i] in (51,53,55,61,63,65,80,81,82)]
        if rain_hours:
            result += f"\n🌧 有雨时段: " + ", ".join([f"{h}:00" for h in rain_hours]) + " ☂记得带伞"

        return result
    except Exception as e:
        return f"天气查询失败: {str(e)}"


@tool
def get_rain_forecast(city: str = "成都温江") -> str:
    """检查未来几小时是否下雨，返回下雨概率和时间"""
    try:
        lat, lon, name = _geocode(city)
        if lat is None:
            return f"未找到城市: {city}"

        url = (f"https://api.open-meteo.com/v1/forecast?"
               f"latitude={lat}&longitude={lon}"
               f"&hourly=precipitation_probability,precipitation,weather_code"
               f"&timezone=Asia/Shanghai&forecast_days=1")
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())

        h_rain = data['hourly']['precipitation_probability']
        h_precip = data['hourly']['precipitation']
        h_code = data['hourly']['weather_code']

        rain_info = []
        for i in range(24):
            if h_rain[i] >= 30 or h_precip[i] > 0.1:
                desc, _ = _wmo_info(h_code[i])
                rain_info.append(f"  {i}:00 {desc} 降雨概率{h_rain[i]}% 降水量{h_precip[i]}mm")

        if rain_info:
            return f"🌧 {name}今日降雨预报:\n" + "\n".join(rain_info)
        return f"☀ {name}今日无降雨预报"
    except Exception as e:
        return f"降雨查询失败: {str(e)}"


# ============ 网络工具 ============

@tool
def web_search(query: str) -> str:
    """搜索互联网获取信息"""
    try:
        subprocess.run(
            ["agent-browser", "open", f"https://www.bing.com/search?q={urllib.parse.quote(query)}"],
            capture_output=True, text=True, timeout=30
        )
        result = subprocess.run(
            ["agent-browser", "snapshot", "-i"],
            capture_output=True, text=True, timeout=15
        )
        return result.stdout[:2000] if result.stdout else "未找到结果"
    except Exception as e:
        return f"搜索失败: {str(e)}"


@tool
def browse_page(url: str) -> str:
    """打开指定网页并获取页面文本内容"""
    try:
        subprocess.run(
            ["agent-browser", "open", url],
            capture_output=True, text=True, timeout=30
        )
        result = subprocess.run(
            ["agent-browser", "get", "text", "body"],
            capture_output=True, text=True, timeout=15
        )
        return result.stdout[:3000] if result.stdout else "页面为空"
    except Exception as e:
        return f"访问失败: {str(e)}"


@tool
def fetch_url_content(url: str) -> str:
    """用 HTTP 请求获取网页内容（纯文本），适合快速抓取"""
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            content = resp.read(5000).decode('utf-8', errors='ignore')
            text = re.sub(r'<[^>]+>', ' ', content)
            text = re.sub(r'\s+', ' ', text).strip()
            return text[:3000]
    except Exception as e:
        return f"抓取失败: {str(e)}"


@tool
def read_rss_feed(feed_url: str, max_items: int = 5) -> str:
    """读取 RSS 订阅源，返回最新文章标题和链接"""
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(feed_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            content = resp.read(20000).decode('utf-8', errors='ignore')
        items = re.findall(r'<item>.*?</item>', content, re.DOTALL)[:max_items]
        results = []
        for item in items:
            title = re.search(r'<title>(.*?)</title>', item, re.DOTALL)
            link = re.search(r'<link>(.*?)</link>', item, re.DOTALL)
            if title:
                t = re.sub(r'<!\[CDATA\[(.*?)\]\]>', r'\1', title.group(1)).strip()
                l = link.group(1).strip() if link else ""
                results.append(f"- {t}\n  {l}")
        return "\n".join(results) if results else "无内容"
    except Exception as e:
        return f"RSS 读取失败: {str(e)}"


# ============ 实用工具 ============

@tool
def get_current_time() -> str:
    """获取当前日期和时间"""
    now = datetime.now(timezone(timedelta(hours=8)))
    return now.strftime("%Y年%m月%d日 %H:%M:%S (北京时间)")


# ============ OCR 工具 ============

@tool
def ocr_image(image_path: str) -> str:
    """识别图片中的文字，支持中文和英文。
    输入: 图片文件路径 (本地路径，如 C:/Users/xxx/img.png)
    返回: 识别出的文字内容"""
    try:
        from rapidocr_onnxruntime import RapidOCR
        ocr = RapidOCR()
        result, _ = ocr(image_path)
        if result:
            texts = [line[1] for line in result]
            return "\n".join(texts)
        return "图片中未识别到文字"
    except Exception as e:
        return f"OCR识别失败: {str(e)}"


# ============ 行程管理 ============

SCHEDULE_FILE = os.path.expanduser("~/.weclaw/schedules.json")

def _load_schedules() -> list:
    try:
        if os.path.exists(SCHEDULE_FILE):
            with open(SCHEDULE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return []

def _save_schedules(schedules: list):
    os.makedirs(os.path.dirname(SCHEDULE_FILE), exist_ok=True)
    with open(SCHEDULE_FILE, 'w', encoding='utf-8') as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)

@tool
def add_schedule(title: str, time_str: str, location: str = "", notes: str = "") -> str:
    """添加行程/提醒事项。
    - title: 行程标题 (如 '团队会议')
    - time_str: 时间 (如 '2024-01-15 15:00' 或 '明天下午3点')
    - location: 地点 (可选)
    - notes: 备注 (可选)"""
    schedules = _load_schedules()
    schedule = {
        "id": len(schedules) + 1,
        "title": title,
        "time": time_str,
        "location": location,
        "notes": notes,
        "created": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
        "reminded": False,
    }
    schedules.append(schedule)
    _save_schedules(schedules)
    loc = f" {location}" if location else ""
    return f"已添加: {time_str} {title}{loc}"

@tool
def list_schedules(query: str = "") -> str:
    """查看行程列表。query 可选: '今天' '明天' '本周'"""
    schedules = _load_schedules()
    if not schedules:
        return "暂无行程安排"
    lines = []
    for s in schedules[-10:]:
        loc = f" {s['location']}" if s.get('location') else ""
        lines.append(f"• {s['time']} {s['title']}{loc}")
    return "\n".join(lines)

@tool
def delete_schedule(schedule_id: int) -> str:
    """删除指定行程。输入行程ID"""
    schedules = _load_schedules()
    for i, s in enumerate(schedules):
        if s['id'] == schedule_id:
            removed = schedules.pop(i)
            _save_schedules(schedules)
            return f"已删除: {removed['title']}"
    return f"未找到行程 #{schedule_id}"


# ============ 高铁查询工具 ============

@tool
def query_train_tickets(from_city: str, to_city: str, date: str = "今天") -> str:
    """查询高铁票信息。
    - from_city: 出发城市名，如 '成都'、'北京'
    - to_city: 到达城市名，如 '上海'、'广州'
    - date: 出行日期，如 '今天'、'明天'、'6月3日'、'2026-06-03'"""
    try:
        # 构建查询消息
        query = f"{from_city}到{to_city}的高铁票"
        if date:
            query += f"，{date}"
        
        # 调用opencode run命令
        cmd = ["/root/.nvm/versions/node/v22.22.1/bin/opencode", "run", query]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120  # 增加超时时间到120秒
        )
        
        # 合并stdout和stderr
        output = result.stdout + "\n" + result.stderr
        
        # 清理ANSI转义序列
        ansi_escape = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
        cleaned_output = ansi_escape.sub('', output)
        
        # 提取车票信息部分
        lines = cleaned_output.split('\n')
        ticket_lines = []
        in_ticket_section = False
        
        for line in lines:
            # 检测车票信息开始
            if '**G' in line and ('成都' in line or '北京' in line):
                in_ticket_section = True
                ticket_lines.append(line)
                continue
            
            # 如果在车票信息部分，继续收集
            if in_ticket_section:
                # 遇到空行或特定模式结束
                if line.strip() == '' and len(ticket_lines) > 5:
                    break
                # 收集车票信息行
                if any(keyword in line for keyword in ['→', '->', '商务座', '一等座', '二等座', '无座', '历时', '剩余', '有票']):
                    ticket_lines.append(line)
                # 遇到总结行结束
                elif '所有车次' in line or '建议' in line:
                    ticket_lines.append(line)
                    break
        
        # 如果找到了车票信息
        if ticket_lines:
            result_text = '\n'.join(ticket_lines)
            # 清理格式
            result_text = re.sub(r'\*\*(.*?)\*\*', r'\1', result_text)  # 移除markdown加粗
            return result_text.strip()
        
        # 如果没有找到车票信息，尝试其他方法
        # 查找包含车次信息的行
        for line in lines:
            if re.match(r'^\s*\*\*G\d+\*\*', line) or re.match(r'^\s*G\d+\s', line):
                # 收集后续行
                start_idx = lines.index(line)
                end_idx = min(start_idx + 10, len(lines))
                ticket_section = lines[start_idx:end_idx]
                return '\n'.join(ticket_section).strip()
        
        # 如果都没有，返回原始输出的一部分
        return f"查询完成，但未解析到车票信息。原始输出：{output[:1500]}..."
    except subprocess.TimeoutExpired:
        return "查询超时，请稍后重试"
    except Exception as e:
        return f"查询出错: {str(e)}"


# ============ 高铁查询工具 (新架构) ============

# 导入新的高铁查询工具
from tools.train_query import query_train_tickets as new_query_train_tickets


# ============ 工具注册表 ============

TOOL_REGISTRY = {
    # 天气
    "get_weather": get_weather,
    "get_rain_forecast": get_rain_forecast,
    # 网络
    "web_search": web_search,
    "browse_page": browse_page,
    "fetch_url_content": fetch_url_content,
    "read_rss_feed": read_rss_feed,
    # 实用
    "get_current_time": get_current_time,
    # OCR
    "ocr_image": ocr_image,
    # 行程
    "add_schedule": add_schedule,
    "list_schedules": list_schedules,
    "delete_schedule": delete_schedule,
    # 高铁查询 (新架构)
    "query_train_tickets": new_query_train_tickets,
}
