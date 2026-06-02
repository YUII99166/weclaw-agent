"""高铁票查询工具 - 独立封装"""
import subprocess
import json
import re
import os
from typing import Optional, Dict, Any
from langchain_core.tools import tool


class TrainTicketQuery:
    """高铁票查询工具类"""
    
    def __init__(self):
        self.opencode_path = "/root/.nvm/versions/node/v22.22.1/bin/opencode"
    
    def _run_opencode_command(self, query: str, timeout: int = 180) -> str:
        """运行opencode命令并返回输出"""
        try:
            cmd = [self.opencode_path, "run", query]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )
            return result.stdout + "\n" + result.stderr
        except subprocess.TimeoutExpired:
            return "查询超时，请稍后重试"
        except Exception as e:
            return f"查询出错: {str(e)}"
    
    def _clean_output(self, output: str) -> str:
        """清理输出，移除ANSI转义序列和日志"""
        # 移除ANSI转义序列
        ansi_escape = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
        cleaned = ansi_escape.sub('', output)
        
        # 移除日志行，但保留车票信息
        lines = cleaned.split('\n')
        filtered_lines = []
        for line in lines:
            # 跳过工具调用日志
            if '⚙' in line:
                continue
            # 跳过构建信息
            if line.strip().startswith('> build'):
                continue
            # 跳过Unknown行
            if 'Unknown' in line:
                continue
            # 保留非空行
            if line.strip():
                filtered_lines.append(line)
        
        # 如果过滤后没有内容，返回原始输出
        if not filtered_lines:
            return output
        
        return '\n'.join(filtered_lines).strip()
    
    def _parse_ticket_info(self, text: str) -> Dict[str, Any]:
        """解析车票信息"""
        result = {
            "trains": [],
            "summary": "",
            "success": False
        }
        
        # 提取车次信息
        train_pattern = r'\*\*(G\d+)\*\*\s+(.*?)\s+→\s+(.*?)\s*\n\s*(\d{2}:\d{2})\s*→\s*(\d{2}:\d{2})\s*（(.*?)）'
        matches = re.findall(train_pattern, text, re.DOTALL)
        
        for match in matches:
            train_no, from_station, to_station, depart_time, arrive_time, duration = match
            train_info = {
                "train_no": train_no,
                "from_station": from_station.strip(),
                "to_station": to_station.strip(),
                "depart_time": depart_time,
                "arrive_time": arrive_time,
                "duration": duration,
                "tickets": []
            }
            
            # 提取票价信息
            ticket_pattern = r'(商务座|一等座|二等座|无座)[：:]\s*(剩余(\d+)张|有票)\s*(\d+)元'
            ticket_matches = re.findall(ticket_pattern, text)
            
            for ticket_match in ticket_matches:
                seat_type, availability, count, price = ticket_match
                ticket_info = {
                    "seat_type": seat_type,
                    "availability": availability,
                    "count": int(count) if count else None,
                    "price": int(price)
                }
                train_info["tickets"].append(ticket_info)
            
            result["trains"].append(train_info)
        
        if result["trains"]:
            result["success"] = True
            result["summary"] = f"查询到{len(result['trains'])}个车次"
        else:
            result["summary"] = "未查询到车票信息"
        
        return result
    
    def query(self, from_city: str, to_city: str, date: str = "今天") -> str:
        """查询高铁票信息"""
        # 构建查询消息
        query = f"{from_city}到{to_city}的高铁票"
        if date:
            query += f"，{date}"
        
        # 运行查询
        raw_output = self._run_opencode_command(query)
        
        # 清理输出
        cleaned_output = self._clean_output(raw_output)
        
        # 直接返回清理后的输出
        return cleaned_output
    
    def _format_ticket_info(self, parsed_info: Dict, from_city: str, to_city: str, date: str) -> str:
        """格式化车票信息"""
        lines = []
        lines.append(f"{from_city} → {to_city} ({date})")
        lines.append("=" * 30)
        
        for train in parsed_info["trains"]:
            lines.append(f"\n🚄 {train['train_no']}")
            lines.append(f"📍 {train['from_station']} → {train['to_station']}")
            lines.append(f"🕐 {train['depart_time']} → {train['arrive_time']} ({train['duration']})")
            
            if train["tickets"]:
                lines.append("💰 票价信息:")
                for ticket in train["tickets"]:
                    availability = f"剩余{ticket['count']}张" if ticket['count'] else ticket['availability']
                    lines.append(f"  • {ticket['seat_type']}: {availability} {ticket['price']}元")
        
        return '\n'.join(lines)


# 创建全局实例
train_query = TrainTicketQuery()


@tool
def query_train_tickets(
    from_city: str,
    to_city: str,
    date: str = "今天"
) -> str:
    """查询高铁票信息，返回车次、时间、票价等详细信息。
    
    Args:
        from_city: 出发城市名，如 '成都'、'北京'、'上海'、'广州'
        to_city: 到达城市名，如 '成都'、'北京'、'上海'、 '广州'
        date: 出行日期，如 '今天'、'明天'、'后天'、'6月3日'、'2026-06-03'
    
    Returns:
        结构化的车票信息，包含车次、时间、车站、票价等
    """
    try:
        result = train_query.query(from_city, to_city, date)
        return result
    except Exception as e:
        return f"查询出错: {str(e)}"