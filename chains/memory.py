"""两级记忆系统
L1: 会话上下文 (内存) - 最近N轮对话 + 用户画像
L2: 长期记忆 (SQLite) - 用户画像、偏好、会话摘要、重要信息
"""
import os
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from typing import Optional

MEMORY_DIR = os.path.expanduser("~/.weclaw/memory")
DB_PATH = os.path.join(MEMORY_DIR, "memory.db")

TZ_CN = timezone(timedelta(hours=8))


def _now() -> str:
    return datetime.now(TZ_CN).strftime("%Y-%m-%d %H:%M")


class UserProfile:
    """用户画像"""

    FIELDS = [
        "nickname",       # 昵称
        "gender",         # 性别
        "age_group",      # 年龄段
        "location",       # 所在地
        "occupation",     # 职业
        "personality",    # 性格特点
        "interests",      # 兴趣爱好 (JSON数组)
        "comm_style",     # 沟通风格偏好
        "important_dates",  # 重要日期 (JSON)
        "notes",          # 备注
    ]

    def __init__(self):
        for f in self.FIELDS:
            setattr(self, f, "")

    def to_dict(self) -> dict:
        return {f: getattr(self, f) for f in self.FIELDS if getattr(self, f)}

    def from_dict(self, data: dict):
        for f in self.FIELDS:
            if f in data and data[f]:
                setattr(self, f, data[f])
        return self

    def format_prompt(self) -> str:
        """格式化为系统提示片段"""
        d = self.to_dict()
        if not d:
            return ""
        lines = ["用户画像:"]
        labels = {
            "nickname": "昵称", "gender": "性别", "age_group": "年龄段",
            "location": "所在地", "occupation": "职业", "personality": "性格",
            "interests": "兴趣", "comm_style": "沟通风格",
            "important_dates": "重要日期", "notes": "备注",
        }
        for k, v in d.items():
            lines.append(f"  - {labels.get(k, k)}: {v}")
        return "\n".join(lines)


