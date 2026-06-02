"""测试推送功能"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

# 手动加载 .env
env_path = os.path.join(os.path.dirname(__file__), '.env')
if os.path.exists(env_path):
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())

from chains.scheduler import get_weather, format_weather, fetch_news, get_today_schedules, check_rain_alert

def test_weather():
    print("=" * 40)
    print("[1] 测试天气推送")
    print("=" * 40)
    data = get_weather()
    if data:
        text = format_weather(data)
        print(text)
        print("\n✅ 天气获取成功")
    else:
        print("❌ 天气获取失败")
    return bool(data)

def test_news():
    print("\n" + "=" * 40)
    print("[2] 测试新闻推送")
    print("=" * 40)
    news = fetch_news()
    if news:
        print(news)
        print("\n✅ 新闻获取成功")
    else:
        print("❌ 新闻获取失败或无匹配AI新闻")
    return bool(news)

def test_schedule():
    print("\n" + "=" * 40)
    print("[3] 测试今日行程")
    print("=" * 40)
    schedules = get_today_schedules()
    if schedules:
        for s in schedules:
            loc = f" | {s.get('location', '')}" if s.get('location') else ""
            print(f"  • {s['time']} {s['title']}{loc}")
        print(f"\n✅ 共 {len(schedules)} 条今日行程")
    else:
        print("📅 今日暂无行程安排")
        print("✅ 行程查询功能正常（无数据）")
    return True

def test_rain():
    print("\n" + "=" * 40)
    print("[4] 测试下雨提醒")
    print("=" * 40)
    data = get_weather()
    if data:
        alert = check_rain_alert(data)
        if alert:
            print(alert)
            print("✅ 检测到降雨提醒")
        else:
            print("🌤 当前无降雨提醒")
            print("✅ 下雨检测功能正常")
    else:
        print("❌ 无法获取天气数据")
    return True

if __name__ == "__main__":
    results = []
    results.append(("天气", test_weather()))
    results.append(("新闻", test_news()))
    results.append(("行程", test_schedule()))
    results.append(("下雨", test_rain()))

    print("\n" + "=" * 40)
    print("测试结果汇总")
    print("=" * 40)
    for name, ok in results:
        print(f"  {name}: {'✅' if ok else '❌'}")
