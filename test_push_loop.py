"""每分钟推送测试 - 日程和天气新闻分开"""
import os
import sys
import time
import logging

sys.path.insert(0, os.path.dirname(__file__))

env_path = os.path.join(os.path.dirname(__file__), '.env')
if os.path.exists(env_path):
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())

from chains.scheduler import (
    get_weather, fetch_news, get_today_schedules,
    check_rain_alert, send_wechat
)
from datetime import datetime, timezone, timedelta

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
logger = logging.getLogger("推送测试")

TARGETS = [t.strip() for t in os.getenv("SCHEDULER_TARGETS", "").split(",") if t.strip()]


def format_weather_card(data: dict) -> str:
    if not data:
        return "❌ 天气获取失败"
    c = data['current_condition'][0]
    h = data['weather'][0]['hourly']
    desc = c['weatherDesc'][0]['value']

    def ic(d):
        d = d.lower()
        if 'sun' in d or 'clear' in d: return '☀'
        if 'cloud' in d: return '☁'
        if 'rain' in d: return '🌧'
        return '🌤'

    txt = f"📍 成都·温江\n"
    txt += f"{ic(desc)} {desc} {c['temp_C']}°C\n"
    txt += f"💧 湿度{c['humidity']}%  💨 风速{c['windspeedKmph']}km/h"

    rain_hours = [x for x in h if float(x.get('precipMM', '0')) > 0.5 or 'rain' in x['weatherDesc'][0]['value'].lower()]
    if rain_hours:
        txt += f"\n🌧 降雨时段: " + ", ".join([f"{x['time'][:2]}:00" for x in rain_hours]) + "  ☂记得带伞"

    return txt


def format_news_card(news: str) -> str:
    if not news:
        return "暂无AI新闻"
    items = news.strip().split("\n")
    lines = []
    for item in items:
        item = item.lstrip("- ").strip()
        if item:
            lines.append(f"• {item}")
    return "\n".join(lines)


def build_weather_news_msg():
    now = datetime.now(timezone(timedelta(hours=8)))
    weather = get_weather()
    weather_text = format_weather_card(weather)
    news = fetch_news()
    news_text = format_news_card(news)
    rain = check_rain_alert(weather)

    msg = f"🏠 管家小小为您播报\n⏰ {now.strftime('%m月%d日 %H:%M')}\n\n"
    msg += f"【天气】\n{weather_text}\n\n"
    msg += f"【AI动态】\n{news_text}"
    if rain:
        msg += f"\n\n⚠ {rain}"
    return msg


def build_schedule_msg():
    now = datetime.now(timezone(timedelta(hours=8)))
    schedules = get_today_schedules()

    if not schedules:
        return None

    msg = f"⏰ 小小为您提醒\n\n"
    for s in schedules:
        loc = f" {s['location']}" if s.get('location') else ""
        note = f" {s['notes']}" if s.get('notes') else ""
        msg += f"• {s['time']} {s['title']}{loc}{note}\n"
    return msg.strip()


def broadcast(text):
    for t in TARGETS:
        ok = send_wechat(t, text)
        logger.info(f"  → {t[:20]}... {'✅' if ok else '❌'}")
        time.sleep(2)  # 每条间隔2秒


def main():
    if not TARGETS:
        print("❌ 未配置 SCHEDULER_TARGETS")
        return

    print(f"📤 推送目标: {TARGETS}")
    print("⏱ 每60秒推送一次，Ctrl+C 停止\n")

    count = 0
    while True:
        count += 1
        try:
            # 天气+新闻
            msg1 = build_weather_news_msg()
            logger.info(f"[{count}] 天气+新闻:\n{msg1}\n")
            broadcast(msg1)
            time.sleep(10)  # 间隔10秒再发日程

            # 日程（有行程才推）
            msg2 = build_schedule_msg()
            if msg2:
                logger.info(f"[{count}] 日程:\n{msg2}\n")
                broadcast(msg2)
            else:
                logger.info(f"[{count}] 今日无行程，跳过日程推送\n")
        except Exception as e:
            logger.error(f"推送失败: {e}")
        time.sleep(48)  # 剩余等待时间


if __name__ == "__main__":
    main()
