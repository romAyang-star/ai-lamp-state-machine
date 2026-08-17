# -*- coding: utf-8 -*-
"""
AI Lamp State Machine

根据 AI 工作状态和时段自动切换灯色与模式。
"""

from typing import List, Optional, Dict, Union
from enum import Enum


class AIState(Enum):
    """AI 工作状态枚举"""
    IDLE = "idle"       # 空闲
    BUSY = "busy"       # 思考中
    ALERT = "alert"     # 需要介入


class LampConfig:
    """灯状态机配置类"""

    def __init__(
        self,
        rest_period_enabled: bool = True,
        rest_period_start: int = 0,          # 00:00
        rest_period_end: int = 360,          # 06:00
        peak_periods: List[List[int]] = None,
        transition_flash_duration: int = 1,  # 分钟
        flash_freq_hz: float = 1.0,
    ):
        self.rest_period_enabled = rest_period_enabled
        self.rest_period_start = rest_period_start
        self.rest_period_end = rest_period_end
        self.peak_periods = peak_periods if peak_periods is not None else [[540, 720], [840, 1080]]
        self.transition_flash_duration = transition_flash_duration
        self.flash_freq_hz = flash_freq_hz

        self.validate()

    def validate(self) -> bool:
        """校验配置合法性，不合法则抛出 ValueError"""
        # 校验时间范围
        if not (0 <= self.rest_period_start < 1440):
            raise ValueError(f"休息期开始时间超出范围: {self.rest_period_start}")
        if not (0 <= self.rest_period_end <= 1440):
            raise ValueError(f"休息期结束时间超出范围: {self.rest_period_end}")
        if self.transition_flash_duration < 0:
            raise ValueError(f"过渡闪烁时长不能为负数: {self.transition_flash_duration}")
        if self.flash_freq_hz <= 0:
            raise ValueError(f"闪烁频率必须大于0: {self.flash_freq_hz}")

        # 校验高峰期时段
        validate_peak_periods(self.peak_periods)

        return True


def is_in_rest_period(current_minute: int, start: int, end: int) -> bool:
    """
    判断当前时间是否在休息期内。
    支持跨天，如 start=22:00(1320), end=06:00(360)
    """
    if start == end:
        return False
    if start < end:
        # 非跨天：如 00:00–06:00
        return start <= current_minute < end
    else:
        # 跨天：如 22:00–06:00
        return current_minute >= start or current_minute < end


def validate_peak_periods(periods: List[List[int]]) -> bool:
    """
    校验高峰期时段列表是否合法。
    规则：
    - 每个时段为 [start, end)，start < end
    - 时段之间不允许重叠
    - 所有时间在 0–1440 范围内
    - 至少有一个时段（如果列表非空）
    """
    if not periods:
        return True

    # 校验每个时段
    for i, (start, end) in enumerate(periods):
        if not (0 <= start < 1440):
            raise ValueError(f"高峰期时段 {i} 开始时间超出范围: {start}")
        if not (0 <= end <= 1440):
            raise ValueError(f"高峰期时段 {i} 结束时间超出范围: {end}")
        if start >= end:
            raise ValueError(f"高峰期时段 {i} 开始时间不小于结束时间: [{start}, {end})")

    # 校验重叠（按开始时间排序）
    sorted_periods = sorted(periods, key=lambda x: x[0])
    for i in range(len(sorted_periods) - 1):
        if sorted_periods[i][1] > sorted_periods[i + 1][0]:
            raise ValueError(
                f"高峰期时段重叠: [{sorted_periods[i][0]}, {sorted_periods[i][1]}) "
                f"和 [{sorted_periods[i+1][0]}, {sorted_periods[i+1][1]})"
            )

    return True


def get_lamp_state(
    current_minute: int,
    ai_state: AIState,
    config: LampConfig,
) -> Dict[str, Union[str, int, Optional[float]]]:
    """
    核心函数：根据当前时间和 AI 状态返回灯状态。

    参数：
        current_minute: 当前分钟数（0–1439）
        ai_state: AI 当前工作状态
        config: 配置实例

    返回值：
        dict: {
            "color": "RED" | "YELLOW" | "GREEN" | "OFF",
            "mode": "ON" | "FLASH" | "OFF",
            "pwm_brightness": int,       # 0–100，预留
            "flash_freq_hz": float | None  # 仅 mode=FLASH 时有效
        }
    """
    # 第1层：需要介入 → 红灯常亮
    if ai_state == AIState.ALERT:
        return {
            "color": "RED",
            "mode": "ON",
            "pwm_brightness": 100,
            "flash_freq_hz": None,
        }

    # 第2层：休息期 → 灭灯
    if config.rest_period_enabled:
        if is_in_rest_period(current_minute, config.rest_period_start, config.rest_period_end):
            return {
                "color": "OFF",
                "mode": "OFF",
                "pwm_brightness": 0,
                "flash_freq_hz": None,
            }

    # 第3层：思考中 → 黄灯常亮
    if ai_state == AIState.BUSY:
        return {
            "color": "YELLOW",
            "mode": "ON",
            "pwm_brightness": 100,
            "flash_freq_hz": None,
        }

    # 第4层：空闲期 → 高峰期过渡（红灯闪烁）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            # 高峰期开始前 transition_flash_duration 分钟
            if peak_start - config.transition_flash_duration >= 0 and \
               peak_start - config.transition_flash_duration <= current_minute < peak_start:
                return {
                    "color": "RED",
                    "mode": "FLASH",
                    "pwm_brightness": 100,
                    "flash_freq_hz": config.flash_freq_hz,
                }
            # 高峰期开始后 transition_flash_duration 分钟
            if peak_start <= current_minute < peak_start + config.transition_flash_duration:
                return {
                    "color": "RED",
                    "mode": "FLASH",
                    "pwm_brightness": 100,
                    "flash_freq_hz": config.flash_freq_hz,
                }

    # 第5层：高峰期 + 空闲 → 红灯常亮（排除两端过渡区，过渡区留给第4/6层闪烁）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            solid_start = peak_start + config.transition_flash_duration
            solid_end = peak_end - config.transition_flash_duration
            if solid_start < solid_end and solid_start <= current_minute < solid_end:
                return {
                    "color": "RED",
                    "mode": "ON",
                    "pwm_brightness": 100,
                    "flash_freq_hz": None,
                }

    # 第6层：高峰期 → 空闲期过渡（绿灯闪烁）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            # 高峰期结束前 transition_flash_duration 分钟
            if peak_end - config.transition_flash_duration <= current_minute < peak_end:
                return {
                    "color": "GREEN",
                    "mode": "FLASH",
                    "pwm_brightness": 100,
                    "flash_freq_hz": config.flash_freq_hz,
                }
            # 高峰期结束后 transition_flash_duration 分钟
            if peak_end <= current_minute < peak_end + config.transition_flash_duration:
                # 确保不超出 1440 分钟
                if peak_end + config.transition_flash_duration <= 1440:
                    return {
                        "color": "GREEN",
                        "mode": "FLASH",
                        "pwm_brightness": 100,
                        "flash_freq_hz": config.flash_freq_hz,
                    }

    # 第7层：普通空闲期 → 绿灯常亮
    if ai_state == AIState.IDLE:
        return {
            "color": "GREEN",
            "mode": "ON",
            "pwm_brightness": 100,
            "flash_freq_hz": None,
        }

    # 第8层：兜底 → 灭灯（理论上不会触发）
    return {
        "color": "OFF",
        "mode": "OFF",
        "pwm_brightness": 0,
        "flash_freq_hz": None,
    }
