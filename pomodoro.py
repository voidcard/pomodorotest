"""
番茄任务管理器 - Pomodoro Task Manager
基于需求文档重构的全功能桌面应用
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
import os
import uuid
import time
import threading
import math
from datetime import datetime, timedelta, date
from dataclasses import dataclass, field, asdict
from typing import Optional

# ============================================================
# 常量与配置
# ============================================================

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TASKS_FILE = os.path.join(DATA_DIR, "tasks.json")
RECORDS_FILE = os.path.join(DATA_DIR, "records.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

COLORS = {
    "bg": "#1a1a2e",
    "bg2": "#16213e",
    "card": "#0f3460",
    "card_hover": "#1a4a7a",
    "accent_red": "#FF6B6B",
    "accent_green": "#51CF66",
    "accent_blue": "#4DABF7",
    "accent_orange": "#FFD93D",
    "fg": "#FFFFFF",
    "fg2": "#BCBCBC",
    "fg3": "#6c757d",
    "priority_high": "#FF6B6B",
    "priority_medium": "#FFD93D",
    "priority_low": "#ADB5BD",
    "progress_bg": "#2D2D44",
    "divider": "#2D2D44",
    "danger": "#E03131",
    "success": "#2F9E44",
}

FOCUS_DEFAULT = 25
SHORT_BREAK_DEFAULT = 5
LONG_BREAK_DEFAULT = 15
LONG_BREAK_INTERVAL_DEFAULT = 4

# 饼图配色方案
PIE_COLORS = [
    "#FF6B6B", "#4DABF7", "#FFD93D", "#51CF66",
    "#DA77F2", "#FF922B", "#20C997", "#F783AC",
    "#748FFC", "#F06595",
]

# ============================================================
# 数据模型
# ============================================================

@dataclass
class Task:
    id: str = ""
    title: str = ""
    description: str = ""
    priority: str = "medium"  # high | medium | low
    dueDate: Optional[str] = None  # ISO date string YYYY-MM-DD
    estimatedPomodoros: int = 1
    completedPomodoros: int = 0
    isCompleted: bool = False
    createdAt: str = ""
    order: int = 0

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        return Task(**d)


@dataclass
class PomodoroRecord:
    id: str = ""
    taskId: Optional[str] = None
    startTime: str = ""
    endTime: str = ""
    type: str = "focus"  # focus | short_break | long_break
    completed: bool = True

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        return PomodoroRecord(**d)


DEFAULT_SETTINGS = {
    "focusDuration": FOCUS_DEFAULT,
    "shortBreakDuration": SHORT_BREAK_DEFAULT,
    "longBreakDuration": LONG_BREAK_DEFAULT,
    "longBreakInterval": LONG_BREAK_INTERVAL_DEFAULT,
    "allowPause": True,
    "autoStartBreak": True,
    "autoStartPomodoro": False,
    "soundEnabled": True,
    "notificationMode": "app",  # system | app | none
    "theme": "dark",
    "confirmAbandon": True,
    "minimizeToTray": False,
}

# ============================================================
# 数据管理器
# ============================================================

class DataManager:
    """JSON 文件持久化基类"""

    @staticmethod
    def ensure_dir():
        os.makedirs(DATA_DIR, exist_ok=True)

    @staticmethod
    def load_json(filepath, default):
        DataManager.ensure_dir()
        if not os.path.exists(filepath):
            return default
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return default

    @staticmethod
    def save_json(filepath, data):
        DataManager.ensure_dir()
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


class TaskManager:
    def __init__(self):
        self.tasks: list[Task] = []
        self.load()

    def load(self):
        raw = DataManager.load_json(TASKS_FILE, [])
        self.tasks = [Task.from_dict(t) for t in raw]
        self._sort()

    def save(self):
        DataManager.save_json(TASKS_FILE, [t.to_dict() for t in self.tasks])

    def _sort(self):
        self.tasks.sort(key=lambda t: (t.isCompleted, t.order))

    def add(self, title: str, priority: str = "medium",
            due_date: Optional[str] = None, estimated: int = 1) -> Task:
        t = Task(
            id=str(uuid.uuid4()),
            title=title,
            priority=priority,
            dueDate=due_date,
            estimatedPomodoros=estimated,
            createdAt=datetime.now().isoformat(),
            order=len(self.tasks),
        )
        self.tasks.append(t)
        self.save()
        return t

    def update(self, task: Task):
        for i, t in enumerate(self.tasks):
            if t.id == task.id:
                self.tasks[i] = task
                break
        self._sort()
        self.save()

    def delete(self, task_id: str) -> bool:
        before = len(self.tasks)
        self.tasks = [t for t in self.tasks if t.id != task_id]
        if len(self.tasks) < before:
            self._sort()
            self.save()
            return True
        return False

    def get(self, task_id: str) -> Optional[Task]:
        for t in self.tasks:
            if t.id == task_id:
                return t
        return None

    def get_active(self) -> list[Task]:
        return [t for t in self.tasks if not t.isCompleted]

    def get_completed(self) -> list[Task]:
        return [t for t in self.tasks if t.isCompleted]

    def search(self, query: str, filter_mode: str = "all") -> list[Task]:
        q = query.lower().strip()
        if filter_mode == "active":
            pool = self.get_active()
        elif filter_mode == "completed":
            pool = self.get_completed()
        else:
            pool = self.tasks
        if not q:
            return pool
        return [t for t in pool if q in t.title.lower()]

    def increment_pomodoro(self, task_id: str):
        task = self.get(task_id)
        if task:
            task.completedPomodoros += 1
            self.update(task)

    def toggle_complete(self, task_id: str):
        task = self.get(task_id)
        if task:
            task.isCompleted = not task.isCompleted
            self.update(task)


class RecordManager:
    def __init__(self):
        self.records: list[PomodoroRecord] = []
        self.load()

    def load(self):
        raw = DataManager.load_json(RECORDS_FILE, [])
        self.records = [PomodoroRecord.from_dict(r) for r in raw]

    def save(self):
        DataManager.save_json(RECORDS_FILE, [r.to_dict() for r in self.records])

    def add(self, task_id: Optional[str], start: str, end: str,
            rtype: str, completed: bool = True) -> PomodoroRecord:
        r = PomodoroRecord(
            id=str(uuid.uuid4()),
            taskId=task_id,
            startTime=start,
            endTime=end,
            type=rtype,
            completed=completed,
        )
        self.records.append(r)
        self.save()
        return r

    def get_today(self) -> list[PomodoroRecord]:
        today = date.today().isoformat()
        return [r for r in self.records if r.startTime.startswith(today) and r.type == "focus" and r.completed]

    def get_week(self) -> list[PomodoroRecord]:
        today_dt = date.today()
        start = today_dt - timedelta(days=today_dt.weekday())
        return [r for r in self.records
                if r.startTime[:10] >= start.isoformat()
                and r.type == "focus" and r.completed]

    def get_range(self, start_date: str, end_date: str) -> list[PomodoroRecord]:
        return [r for r in self.records
                if start_date <= r.startTime[:10] <= end_date
                and r.type == "focus" and r.completed]

    def get_today_count(self) -> int:
        return len(self.get_today())

    def get_today_minutes(self) -> int:
        return len(self.get_today())

    def get_weekly_data(self) -> list[int]:
        """返回过去7天每日完成的番茄数"""
        result = []
        for i in range(6, -1, -1):
            d = (date.today() - timedelta(days=i)).isoformat()
            count = sum(1 for r in self.records
                        if r.startTime[:10] == d
                        and r.type == "focus" and r.completed)
            result.append(count)
        return result

    def get_task_distribution(self, limit=5) -> list[tuple[str, int]]:
        """返回 (task_id or '无任务', count) 列表"""
        from collections import Counter
        c = Counter()
        no_task = 0
        for r in self.records:
            if r.type == "focus" and r.completed:
                if r.taskId:
                    c[r.taskId] += 1
                else:
                    no_task += 1
        result = c.most_common(limit)
        if no_task > 0:
            result.append(("无任务", no_task))
        return result

    def get_all_focus(self) -> list[PomodoroRecord]:
        return [r for r in self.records if r.type == "focus" and r.completed]


class SettingsManager:
    def __init__(self):
        self.settings = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self):
        loaded = DataManager.load_json(SETTINGS_FILE, {})
        self.settings = {**DEFAULT_SETTINGS, **loaded}

    def save(self):
        DataManager.save_json(SETTINGS_FILE, self.settings)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save()

    def set_many(self, updates: dict):
        self.settings.update(updates)
        self.save()


# ============================================================
# 番茄钟引擎
# ============================================================

class TimerState:
    IDLE = "idle"
    FOCUSING = "focusing"
    PAUSED = "paused"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"


class TimerEngine:
    def __init__(self, settings: SettingsManager, on_tick=None, on_complete=None):
        self.settings = settings
        self.on_tick = on_tick
        self.on_complete = on_complete

        self.state = TimerState.IDLE
        self.remaining = 0
        self.total = 0
        self._active = False
        self._paused = False
        self._thread = None
        self.pomodoro_count = 0  # completed focus sessions in current cycle
        self.current_task_id: Optional[str] = None
        self.current_session_type = "focus"

    def get_duration(self) -> int:
        """返回当前模式的持续时间（秒）"""
        if self.current_session_type == "focus":
            return self.settings.get("focusDuration", FOCUS_DEFAULT) * 60
        elif self.current_session_type == "short_break":
            return self.settings.get("shortBreakDuration", SHORT_BREAK_DEFAULT) * 60
        else:
            return self.settings.get("longBreakDuration", LONG_BREAK_DEFAULT) * 60

    def can_pause(self) -> bool:
        return self.settings.get("allowPause", True) or self.state != TimerState.FOCUSING

    def start_focus(self, task_id: Optional[str] = None):
        self.current_task_id = task_id
        self.current_session_type = "focus"
        self.total = self.get_duration()
        self.remaining = self.total
        self.state = TimerState.FOCUSING
        self._active = True
        self._paused = False
        self._start_thread()

    def start_break(self, break_type: str):
        self.current_session_type = break_type
        self.total = self.get_duration()
        self.remaining = self.total
        self.state = TimerState.SHORT_BREAK if break_type == "short_break" else TimerState.LONG_BREAK
        self._active = True
        self._paused = False
        self._start_thread()

    def pause(self):
        if self._active and not self._paused:
            self._paused = True
            self.state = TimerState.PAUSED

    def resume(self):
        if self._active and self._paused:
            self._paused = False
            self.state = TimerState.FOCUSING if self.current_session_type == "focus" \
                else (TimerState.SHORT_BREAK if self.current_session_type == "short_break" else TimerState.LONG_BREAK)
            self._start_thread()

    def abandon(self):
        self._active = False
        self._paused = False
        was_focus = self.current_session_type == "focus" and self.state in (
            TimerState.FOCUSING, TimerState.PAUSED)
        self.state = TimerState.IDLE
        self.remaining = 0
        self.total = 0
        return was_focus  # 是否放弃了专注，用于记录

    def reset(self):
        self._active = False
        self._paused = False
        self.state = TimerState.IDLE
        self.remaining = 0
        self.total = 0
        self.current_task_id = None

    def is_running(self) -> bool:
        return self._active and not self._paused

    def is_paused(self) -> bool:
        return self._active and self._paused

    def is_idle(self) -> bool:
        return self.state == TimerState.IDLE

    def _start_thread(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._tick_loop, daemon=True)
        self._thread.start()

    def _tick_loop(self):
        while self._active and not self._paused and self.remaining > 0:
            time.sleep(1)
            self.remaining -= 1
            if self.on_tick:
                self.on_tick(self.remaining, self.total, self.state)

        if self._active and not self._paused and self.remaining <= 0:
            self._active = False
            if self.on_complete:
                self.on_complete(self.current_session_type, self.current_task_id)

    def format_time(self) -> str:
        m, s = divmod(max(0, self.remaining), 60)
        return f"{m:02d}:{s:02d}"

    def get_progress(self) -> float:
        if self.total <= 0:
            return 0
        return 1.0 - (self.remaining / self.total)


# ============================================================
# 通知管理器
# ============================================================

class NotificationManager:
    def __init__(self, settings: SettingsManager):
        self.settings = settings

    def notify(self, title: str, message: str):
        mode = self.settings.get("notificationMode", "app")
        if mode == "none":
            return

        if mode == "system":
            self._system_notify(title, message)
        else:
            self._app_notify(title, message)

        if self.settings.get("soundEnabled", True):
            self._play_sound()

    def _app_notify(self, title: str, message: str):
        # 通过 tkinter 的顶层窗口弹出通知
        def show():
            top = tk.Toplevel()
            top.title(title)
            top.geometry("380x160+{}+{}".format(
                top.winfo_screenwidth() // 2 - 190,
                top.winfo_screenheight() // 2 - 80
            ))
            top.configure(bg=COLORS["bg"])
            top.resizable(False, False)
            top.attributes("-topmost", True)
            top.focus_force()

            tk.Label(top, text=title, font=("Segoe UI", 14, "bold"),
                     bg=COLORS["bg"], fg=COLORS["accent_red"]).pack(pady=(20, 5))
            tk.Label(top, text=message, font=("Segoe UI", 11),
                     bg=COLORS["bg"], fg=COLORS["fg"]).pack(pady=(5, 10))
            tk.Button(top, text="确定", font=("Segoe UI", 11),
                      bg=COLORS["accent_red"], fg=COLORS["fg"],
                      relief=tk.FLAT, padx=20, pady=4,
                      command=top.destroy).pack(pady=5)
            top.after(10000, lambda: top.destroy() if top.winfo_exists() else None)

        threading.Thread(target=show, daemon=True).start()

    def _system_notify(self, title: str, message: str):
        """尝试发送系统通知（仅 Windows）"""
        try:
            from ctypes import windll, c_wchar_p
            windll.user32.MessageBoxW(0, message, title, 0x40 | 0x1000)
        except Exception:
            self._app_notify(title, message)

    @staticmethod
    def _play_sound():
        try:
            import winsound
            winsound.Beep(880, 200)
            winsound.Beep(660, 200)
            winsound.Beep(880, 400)
        except Exception:
            pass


# ============================================================
# UI 组件 - 环形进度条
# ============================================================

class CircularProgress(tk.Canvas):
    """环形进度条 canvas 组件"""

    def __init__(self, parent, size=220, width=12, **kwargs):
        self.size = size
        self.progress_width = width
        super().__init__(parent, width=size, height=size,
                         bg=COLORS["bg"], highlightthickness=0, **kwargs)
        self.center = size // 2
        self.radius = (size - width) // 2 - 4
        self.bbox = (
            self.center - self.radius,
            self.center - self.radius,
            self.center + self.radius,
            self.center + self.radius,
        )
        self.progress_color = COLORS["accent_red"]
        self._draw_bg()

    def _draw_bg(self):
        self.delete("all")
        # 背景弧
        self.create_arc(
            self.bbox, start=90, extent=360,
            outline=COLORS["progress_bg"], width=self.progress_width,
            style="arc"
        )

    def set_progress(self, pct: float, color: str = None):
        """pct: 0.0 ~ 1.0"""
        self.delete("progress")
        if color:
            self.progress_color = color
        if pct > 0:
            extent = -360 * min(pct, 1.0)
            self.create_arc(
                self.bbox, start=90, extent=extent,
                outline=self.progress_color, width=self.progress_width,
                style="arc", tags="progress"
            )


# ============================================================
# UI 组件 - 任务卡片
# ============================================================

class TaskCard(tk.Frame):
    """侧边栏任务卡片"""

    def __init__(self, parent, task: Task, on_click=None, on_toggle=None, **kwargs):
        super().__init__(parent, bg=COLORS["card"], cursor="hand2", **kwargs)
        self.task = task
        self.on_click = on_click
        self.on_toggle = on_toggle

        priority_color = COLORS.get(f"priority_{task.priority}", COLORS["priority_medium"])
        # 优先级色条
        self.bar = tk.Frame(self, bg=priority_color, width=4)
        self.bar.pack(side=tk.LEFT, fill=tk.Y)

        inner = tk.Frame(self, bg=COLORS["card"], padx=8, pady=6)
        inner.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 第一行：复选框 + 标题
        row1 = tk.Frame(inner, bg=COLORS["card"])
        row1.pack(fill=tk.X)

        self.check_var = tk.BooleanVar(value=task.isCompleted)
        self.check_btn = tk.Checkbutton(
            row1, variable=self.check_var, bg=COLORS["card"],
            activebackground=COLORS["card"],
            fg=COLORS["fg"], selectcolor=COLORS["bg2"],
            command=self._on_toggle,
            cursor="hand2"
        )
        self.check_btn.pack(side=tk.LEFT)

        self.title_lbl = tk.Label(
            row1, text=task.title, font=("Segoe UI", 10),
            bg=COLORS["card"], fg=COLORS["fg"],
            anchor=tk.W, wraplength=160
        )
        self.title_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
        if task.isCompleted:
            self.title_lbl.configure(fg=COLORS["fg3"])

        # 第二行：截止日期 + 番茄数
        row2 = tk.Frame(inner, bg=COLORS["card"])
        row2.pack(fill=tk.X, pady=(2, 0))

        # 截止日期
        if task.dueDate:
            try:
                d = datetime.strptime(task.dueDate, "%Y-%m-%d").date()
                overdue = d < date.today() and not task.isCompleted
                date_color = COLORS["danger"] if overdue else COLORS["fg3"]
                date_text = d.strftime("%m/%d")
            except ValueError:
                date_color = COLORS["fg3"]
                date_text = task.dueDate
            tk.Label(row2, text=date_text, font=("Segoe UI", 8),
                     bg=COLORS["card"], fg=date_color).pack(side=tk.RIGHT)

        # 番茄数
        tomato_text = f"{task.completedPomodoros}/{task.estimatedPomodoros} 🍅"
        tk.Label(row2, text=tomato_text, font=("Segoe UI", 8),
                 bg=COLORS["card"], fg=COLORS["fg3"]).pack(side=tk.LEFT)

        # 绑定点击
        for widget in (self, inner, row1, row2, self.title_lbl):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", lambda e: self.configure(bg=COLORS["card_hover"]))
            widget.bind("<Leave>", lambda e: self.configure(bg=COLORS["card"]))

    def _on_click(self, event=None):
        if self.on_click:
            self.on_click(self.task)

    def _on_toggle(self):
        if self.on_toggle:
            self.on_toggle(self.task)


# ============================================================
# 主应用
# ============================================================

class PomodoroApp:
    def __init__(self, root):
        self.root = root
        self.root.title("番茄任务管理器")
        self.root.geometry("900x640")
        self.root.minsize(700, 500)
        self.root.configure(bg=COLORS["bg"])

        # 数据层
        self.settings_mgr = SettingsManager()
        self.task_mgr = TaskManager()
        self.record_mgr = RecordManager()

        # 通知
        self.notifier = NotificationManager(self.settings_mgr)

        # 计时引擎
        self.timer_engine = TimerEngine(
            self.settings_mgr,
            on_tick=self._on_timer_tick,
            on_complete=self._on_timer_complete,
        )
        self.timer_engine.pomodoro_count = 0

        # 当前选中的任务 ID（用于计时）
        self.selected_task_id: Optional[str] = None
        self.current_view = "detail"  # detail | stats

        # 构建 UI
        self._build_ui()
        self._refresh_task_list()
        self._update_timer_ui()

        # 窗口关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- UI 构建 ----------

    def _build_ui(self):
        # 主布局：侧边栏 + 内容区
        self.sidebar = tk.Frame(self.root, bg=COLORS["bg2"], width=280)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        self.content = tk.Frame(self.root, bg=COLORS["bg"])
        self.content.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self._build_sidebar()
        self._build_content()

    def _build_sidebar(self):
        # ---- 搜索框 ----
        search_frame = tk.Frame(self.sidebar, bg=COLORS["bg2"], padx=12)
        search_frame.pack(fill=tk.X, pady=(12, 4))

        self.search_var = tk.StringVar(value="")
        self.search_var.trace_add("write", lambda *a: self._refresh_task_list())
        search_entry = tk.Entry(
            search_frame, textvariable=self.search_var,
            font=("Segoe UI", 10), bg=COLORS["card"], fg=COLORS["fg"],
            relief=tk.FLAT, insertbackground=COLORS["fg"],
            bd=6, highlightthickness=0
        )
        search_entry.pack(fill=tk.X, ipady=3)
        search_entry.insert(0, "")
        search_entry.bind("<KeyRelease>", lambda e: self._refresh_task_list())

        # ---- 筛选条 ----
        filter_frame = tk.Frame(self.sidebar, bg=COLORS["bg2"], padx=12)
        filter_frame.pack(fill=tk.X, pady=(4, 8))

        self.filter_var = tk.StringVar(value="all")
        for f_key, f_label in [("all", "全部"), ("active", "进行中"), ("completed", "已完成")]:
            btn = tk.Button(
                filter_frame, text=f_label,
                font=("Segoe UI", 9), bg=COLORS["bg2"],
                fg=COLORS["fg2"], relief=tk.FLAT, bd=0,
                activebackground=COLORS["bg2"], activeforeground=COLORS["fg"],
                cursor="hand2",
                command=lambda k=f_key: self._set_filter(k)
            )
            btn.pack(side=tk.LEFT, padx=(0, 8))
            setattr(self, f"filter_btn_{f_key}", btn)
        self._update_filter_buttons()

        # ---- 任务列表容器（可滚动） ----
        list_container = tk.Frame(self.sidebar, bg=COLORS["bg2"])
        list_container.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

        self.list_canvas = tk.Canvas(
            list_container, bg=COLORS["bg2"], highlightthickness=0,
            bd=0
        )
        self.list_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(
            list_container, orient=tk.VERTICAL,
            command=self.list_canvas.yview
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.list_canvas.configure(yscrollcommand=scrollbar.set)

        self.task_list_frame = tk.Frame(self.list_canvas, bg=COLORS["bg2"])
        self.list_canvas_window = self.list_canvas.create_window(
            (12, 0), window=self.task_list_frame, anchor=tk.NW,
            width=250
        )
        self.task_list_frame.bind(
            "<Configure>",
            lambda e: self.list_canvas.configure(
                scrollregion=self.list_canvas.bbox("all")
            )
        )
        self.list_canvas.bind(
            "<Configure>",
            lambda e: self.list_canvas.itemconfig(
                self.list_canvas_window, width=e.width - 4
            )
        )
        # 鼠标滚轮
        self.list_canvas.bind("<MouseWheel>", lambda e: self.list_canvas.yview_scroll(
            -1 * (e.delta // 120), "units"))

        # ---- 添加任务 ----
        add_frame = tk.Frame(self.sidebar, bg=COLORS["bg2"], padx=12)
        add_frame.pack(fill=tk.X, pady=(8, 12))

        self.add_btn = tk.Button(
            add_frame, text="+ 添加任务", font=("Segoe UI", 10, "bold"),
            bg=COLORS["accent_red"], fg=COLORS["fg"],
            relief=tk.FLAT, bd=0, padx=0, pady=6,
            activebackground="#C0392B", activeforeground=COLORS["fg"],
            cursor="hand2", command=self._show_add_task
        )
        self.add_btn.pack(fill=tk.X)

    def _build_content(self):
        # ---- 顶部导航标签 ----
        nav_frame = tk.Frame(self.content, bg=COLORS["bg"], padx=20)
        nav_frame.pack(fill=tk.X, pady=(12, 0))

        self.nav_timer_btn = tk.Button(
            nav_frame, text="⏱ 计时", font=("Segoe UI", 11, "bold"),
            bg=COLORS["accent_red"], fg=COLORS["fg"],
            relief=tk.FLAT, bd=0, padx=16, pady=4,
            cursor="hand2", command=lambda: self._switch_view("timer")
        )
        self.nav_timer_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.nav_stats_btn = tk.Button(
            nav_frame, text="📊 统计", font=("Segoe UI", 11),
            bg=COLORS["bg"], fg=COLORS["fg2"],
            relief=tk.FLAT, bd=0, padx=16, pady=4,
            cursor="hand2", command=lambda: self._switch_view("stats")
        )
        self.nav_stats_btn.pack(side=tk.LEFT)

        # 设置按钮
        tk.Button(
            nav_frame, text="⚙", font=("Segoe UI", 14),
            bg=COLORS["bg"], fg=COLORS["fg2"],
            relief=tk.FLAT, bd=0, cursor="hand2",
            activebackground=COLORS["bg"], activeforeground=COLORS["fg"],
            command=self._open_settings
        ).pack(side=tk.RIGHT)

        # ---- 计时区域（始终显示） ----
        self.timer_frame = tk.Frame(self.content, bg=COLORS["bg"], padx=20)
        self.timer_frame.pack(fill=tk.X, pady=(10, 5))

        # 圆环 + 时间
        ring_frame = tk.Frame(self.timer_frame, bg=COLORS["bg"])
        ring_frame.pack(pady=(5, 5))

        self.circular = CircularProgress(ring_frame, size=200, width=10)
        self.circular.pack(side=tk.LEFT, padx=(0, 30))

        # 右侧计时信息
        info_frame = tk.Frame(ring_frame, bg=COLORS["bg"])
        info_frame.pack(side=tk.LEFT, fill=tk.Y)

        self.time_label = tk.Label(
            info_frame, text="25:00", font=("Consolas", 56, "bold"),
            bg=COLORS["bg"], fg=COLORS["accent_red"]
        )
        self.time_label.pack(anchor=tk.W)

        self.state_label = tk.Label(
            info_frame, text="准备就绪", font=("Segoe UI", 12),
            bg=COLORS["bg"], fg=COLORS["fg2"], anchor=tk.W
        )
        self.state_label.pack(anchor=tk.W, pady=(0, 8))

        # 当前任务选择
        task_sel_frame = tk.Frame(info_frame, bg=COLORS["bg"])
        task_sel_frame.pack(fill=tk.X, pady=(0, 8))

        tk.Label(task_sel_frame, text="当前任务:", font=("Segoe UI", 9),
                 bg=COLORS["bg"], fg=COLORS["fg3"]).pack(side=tk.LEFT, padx=(0, 6))

        self.task_select_var = tk.StringVar(value="")
        self.task_select_var.trace_add("write", lambda *a: self._on_task_select_change())
        self.task_select = ttk.Combobox(
            task_sel_frame, textvariable=self.task_select_var,
            font=("Segoe UI", 9), state="readonly",
            width=25
        )
        self.task_select.pack(side=tk.LEFT)

        # 番茄计数
        self.pomodoro_count_label = tk.Label(
            info_frame, text="第 0 个番茄", font=("Segoe UI", 9),
            bg=COLORS["bg"], fg=COLORS["fg3"], anchor=tk.W
        )
        self.pomodoro_count_label.pack(anchor=tk.W, pady=(0, 8))

        # 控制按钮
        ctrl_frame = tk.Frame(info_frame, bg=COLORS["bg"])
        ctrl_frame.pack(fill=tk.X)

        self.btn_start = tk.Button(
            ctrl_frame, text="▶  开始", font=("Segoe UI", 11, "bold"),
            bg=COLORS["accent_green"], fg=COLORS["fg"],
            relief=tk.FLAT, bd=0, padx=20, pady=5,
            activebackground="#2F9E44", activeforeground=COLORS["fg"],
            cursor="hand2", command=self._toggle_timer
        )
        self.btn_start.pack(side=tk.LEFT, padx=(0, 6))

        self.btn_abandon = tk.Button(
            ctrl_frame, text="✕  放弃", font=("Segoe UI", 11),
            bg=COLORS["card"], fg=COLORS["fg2"],
            relief=tk.FLAT, bd=0, padx=14, pady=5,
            activebackground="#555", activeforeground=COLORS["fg"],
            cursor="hand2", command=self._abandon_timer
        )
        self.btn_abandon.pack(side=tk.LEFT, padx=6)

        # ---- 内容区下方（任务详情 / 统计） ----
        self.content_bottom = tk.Frame(self.content, bg=COLORS["bg"], padx=20, pady=5)
        self.content_bottom.pack(fill=tk.BOTH, expand=True)

        # 详情视图
        self.detail_frame = tk.Frame(self.content_bottom, bg=COLORS["bg"])
        self.stats_frame = tk.Frame(self.content_bottom, bg=COLORS["bg"])

        self._build_detail_view()
        self._build_stats_view()

        # 默认显示详情
        self._switch_view("detail")

    # ---------- 详情视图 ----------

    def _build_detail_view(self):
        # 使用 PanedWindow 或 Frame 来显示任务详情/空状态
        self.detail_inner = tk.Frame(self.detail_frame, bg=COLORS["bg"])
        self.detail_inner.pack(fill=tk.BOTH, expand=True)

        # 空状态提示
        self.empty_detail_lbl = tk.Label(
            self.detail_inner,
            text="👈 从左侧选择一个任务查看详情",
            font=("Segoe UI", 14), bg=COLORS["bg"], fg=COLORS["fg3"]
        )
        self.empty_detail_lbl.pack(expand=True)

        # 任务编辑表单（隐藏）
        self.edit_frame = tk.Frame(self.detail_inner, bg=COLORS["bg2"],
                                    padx=20, pady=20)
        self.edit_title_var = tk.StringVar()
        self.edit_desc_var = tk.StringVar()
        self.edit_priority_var = tk.StringVar(value="medium")
        self.edit_due_var = tk.StringVar()
        self.edit_estimated_var = tk.StringVar(value="1")

        row = 0
        tk.Label(self.edit_frame, text="任务标题", font=("Segoe UI", 9),
                 bg=COLORS["bg2"], fg=COLORS["fg3"]).grid(row=row, column=0, sticky=tk.W, pady=(0, 2))
        row += 1
        tk.Entry(self.edit_frame, textvariable=self.edit_title_var,
                 font=("Segoe UI", 11), bg=COLORS["card"], fg=COLORS["fg"],
                 relief=tk.FLAT, bd=6, highlightthickness=0,
                 width=50).grid(row=row, column=0, sticky=tk.EW, pady=(0, 10))
        row += 1

        tk.Label(self.edit_frame, text="任务描述", font=("Segoe UI", 9),
                 bg=COLORS["bg2"], fg=COLORS["fg3"]).grid(row=row, column=0, sticky=tk.W, pady=(0, 2))
        row += 1
        self.desc_text = tk.Text(self.edit_frame, height=4,
                                  font=("Segoe UI", 10), bg=COLORS["card"],
                                  fg=COLORS["fg"], relief=tk.FLAT,
                                  bd=6, highlightthickness=0, wrap=tk.WORD)
        self.desc_text.grid(row=row, column=0, sticky=tk.EW, pady=(0, 10))
        row += 1

        # 优先级
        pf = tk.Frame(self.edit_frame, bg=COLORS["bg2"])
        pf.grid(row=row, column=0, sticky=tk.W, pady=(0, 10))
        tk.Label(pf, text="优先级: ", font=("Segoe UI", 9),
                 bg=COLORS["bg2"], fg=COLORS["fg3"]).pack(side=tk.LEFT)
        for p_key, p_label, p_color in [
            ("high", "高", COLORS["priority_high"]),
            ("medium", "中", COLORS["priority_medium"]),
            ("low", "低", COLORS["priority_low"]),
        ]:
            btn = tk.Button(pf, text=p_label, font=("Segoe UI", 9),
                            bg=COLORS["card"], fg=p_color,
                            relief=tk.FLAT, bd=0, padx=12, pady=2,
                            cursor="hand2",
                            command=lambda k=p_key: self.edit_priority_var.set(k))
            btn.pack(side=tk.LEFT, padx=(0, 4))
        row += 1

        # 截止日期 + 预估番茄数
        info_row = tk.Frame(self.edit_frame, bg=COLORS["bg2"])
        info_row.grid(row=row, column=0, sticky=tk.W, pady=(0, 15))
        row += 1

        tk.Label(info_row, text="截止日期 (YYYY-MM-DD):", font=("Segoe UI", 9),
                 bg=COLORS["bg2"], fg=COLORS["fg3"]).pack(side=tk.LEFT, padx=(0, 4))
        tk.Entry(info_row, textvariable=self.edit_due_var,
                 font=("Segoe UI", 9), bg=COLORS["card"], fg=COLORS["fg"],
                 relief=tk.FLAT, width=14, bd=4, highlightthickness=0
                 ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(info_row, text="预估番茄数:", font=("Segoe UI", 9),
                 bg=COLORS["bg2"], fg=COLORS["fg3"]).pack(side=tk.LEFT, padx=(0, 4))
        tk.Spinbox(info_row, from_=1, to=20, textvariable=self.edit_estimated_var,
                   font=("Segoe UI", 9), bg=COLORS["card"], fg=COLORS["fg"],
                   relief=tk.FLAT, width=5, bd=4, highlightthickness=0,
                   buttonbackground=COLORS["card"]
                   ).pack(side=tk.LEFT, padx=(0, 4))

        # 保存和删除按钮
        btn_row = tk.Frame(self.edit_frame, bg=COLORS["bg2"])
        btn_row.grid(row=row, column=0, sticky=tk.W)
        row += 1

        self.save_btn = tk.Button(
            btn_row, text="💾 保存", font=("Segoe UI", 10, "bold"),
            bg=COLORS["accent_blue"], fg=COLORS["fg"],
            relief=tk.FLAT, bd=0, padx=16, pady=5,
            cursor="hand2", command=self._save_task_detail
        )
        self.save_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.delete_btn = tk.Button(
            btn_row, text="🗑 删除", font=("Segoe UI", 10),
            bg=COLORS["danger"], fg=COLORS["fg"],
            relief=tk.FLAT, bd=0, padx=16, pady=5,
            cursor="hand2", command=self._delete_current_task
        )
        self.delete_btn.pack(side=tk.LEFT)

        self.edit_frame.grid_remove()
        self._editing_task_id: Optional[str] = None

    def _build_stats_view(self):
        # 时间范围切换
        range_frame = tk.Frame(self.stats_frame, bg=COLORS["bg"])
        range_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(range_frame, text="📊 统计概览", font=("Segoe UI", 16, "bold"),
                 bg=COLORS["bg"], fg=COLORS["fg"]).pack(side=tk.LEFT)

        self.stats_range_var = tk.StringVar(value="week")
        for r_key, r_label in [("week", "本周"), ("month", "本月"), ("all", "全部")]:
            btn = tk.Button(range_frame, text=r_label, font=("Segoe UI", 9),
                            bg=COLORS["bg"], fg=COLORS["fg2"],
                            relief=tk.FLAT, bd=0, padx=10, pady=2,
                            cursor="hand2",
                            command=lambda k=r_key: self._refresh_stats(k))
            btn.pack(side=tk.RIGHT, padx=(0, 4))
            setattr(self, f"stats_btn_{r_key}", btn)
        self._update_stats_buttons("week")

        # 今日概览卡片
        self.overview_frame = tk.Frame(self.stats_frame, bg=COLORS["bg2"],
                                        padx=15, pady=12)
        self.overview_frame.pack(fill=tk.X, pady=(0, 15))

        self.stat_today_count = tk.Label(self.overview_frame, text="0",
                                          font=("Segoe UI", 22, "bold"),
                                          bg=COLORS["bg2"], fg=COLORS["accent_red"])
        self.stat_today_count.pack(side=tk.LEFT, padx=(0, 30))

        self.stat_today_minutes = tk.Label(self.overview_frame, text="0 分钟",
                                            font=("Segoe UI", 22, "bold"),
                                            bg=COLORS["bg2"], fg=COLORS["accent_blue"])
        self.stat_today_minutes.pack(side=tk.LEFT, padx=(0, 30))

        self.stat_completed_tasks = tk.Label(self.overview_frame, text="0 任务",
                                              font=("Segoe UI", 22, "bold"),
                                              bg=COLORS["bg2"], fg=COLORS["accent_green"])
        self.stat_completed_tasks.pack(side=tk.LEFT)

        # 图表区域
        chart_frame = tk.Frame(self.stats_frame, bg=COLORS["bg"])
        chart_frame.pack(fill=tk.BOTH, expand=True)

        # 柱状图
        bar_container = tk.LabelFrame(chart_frame, text=" 本周趋势 ",
                                       font=("Segoe UI", 10),
                                       bg=COLORS["bg"], fg=COLORS["fg2"],
                                       relief=tk.FLAT, bd=0)
        bar_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        self.bar_canvas = tk.Canvas(
            bar_container, bg=COLORS["bg"], highlightthickness=0,
            height=200
        )
        self.bar_canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 饼图
        pie_container = tk.LabelFrame(chart_frame, text=" 任务分布 ",
                                       font=("Segoe UI", 10),
                                       bg=COLORS["bg"], fg=COLORS["fg2"],
                                       relief=tk.FLAT, bd=0)
        pie_container.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.pie_canvas = tk.Canvas(
            pie_container, bg=COLORS["bg"], highlightthickness=0,
            height=200
        )
        self.pie_canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

    # ---------- 视图切换 ----------

    def _switch_view(self, view: str):
        if view == "stats":
            self.stats_frame.pack(fill=tk.BOTH, expand=True)
            self.detail_frame.pack_forget()
            self.nav_stats_btn.configure(bg=COLORS["accent_red"], fg=COLORS["fg"])
            self.nav_timer_btn.configure(bg=COLORS["bg"], fg=COLORS["fg2"])
            self.current_view = "stats"
            self._refresh_stats(self.stats_range_var.get())
        elif view == "detail":
            self.detail_frame.pack(fill=tk.BOTH, expand=True)
            self.stats_frame.pack_forget()
            self.nav_timer_btn.configure(bg=COLORS["accent_red"], fg=COLORS["fg"])
            self.nav_stats_btn.configure(bg=COLORS["bg"], fg=COLORS["fg2"])
            self.current_view = "detail"
        else:  # timer only
            self.nav_timer_btn.configure(bg=COLORS["accent_red"], fg=COLORS["fg"])
            self.nav_stats_btn.configure(bg=COLORS["bg"], fg=COLORS["fg2"])

    # ---------- 侧边栏 ----------

    def _set_filter(self, mode: str):
        self.filter_var.set(mode)
        self._update_filter_buttons()
        self._refresh_task_list()

    def _update_filter_buttons(self):
        mode = self.filter_var.get()
        for f_key in ("all", "active", "completed"):
            btn = getattr(self, f"filter_btn_{f_key}")
            if f_key == mode:
                btn.configure(fg=COLORS["accent_red"])
            else:
                btn.configure(fg=COLORS["fg2"])

    def _refresh_task_list(self):
        for w in self.task_list_frame.winfo_children():
            w.destroy()

        query = self.search_var.get()
        filter_mode = self.filter_var.get()
        tasks = self.task_mgr.search(query, filter_mode)

        if not tasks:
            empty_lbl = tk.Label(
                self.task_list_frame,
                text="暂无任务\n点击下方添加" if not query else "无匹配任务",
                font=("Segoe UI", 10), bg=COLORS["bg2"], fg=COLORS["fg3"],
                justify=tk.CENTER
            )
            empty_lbl.pack(fill=tk.X, pady=30)
        else:
            for task in tasks:
                card = TaskCard(
                    self.task_list_frame, task,
                    on_click=self._on_task_click,
                    on_toggle=self._on_task_toggle
                )
                card.pack(fill=tk.X, padx=8, pady=2)

        # 更新任务选择下拉
        self._refresh_task_select()

    def _on_task_click(self, task: Task):
        self._show_task_detail(task)

    def _on_task_toggle(self, task: Task):
        self.task_mgr.toggle_complete(task.id)
        self._refresh_task_list()
        # 如果当前正在编辑这个任务，刷新详情
        if getattr(self, "_editing_task_id", None) == task.id:
            updated = self.task_mgr.get(task.id)
            if updated:
                self._show_task_detail(updated)

    def _refresh_task_select(self):
        tasks = self.task_mgr.get_active()
        options = ["无任务"] + [t.title for t in tasks]
        self.task_select["values"] = options
        # 保持已有选择
        current = self.task_select_var.get()
        if current and current in options:
            pass
        elif self.task_select.get() not in options:
            self.task_select_var.set("无任务")

    def _on_task_select_change(self):
        selected = self.task_select_var.get()
        if selected == "无任务":
            self.selected_task_id = None
        else:
            task = self.task_mgr.get_active()
            for t in task:
                if t.title == selected:
                    self.selected_task_id = t.id
                    break

    # ---------- 添加 / 编辑任务 ----------

    def _show_add_task(self):
        """弹出快速添加对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("添加任务")
        dialog.geometry("400x160+{}+{}".format(
            self.root.winfo_x() + 250,
            self.root.winfo_y() + 200
        ))
        dialog.configure(bg=COLORS["bg"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        tk.Label(dialog, text="任务标题", font=("Segoe UI", 9),
                 bg=COLORS["bg"], fg=COLORS["fg3"]).pack(padx=15, pady=(15, 2), anchor=tk.W)

        title_var = tk.StringVar()
        tk.Entry(dialog, textvariable=title_var,
                 font=("Segoe UI", 11), bg=COLORS["card"], fg=COLORS["fg"],
                 relief=tk.FLAT, bd=6, highlightthickness=0
                 ).pack(fill=tk.X, padx=15, pady=(0, 10), ipady=4)

        btn_frame = tk.Frame(dialog, bg=COLORS["bg"])
        btn_frame.pack(fill=tk.X, padx=15, pady=(0, 15))

        tk.Button(btn_frame, text="取消", font=("Segoe UI", 10),
                  bg=COLORS["card"], fg=COLORS["fg2"],
                  relief=tk.FLAT, bd=0, padx=16, pady=4,
                  command=dialog.destroy).pack(side=tk.RIGHT, padx=(6, 0))

        def confirm():
            title = title_var.get().strip()
            if title:
                self.task_mgr.add(title=title)
                self._refresh_task_list()
                dialog.destroy()

        tk.Button(btn_frame, text="添加", font=("Segoe UI", 10, "bold"),
                  bg=COLORS["accent_green"], fg=COLORS["fg"],
                  relief=tk.FLAT, bd=0, padx=20, pady=4,
                  command=confirm).pack(side=tk.RIGHT)

        title_var.set("")
        dialog.focus_set()
        dialog.bind("<Return>", lambda e: confirm())

    def _show_task_detail(self, task: Task):
        self._editing_task_id = task.id
        self.edit_title_var.set(task.title)
        self.edit_priority_var.set(task.priority)

        # 描述
        self.desc_text.delete("1.0", tk.END)
        self.desc_text.insert("1.0", task.description)

        # 截止日期
        self.edit_due_var.set(task.dueDate or "")
        self.edit_estimated_var.set(str(task.estimatedPomodoros))

        # 切换显示
        self.empty_detail_lbl.pack_forget()
        self.edit_frame.grid(row=0, column=0, sticky=tk.NSEW)
        self.detail_inner.grid_columnconfigure(0, weight=1)

    def _save_task_detail(self):
        tid = self._editing_task_id
        if not tid:
            return
        task = self.task_mgr.get(tid)
        if not task:
            return

        title = self.edit_title_var.get().strip()
        if not title:
            messagebox.showwarning("提示", "任务标题不能为空")
            return

        task.title = title
        task.description = self.desc_text.get("1.0", tk.END).strip()
        task.priority = self.edit_priority_var.get()

        due = self.edit_due_var.get().strip()
        if due:
            try:
                datetime.strptime(due, "%Y-%m-%d")
                task.dueDate = due
            except ValueError:
                messagebox.showwarning("提示", "日期格式不正确，请使用 YYYY-MM-DD")
                return
        else:
            task.dueDate = None

        try:
            task.estimatedPomodoros = max(1, min(20, int(self.edit_estimated_var.get())))
        except ValueError:
            task.estimatedPomodoros = 1

        self.task_mgr.update(task)
        self._refresh_task_list()

        # 更新选中任务的显示
        updated = self.task_mgr.get(tid)
        if updated:
            self._show_task_detail(updated)

    def _delete_current_task(self):
        tid = self._editing_task_id
        if not tid:
            return
        task = self.task_mgr.get(tid)
        if not task:
            return

        confirm = self.settings_mgr.get("confirmAbandon", True)
        if confirm:
            if not messagebox.askyesno("确认删除", f"确定要删除任务「{task.title}」吗？",
                                        icon="warning"):
                return

        self.task_mgr.delete(tid)
        self._editing_task_id = None
        self.edit_frame.grid_remove()
        self.empty_detail_lbl.pack(expand=True)
        self._refresh_task_list()

        # 如果删除的是选中的计时任务
        if self.selected_task_id == tid:
            self.selected_task_id = None
            self.task_select_var.set("无任务")

    # ---------- 计时器控制 ----------

    def _toggle_timer(self):
        engine = self.timer_engine

        if engine.is_idle():
            # 开始专注
            task_id = self.selected_task_id
            engine.pomodoro_count = sum(
                1 for r in self.record_mgr.records
                if r.type == "focus" and r.completed
                and r.startTime[:10] == date.today().isoformat()
            )
            engine.start_focus(task_id)
            self._update_control_buttons()

        elif engine.is_paused():
            engine.resume()

        elif engine.is_running():
            if self.settings_mgr.get("allowPause", True):
                engine.pause()
            self._update_control_buttons()

        self._update_timer_ui()

    def _abandon_timer(self):
        engine = self.timer_engine
        if engine.is_idle() and not engine.is_paused():
            return

        # 如果是专注中，记录放弃
        was_focus = engine.abandon()

        if was_focus and engine.current_task_id:
            # 记录未完成的番茄
            now = datetime.now()
            self.record_mgr.add(
                task_id=engine.current_task_id,
                start=now.isoformat(),
                end=now.isoformat(),
                rtype="focus",
                completed=False
            )

        engine.reset()
        self._update_control_buttons()
        self._update_timer_ui()

    def _update_control_buttons(self):
        engine = self.timer_engine
        if engine.is_idle():
            self.btn_start.configure(text="▶  开始", bg=COLORS["accent_green"])
            self.btn_abandon.configure(state=tk.DISABLED)
        elif engine.is_running():
            self.btn_start.configure(text="⏸  暂停", bg=COLORS["accent_orange"])
            self.btn_abandon.configure(state=tk.NORMAL)
        elif engine.is_paused():
            self.btn_start.configure(text="▶  继续", bg=COLORS["accent_green"])
            self.btn_abandon.configure(state=tk.NORMAL)

    def _update_timer_ui(self):
        engine = self.timer_engine
        if engine.is_idle():
            dur = self.settings_mgr.get("focusDuration", FOCUS_DEFAULT)
            self.time_label.configure(text=f"{dur:02d}:00")
            self.circular.set_progress(0)
            self.state_label.configure(text="准备就绪", fg=COLORS["fg2"])
            self.circular.progress_color = COLORS["accent_red"]
        else:
            self.time_label.configure(text=engine.format_time())
            progress = engine.get_progress()
            if engine.current_session_type == "focus":
                color = COLORS["accent_red"]
                if engine.is_paused():
                    state_text = "⏸ 已暂停"
                else:
                    state_text = "🍅 专注中"
            elif engine.current_session_type == "short_break":
                color = COLORS["accent_green"]
                state_text = "☕ 短休息中"
            else:
                color = COLORS["accent_blue"]
                state_text = "🎉 长休息中"
            self.circular.set_progress(progress, color)
            self.circular.progress_color = color
            self.time_label.configure(fg=color)
            self.state_label.configure(text=state_text, fg=color)

    def _on_timer_tick(self, remaining, total, state):
        def update():
            self._update_timer_ui()
        self.root.after(0, update)

    def _on_timer_complete(self, session_type, task_id):
        def handle():
            now = datetime.now()

            if session_type == "focus":
                # 记录完成的番茄
                start_time = (now - timedelta(seconds=1)).isoformat()
                self.record_mgr.add(
                    task_id=task_id,
                    start=start_time,
                    end=now.isoformat(),
                    rtype="focus",
                    completed=True
                )
                # 更新任务番茄计数
                if task_id:
                    self.task_mgr.increment_pomodoro(task_id)
                    self._refresh_task_list()

                # 更新引擎计数
                self.timer_engine.pomodoro_count += 1
                self._update_pomodoro_count()

                # 通知
                task_name = ""
                if task_id:
                    t = self.task_mgr.get(task_id)
                    if t:
                        task_name = f"「{t.title}」"
                self.notifier.notify("🍅 专注完成！",
                                     f"{task_name} 已完成一个番茄，休息一下吧！")

                # 自动开始休息
                auto_break = self.settings_mgr.get("autoStartBreak", True)
                b_interval = self.settings_mgr.get("longBreakInterval", LONG_BREAK_INTERVAL_DEFAULT)
                if self.timer_engine.pomodoro_count >= b_interval:
                    break_type = "long_break"
                    self.timer_engine.pomodoro_count = 0
                else:
                    break_type = "short_break"

                if auto_break:
                    self.timer_engine.start_break(break_type)
                    self._update_control_buttons()
                else:
                    self.timer_engine.state = TimerState.IDLE
                    self._update_control_buttons()

            else:
                # 休息结束
                self.notifier.notify("☕ 休息结束！", "该开始下一个番茄了！")
                auto_next = self.settings_mgr.get("autoStartPomodoro", False)
                if auto_next:
                    self.timer_engine.start_focus(self.selected_task_id)
                    self._update_control_buttons()
                else:
                    self.timer_engine.state = TimerState.IDLE
                    self._update_control_buttons()

            self._update_timer_ui()
            self._refresh_stats(self.stats_range_var.get())

        self.root.after(0, handle)

    def _update_pomodoro_count(self):
        count = self.timer_engine.pomodoro_count
        b_interval = self.settings_mgr.get("longBreakInterval", LONG_BREAK_INTERVAL_DEFAULT)
        if count >= b_interval:
            next_text = "下一个: 长休息 🎉"
        else:
            next_text = f"下一个: 短休息 ☕"
        self.pomodoro_count_label.configure(
            text=f"第 {count} 个番茄 | {next_text}"
        )

    # ---------- 统计视图 ----------

    def _refresh_stats(self, range_key: str = "week"):
        self._update_stats_buttons(range_key)
        self.stats_range_var.set(range_key)

        # 计算概览
        today_count = self.record_mgr.get_today_count()
        today_minutes = today_count * self.settings_mgr.get("focusDuration", FOCUS_DEFAULT)

        completed_tasks_today = 0
        today_ids = set(r.taskId for r in self.record_mgr.get_today())
        for tid in today_ids:
            t = self.task_mgr.get(tid) if tid else None
            if t and t.isCompleted:
                completed_tasks_today += 1

        self.stat_today_count.configure(text=f"{today_count} 🍅")
        self.stat_today_minutes.configure(text=f"{today_minutes} 分钟")
        self.stat_completed_tasks.configure(text=f"{completed_tasks_today} 任务")

        # 柱状图
        self._draw_bar_chart()

        # 饼图
        self._draw_pie_chart()

    def _update_stats_buttons(self, active_key: str):
        for r_key in ("week", "month", "all"):
            btn = getattr(self, f"stats_btn_{r_key}")
            if r_key == active_key:
                btn.configure(fg=COLORS["accent_red"])
            else:
                btn.configure(fg=COLORS["fg2"])

    def _draw_bar_chart(self):
        self.bar_canvas.delete("all")
        c = self.bar_canvas
        cw = c.winfo_width() or 380
        ch = c.winfo_height() or 200

        if cw < 50:
            self.root.after(100, self._draw_bar_chart)
            return

        data = self.record_mgr.get_weekly_data()
        labels = []
        for i in range(6, -1, -1):
            d = (date.today() - timedelta(days=i))
            labels.append(d.strftime("%m/%d"))

        margin_left, margin_right = 30, 10
        margin_top, margin_bottom = 20, 25
        chart_w = cw - margin_left - margin_right
        chart_h = ch - margin_top - margin_bottom

        # Y 轴
        c.create_line(margin_left, margin_top, margin_left, margin_top + chart_h,
                      fill=COLORS["fg3"], width=1)
        # X 轴
        c.create_line(margin_left, margin_top + chart_h,
                      margin_left + chart_w, margin_top + chart_h,
                      fill=COLORS["fg3"], width=1)

        if not data:
            c.create_text(cw // 2, ch // 2, text="暂无数据",
                          fill=COLORS["fg3"], font=("Segoe UI", 10))
            return

        max_val = max(data) if data else 1
        if max_val == 0:
            max_val = 1
        bar_count = len(data)
        bar_width = chart_w / bar_count * 0.6
        gap = chart_w / bar_count * 0.4

        for i, val in enumerate(data):
            x = margin_left + i * (bar_width + gap) + gap / 2
            bar_h = (val / max_val) * (chart_h - 5) if max_val > 0 else 0
            y = margin_top + chart_h - bar_h

            c.create_rectangle(x, y, x + bar_width, margin_top + chart_h,
                               fill=COLORS["accent_red"], outline="", width=0)
            # 标签
            c.create_text(x + bar_width / 2, margin_top + chart_h + 10,
                          text=labels[i] if i == len(data) - 1 or i == len(data) - 7
                          else labels[i][3:],
                          fill=COLORS["fg3"], font=("Segoe UI", 7), anchor=tk.N)
            # 数值
            if val > 0:
                c.create_text(x + bar_width / 2, y - 4, text=str(val),
                              fill=COLORS["fg2"], font=("Segoe UI", 8), anchor=tk.S)

    def _draw_pie_chart(self):
        self.pie_canvas.delete("all")
        c = self.pie_canvas
        cw = c.winfo_width() or 300
        ch = c.winfo_height() or 200

        if cw < 50:
            self.root.after(100, self._draw_pie_chart)
            return

        distribution = self.record_mgr.get_task_distribution(5)
        total = sum(v for _, v in distribution)

        if total == 0:
            c.create_text(cw // 2, ch // 2, text="暂无数据",
                          fill=COLORS["fg3"], font=("Segoe UI", 10))
            return

        # 画饼图
        cx, cy = cw // 2 - 40, ch // 2
        radius = min(cw // 3, ch // 2) - 10
        if radius < 20:
            radius = 20

        start_angle = 90
        legend_items = []

        for i, (task_id, count) in enumerate(distribution):
            color = PIE_COLORS[i % len(PIE_COLORS)]
            extent = -(count / total) * 360

            c.create_arc(
                cx - radius, cy - radius, cx + radius, cy + radius,
                start=start_angle, extent=extent,
                fill=color, outline=COLORS["bg"], width=2
            )

            # 获取任务名
            if task_id == "无任务":
                name = "无任务"
            else:
                t = self.task_mgr.get(task_id)
                name = t.title if t else "已删除"
            legend_items.append((color, f"{name} ({count})"))

            start_angle += extent  # extent is negative, so this works

        # 图例
        legend_x = cw - 100
        legend_y = max(20, cy - 40)
        for i, (color, text) in enumerate(legend_items):
            y = legend_y + i * 20
            c.create_rectangle(legend_x, y, legend_x + 10, y + 10,
                               fill=color, outline="")
            c.create_text(legend_x + 16, y + 5, text=text,
                          fill=COLORS["fg2"], font=("Segoe UI", 8), anchor=tk.W)

    # ---------- 设置 ----------

    def _open_settings(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("设置")
        dialog.geometry("520x480+{}+{}".format(
            self.root.winfo_x() + 200,
            self.root.winfo_y() + 80
        ))
        dialog.configure(bg=COLORS["bg"])
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()

        # 使用 Notebook 组织设置
        notebook = ttk.Notebook(dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=COLORS["card"],
                        foreground=COLORS["fg2"], padding=[12, 4])
        style.map("TNotebook.Tab",
                  background=[("selected", COLORS["accent_red"])],
                  foreground=[("selected", COLORS["fg"])])

        # ---- 计时设置 ----
        timer_tab = tk.Frame(notebook, bg=COLORS["bg"], padx=20, pady=20)
        notebook.add(timer_tab, text="⏱ 计时")

        settings_fields = [
            ("focusDuration", "专注时长 (分钟)", 1, 60),
            ("shortBreakDuration", "短休息时长 (分钟)", 1, 30),
            ("longBreakDuration", "长休息时长 (分钟)", 1, 60),
            ("longBreakInterval", "长休息间隔 (番茄数)", 2, 10),
        ]

        self._settings_vars = {}
        row = 0
        for key, label, min_v, max_v in settings_fields:
            tk.Label(timer_tab, text=label, font=("Segoe UI", 10),
                     bg=COLORS["bg"], fg=COLORS["fg"]
                     ).grid(row=row, column=0, sticky=tk.W, pady=(8, 2))
            row += 1

            var = tk.IntVar(value=self.settings_mgr.get(key))
            self._settings_vars[key] = var
            scale = tk.Scale(timer_tab, from_=min_v, to=max_v, orient=tk.HORIZONTAL,
                             variable=var, bg=COLORS["bg"], fg=COLORS["fg"],
                             highlightbackground=COLORS["bg"],
                             troughcolor=COLORS["card"], activebackground=COLORS["accent_red"],
                             length=300, showvalue=True)
            scale.grid(row=row, column=0, sticky=tk.EW, pady=(0, 4))
            row += 1

        # ---- 行为设置 ----
        behavior_tab = tk.Frame(notebook, bg=COLORS["bg"], padx=20, pady=20)
        notebook.add(behavior_tab, text="⚙ 行为")

        bool_settings = [
            ("allowPause", "允许暂停专注"),
            ("autoStartBreak", "专注结束后自动开始休息"),
            ("autoStartPomodoro", "休息结束后自动开始下一番茄"),
            ("soundEnabled", "启用提示音"),
            ("confirmAbandon", "放弃专注时确认"),
        ]

        self._settings_bools = {}
        for i, (key, label) in enumerate(bool_settings):
            var = tk.BooleanVar(value=self.settings_mgr.get(key))
            self._settings_bools[key] = var
            tk.Checkbutton(behavior_tab, text=label, variable=var,
                           bg=COLORS["bg"], fg=COLORS["fg"],
                           activebackground=COLORS["bg"],
                           activeforeground=COLORS["fg"],
                           selectcolor=COLORS["card"],
                           font=("Segoe UI", 10)
                           ).grid(row=i, column=0, sticky=tk.W, pady=5)

        # ---- 保存按钮 ----
        btn_frame = tk.Frame(dialog, bg=COLORS["bg"], padx=20, pady=10)
        btn_frame.pack(fill=tk.X)

        tk.Button(btn_frame, text="取消", font=("Segoe UI", 10),
                  bg=COLORS["card"], fg=COLORS["fg2"],
                  relief=tk.FLAT, bd=0, padx=20, pady=5,
                  command=dialog.destroy).pack(side=tk.RIGHT, padx=(6, 0))

        def save_settings():
            updates = {}
            for key, var in self._settings_vars.items():
                updates[key] = var.get()
            for key, var in self._settings_bools.items():
                updates[key] = var.get()
            self.settings_mgr.set_many(updates)
            dialog.destroy()
            self._update_timer_ui()

        tk.Button(btn_frame, text="💾 保存设置", font=("Segoe UI", 10, "bold"),
                  bg=COLORS["accent_green"], fg=COLORS["fg"],
                  relief=tk.FLAT, bd=0, padx=20, pady=5,
                  command=save_settings).pack(side=tk.RIGHT)

    # ---------- 窗口事件 ----------

    def _on_close(self):
        if self.timer_engine.is_running() or self.timer_engine.is_paused():
            if not messagebox.askyesno("退出确认",
                                        "计时正在进行中，确定要退出吗？\n退出后计时将丢失。"):
                return
        self.root.destroy()


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    root = tk.Tk()
    app = PomodoroApp(root)
    root.mainloop()