class MemoryManager:
    """两级记忆管理器"""

    def __init__(self, user_id: str, max_context: int = 10):
        self.user_id = user_id
        self.max_context = max_context
        self._context: list[dict] = []  # L1: 会话上下文
        self._profile = UserProfile()   # 用户画像 (从DB加载)
        self._ensure_dirs()
        self._init_db()
        self._load_profile()

    def _ensure_dirs(self):
        os.makedirs(MEMORY_DIR, exist_ok=True)

    def _init_db(self):
        """初始化 SQLite 数据库"""
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        # 用户画像表
        c.execute('''CREATE TABLE IF NOT EXISTS user_profiles (
            user_id TEXT PRIMARY KEY,
            nickname TEXT DEFAULT '',
            gender TEXT DEFAULT '',
            age_group TEXT DEFAULT '',
            location TEXT DEFAULT '',
            occupation TEXT DEFAULT '',
            personality TEXT DEFAULT '',
            interests TEXT DEFAULT '[]',
            comm_style TEXT DEFAULT '',
            important_dates TEXT DEFAULT '{}',
            notes TEXT DEFAULT '',
            updated_at TEXT
        )''')

        # 用户偏好表
        c.execute('''CREATE TABLE IF NOT EXISTS user_prefs (
            user_id TEXT,
            key TEXT,
            value TEXT,
            updated_at TEXT,
            PRIMARY KEY (user_id, key)
        )''')

        # 对话摘要表
        c.execute('''CREATE TABLE IF NOT EXISTS conversation_summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            summary TEXT,
            topics TEXT,
            created_at TEXT
        )''')

        # 重要信息表
        c.execute('''CREATE TABLE IF NOT EXISTS important_info (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            category TEXT,
            content TEXT,
            created_at TEXT
        )''')

        # 历史行程表
        c.execute('''CREATE TABLE IF NOT EXISTS schedule_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            title TEXT,
            time_str TEXT,
            location TEXT,
            notes TEXT,
            status TEXT DEFAULT 'completed',
            created_at TEXT
        )''')

        conn.commit()
        conn.close()

    # ========== L1: 会话上下文 ==========

    def add_context(self, role: str, content: str):
        """添加到会话上下文"""
        self._context.append({"role": role, "content": content})
        if len(self._context) > self.max_context * 2:
            old = self._context[:-self.max_context * 2]
            self._summarize_old(old)
            self._context = self._context[-self.max_context * 2:]

    def get_context(self) -> list:
        """获取会话上下文"""
        return self._context.copy()

    def clear_context(self):
        """清空会话上下文 (不影响长期记忆)"""
        self._context.clear()

    def _summarize_old(self, messages: list):
        """将旧对话摘要存入长期记忆"""
        if len(messages) < 4:
            return
        user_msgs = [m["content"] for m in messages if m["role"] == "user"]
        ai_msgs = [m["content"] for m in messages if m["role"] == "assistant"]
        if not user_msgs:
            return
        # 提取关键点
        topics = "; ".join(user_msgs[:3])
        summary_parts = []
        for u, a in zip(user_msgs[:5], ai_msgs[:5]):
            summary_parts.append(f"用户问:{u[:50]} | 回复:{a[:50]}")
        summary = " | ".join(summary_parts)
        self.save_summary(summary, topics)

    # ========== L2: 长期记忆 (SQLite) ==========

    # ---------- 用户画像 ----------

    def _load_profile(self):
        """从DB加载用户画像"""
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT * FROM user_profiles WHERE user_id=?', (self.user_id,))
        row = c.fetchone()
        conn.close()
        if row:
            # row: user_id, nickname, gender, age_group, location, occupation,
            #       personality, interests, comm_style, important_dates, notes, updated_at
            self._profile.from_dict({
                "nickname": row[1], "gender": row[2], "age_group": row[3],
                "location": row[4], "occupation": row[5], "personality": row[6],
                "interests": row[7], "comm_style": row[8],
                "important_dates": row[9], "notes": row[10],
            })

    def get_profile(self) -> UserProfile:
        return self._profile

    def update_profile(self, **kwargs):
        """更新用户画像字段"""
        for k, v in kwargs.items():
            if k in UserProfile.FIELDS and v:
                setattr(self._profile, k, str(v))
        self._save_profile()

    def _save_profile(self):
        """保存用户画像到DB"""
        p = self._profile
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT OR REPLACE INTO user_profiles
                     (user_id, nickname, gender, age_group, location, occupation,
                      personality, interests, comm_style, important_dates, notes, updated_at)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                  (self.user_id, p.nickname, p.gender, p.age_group, p.location,
                   p.occupation, p.personality, p.interests, p.comm_style,
                   p.important_dates, p.notes, _now()))
        conn.commit()
        conn.close()

    # ---------- 用户偏好 ----------

    def save_preference(self, key: str, value: str):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT OR REPLACE INTO user_prefs (user_id, key, value, updated_at)
                     VALUES (?, ?, ?, ?)''', (self.user_id, key, value, _now()))
        conn.commit()
        conn.close()

    def get_preference(self, key: str) -> Optional[str]:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT value FROM user_prefs WHERE user_id=? AND key=?',
                  (self.user_id, key))
        row = c.fetchone()
        conn.close()
        return row[0] if row else None

    def get_all_preferences(self) -> dict:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('SELECT key, value FROM user_prefs WHERE user_id=?', (self.user_id,))
        rows = c.fetchall()
        conn.close()
        return {row[0]: row[1] for row in rows}

    # ---------- 对话摘要 ----------

    def save_summary(self, summary: str, topics: str = ""):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT INTO conversation_summaries (user_id, summary, topics, created_at)
                     VALUES (?, ?, ?, ?)''', (self.user_id, summary, topics, _now()))
        conn.commit()
        conn.close()

    def get_summaries(self, limit: int = 5) -> list:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''SELECT summary, topics, created_at FROM conversation_summaries
                     WHERE user_id=? ORDER BY created_at DESC LIMIT ?''',
                  (self.user_id, limit))
        rows = c.fetchall()
        conn.close()
        return [{"summary": r[0], "topics": r[1], "created": r[2]} for r in rows]

    # ---------- 重要信息 ----------

    def save_important_info(self, category: str, content: str):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT INTO important_info (user_id, category, content, created_at)
                     VALUES (?, ?, ?, ?)''', (self.user_id, category, content, _now()))
        conn.commit()
        conn.close()

    def get_important_info(self, category: str = None, limit: int = 10) -> list:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        if category:
            c.execute('''SELECT category, content, created_at FROM important_info
                         WHERE user_id=? AND category=? ORDER BY created_at DESC LIMIT ?''',
                      (self.user_id, category, limit))
        else:
            c.execute('''SELECT category, content, created_at FROM important_info
                         WHERE user_id=? ORDER BY created_at DESC LIMIT ?''',
                      (self.user_id, limit))
        rows = c.fetchall()
        conn.close()
        return [{"category": r[0], "content": r[1], "created": r[2]} for r in rows]

    # ---------- 历史行程 ----------

    def save_schedule_history(self, title: str, time_str: str, location: str = "", notes: str = ""):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''INSERT INTO schedule_history (user_id, title, time_str, location, notes, created_at)
                     VALUES (?, ?, ?, ?, ?, ?)''', (self.user_id, title, time_str, location, notes, _now()))
        conn.commit()
        conn.close()

    def get_schedule_history(self, limit: int = 10) -> list:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''SELECT title, time_str, location, notes, status, created_at
                     FROM schedule_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?''',
                  (self.user_id, limit))
        rows = c.fetchall()
        conn.close()
        return [{"title": r[0], "time": r[1], "location": r[2], "notes": r[3],
                 "status": r[4], "created": r[5]} for r in rows]

    # ========== 综合方法 ==========

    def get_user_context_prompt(self) -> str:
        """生成用户上下文提示 (注入到系统提示中)"""
        parts = []

        # 用户画像
        profile_text = self._profile.format_prompt()
        if profile_text:
            parts.append(profile_text)

        # 用户偏好
        prefs = self.get_all_preferences()
        if prefs:
            pref_text = "用户偏好:\n"
            for k, v in prefs.items():
                pref_text += f"  - {k}: {v}\n"
            parts.append(pref_text.rstrip())

        # 近期摘要
        summaries = self.get_summaries(3)
        if summaries:
            sum_text = "近期对话摘要:\n"
            for s in summaries:
                sum_text += f"  - [{s['created']}] {s['summary']}\n"
            parts.append(sum_text.rstrip())

        # 重要信息
        info = self.get_important_info(limit=5)
        if info:
            info_text = "重要信息:\n"
            for i in info:
                info_text += f"  - [{i['category']}] {i['content']}\n"
            parts.append(info_text.rstrip())

        if parts:
            return "\n---\n" + "\n\n".join(parts) + "\n---\n"
        return ""


# 全局实例管理
_instances: dict[str, MemoryManager] = {}


def get_memory(user_id: str) -> MemoryManager:
    """获取用户的记忆管理器实例"""
    if user_id not in _instances:
        _instances[user_id] = MemoryManager(user_id)
    return _instances[user_id]
