"""浅草寺抽签：纯文字 + 内联按钮版。

签文全部来自本地数据（sensoji_data.py），不调用任何 AI。
签文本身已经足够直白，包含诗文、解析、建议与运势细节，无需二次解读。
"""

from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path

from astrbot.api.all import *

from data.plugins.astrbot_plugin_sensoji.sensoji_data import sensoji_results

from .buttons import build_keyboard, is_own_button, send_with_buttons

# 数据文件路径（存储在插件目录下）
DATA_FILE = Path(__file__).parent / "user_daily_results.json"
CHANGE_COUNT_FILE = Path(__file__).parent / "user_change_counts.json"

# 默认按钮：再抽一签、看说明
DEFAULT_BUTTONS = [
    {
        "__template_key": "button",
        "id": "again",
        "label": "再抽一签",
        "action": "command",
        "value": "/浅草寺转运",
        "style": "primary",
        "row": 0,
    },
    {
        "__template_key": "button",
        "id": "help",
        "label": "使用说明",
        "action": "command",
        "value": "/浅草寺帮助",
        "style": "default",
        "row": 0,
    },
]


# 加载数据
def load_data():
    """从 JSON 文件加载用户抽签结果"""
    if DATA_FILE.exists():
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_data(data):
    """将用户抽签结果保存到 JSON 文件"""
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_change_counts():
    """加载用户转运次数记录"""
    if CHANGE_COUNT_FILE.exists():
        with open(CHANGE_COUNT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_change_counts(data):
    """保存用户转运次数记录"""
    with open(CHANGE_COUNT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@register(
    "astrbot_plugin_sensoji",
    "Shouugou",
    "浅草寺抽签插件（文字版，带按钮）",
    "1.3.0",
    "https://github.com/Shouugou/astrbot_plugin_sensoji",
)
class SensojiPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        # 框架在插件没有配置文件时只传 context，这里必须允许 config 为空。
        self.config = config if config is not None else {}
        self.enable_change = self.config.get("enable_change_fortune", True)
        self.max_change_times = (
            self.config.get("max_change_fortune_times", 3) if self.enable_change else 0
        )

    # ---------- 工具 ----------

    def get_fortune_message(self, selected_result):
        """构建签文结果信息"""
        return (
            f"{selected_result['result']}\n\n"
            f"诗文：{selected_result['poetry']}\n\n"
            f"解析：{selected_result['interpretation']}\n\n"
            f"建议：{selected_result['suggestion']}\n\n"
            f"运势细节：{selected_result['horoscope_details']}"
        )

    def get_or_generate_result(
        self, user_id, today, is_change_fortune=False, result_data=sensoji_results
    ):
        """获取用户的抽签结果或生成新的签文"""
        user_daily_results = load_data()

        # 检查用户是否已有当天结果，日期过期就清掉
        if user_id in user_daily_results:
            if user_daily_results[user_id]["date"] != today:
                del user_daily_results[user_id]
                save_data(user_daily_results)

        # 用户当天没有结果，或本次是转运，就重新抽
        if user_id not in user_daily_results or is_change_fortune:
            selected_result = random.choice(result_data)
            result_message = self.get_fortune_message(selected_result)

            user_daily_results[user_id] = {
                "date": today,
                "result": result_message,
            }
            save_data(user_daily_results)

        return user_daily_results[user_id]["result"]

    def _format_card(self, title: str, result: str, footer: str = "") -> str:
        """把签文包成带分隔线的文字卡片。

        签名单独占一行并加粗，其余段落保持原样。
        """
        lines = result.split("\n\n")
        body = "\n\n".join(lines[1:]) if len(lines) > 1 else result
        head = lines[0] if lines else ""

        text = (
            f"🏮 浅草寺 · {title}\n"
            "────────────────\n"
            f"**{head}**\n\n"
            f"{body}\n"
            "────────────────"
        )
        if footer:
            text += f"\n{footer}"
        text += "\n心诚则灵，签文仅供参考"
        return text

    # ---------- 发送 ----------

    async def _send_card(self, event: AstrMessageEvent, text: str) -> bool:
        """发文字卡片并挂按钮；平台不支持键盘时回退纯文本。"""
        try:
            sent = await send_with_buttons(
                event,
                text,
                self.config.get("buttons"),
                callback_prefix="sensoji",
                fallback=DEFAULT_BUTTONS,
                log=logger.warning,
            )
            return sent
        except Exception as exc:
            logger.error(f"[浅草寺] 带按钮发送失败：{exc}")
            return False

    # ---------- 指令 ----------

    @command("浅草寺帮助")
    async def help(self, event: AstrMessageEvent):
        """显示抽签插件帮助信息"""
        event.stop_event()
        change_line = (
            "2. 浅草寺转运 - 重新抽取签文(每日限{}次)".format(
                "∞" if self.max_change_times == 0 else self.max_change_times
            )
            if self.enable_change
            else "2. 浅草寺转运 - (功能已禁用)"
        )
        help_msg = (
            "🏮 浅草寺抽签 · 使用说明\n"
            "────────────────\n"
            "1. 浅草寺抽签 - 每日抽取一次签文\n"
            f"{change_line}\n"
            "────────────────\n"
            "签文为本地数据，不消耗 AI。"
        )
        if not await self._send_card(event, help_msg):
            yield event.plain_result(help_msg)

    @command("浅草寺抽签")
    async def select_fortune(self, event: AstrMessageEvent):
        """浅草寺抽签"""
        event.stop_event()
        user_id = event.get_sender_id()
        today = str(date.today())
        try:
            result = self.get_or_generate_result(user_id, today)
            text = self._format_card("今日签文", result)
            logger.info(f"[浅草寺] 用户 {user_id} 抽签")
            if not await self._send_card(event, text):
                yield event.plain_result(text)
        except Exception as exc:
            logger.error(f"[浅草寺] 抽签失败：{exc}")
            yield event.plain_result(f"⚠️ 抽签失败：{exc}")

    @command("浅草寺转运")
    async def change_fortune(self, event: AstrMessageEvent):
        """浅草寺转运"""
        event.stop_event()

        if not self.enable_change:
            text = (
                "🏮 浅草寺 · 功能不可用\n"
                "────────────────\n"
                "当前管理员已禁用转运功能\n"
                "如需使用请联系管理员"
            )
            if not await self._send_card(event, text):
                yield event.plain_result(text)
            return

        user_id = event.get_sender_id()
        today = str(date.today())
        user_daily_results = load_data()
        change_counts = load_change_counts()

        # 初始化用户转运次数记录
        if user_id not in change_counts:
            change_counts[user_id] = {"date": today, "count": 0}

        # 跨天就重置次数
        if change_counts[user_id]["date"] != today:
            change_counts[user_id] = {"date": today, "count": 0}

        # 检查转运次数上限
        if (
            self.max_change_times > 0
            and change_counts[user_id]["count"] >= self.max_change_times
        ):
            text = (
                "🏮 浅草寺 · 转运失败\n"
                "────────────────\n"
                f"今日转运次数已达上限（{self.max_change_times} 次）\n"
                "明天再来试试吧"
            )
            if not await self._send_card(event, text):
                yield event.plain_result(text)
            return

        # 今天抽过就重抽，没抽过算首次抽签
        is_change_fortune = (
            user_id in user_daily_results
            and user_daily_results[user_id]["date"] == today
        )
        try:
            result = self.get_or_generate_result(user_id, today, is_change_fortune)

            if is_change_fortune:
                change_counts[user_id]["count"] += 1
                save_change_counts(change_counts)

            limit_text = (
                self.max_change_times if self.max_change_times > 0 else "∞"
            )
            footer = f"今日已转运 {change_counts[user_id]['count']}/{limit_text} 次"
            text = self._format_card("转运结果", result, footer)
            logger.info(f"[浅草寺] 用户 {user_id} 转运")
            if not await self._send_card(event, text):
                yield event.plain_result(text)
        except Exception as exc:
            logger.error(f"[浅草寺] 转运失败：{exc}")
            yield event.plain_result(f"⚠️ 转运失败：{exc}")

    # ---------- 按钮回调 ----------

    @button_action()
    async def on_button(self, event: AstrMessageEvent):
        """处理本插件按钮的 callback 动作。"""
        interaction = event.get_button_interaction()
        if interaction is None:
            return
        # 这个 handler 会收到所有按钮点击，只认自己发出去的按钮
        if not is_own_button(interaction.action_id, "sensoji"):
            return
        event.stop_event()
        data = interaction.data or {}
        value = str(data.get("c") or "").strip()
        if not value:
            return
        try:
            if value.startswith("/浅草寺帮助"):
                async for item in self.help(event):
                    yield item
            elif value.startswith("/浅草寺转运"):
                async for item in self.change_fortune(event):
                    yield item
            elif value.startswith("/浅草寺抽签"):
                async for item in self.select_fortune(event):
                    yield item
            else:
                yield event.plain_result(f"未知动作：{value}")
        except Exception as exc:
            logger.error(f"[浅草寺] 按钮处理失败：{exc}")
            yield event.plain_result(f"执行失败：{exc}")
