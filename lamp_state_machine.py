# -*- coding: utf-8 -*-
"""
AI Lamp State Machine

根据 AI 工作状态和时段自动切换灯色与模式。

v2 变更：
- 时间精度提升到秒级：current_minute 支持小数分钟（如 539.75 = 08:59:45）
- 过渡闪烁时长改为秒：transition_flash_duration 默认 15 秒，即边界前 15 秒 + 边界后 15 秒，
  每次过渡总闪烁 30 秒
- 新增 LampStateMachine（有状态包装器）：内置闪烁保底——任何原因导致连续闪烁超过
  30 秒时，自动回到正确的稳定状态（长亮/灭灯），并短暂抑制闪烁
"""

from typing import List, Optional, Dict, Union, Callable
from enum import Enum
import time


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
        transition_flash_duration: float = 15.0,  # 秒（边界前/后各闪烁的时长）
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


def is_in_rest_period(current_minute: float, start: int, end: int) -> bool:
    """
    判断当前时间是否在休息期内。
    支持跨天，如 start=22:00(1320), end=06:00(360)
    current_minute 可为小数分钟（秒级精度）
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


def _flash_state(config: LampConfig, color: str) -> Dict[str, Union[str, int, Optional[float]]]:
    """构造闪烁状态字典"""
    return {
        "color": color,
        "mode": "FLASH",
        "pwm_brightness": 100,
        "flash_freq_hz": config.flash_freq_hz,
    }


def _solid_state(color: str, brightness: int = 100) -> Dict[str, Union[str, int, Optional[float]]]:
    """构造常亮/灭灯状态字典"""
    mode = "OFF" if color == "OFF" else "ON"
    return {
        "color": color,
        "mode": mode,
        "pwm_brightness": brightness,
        "flash_freq_hz": None,
    }


def get_steady_state(
    current_minute: float,
    ai_state: AIState,
    config: LampConfig,
) -> Dict[str, Union[str, int, Optional[float]]]:
    """
    返回当前时间/状态下"无过渡闪烁"的稳定状态（闪烁保底用）。

    边界视为瞬间切换：
    - ALERT -> 红灯常亮；休息期 -> 灭灯；BUSY -> 黄灯常亮；
    - IDLE 且处于高峰期 -> 红灯常亮；IDLE 其余时间 -> 绿灯常亮。
    """
    # 第1层：需要介入 → 红灯常亮
    if ai_state == AIState.ALERT:
        return _solid_state("RED")

    # 第2层：休息期 → 灭灯
    if config.rest_period_enabled:
        if is_in_rest_period(current_minute, config.rest_period_start, config.rest_period_end):
            return _solid_state("OFF", 0)

    # 第3层：思考中 → 黄灯常亮
    if ai_state == AIState.BUSY:
        return _solid_state("YELLOW")

    # 高峰期（忽略过渡窗口，边界即切换）→ 红灯常亮；否则空闲 → 绿灯常亮
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            if peak_start <= current_minute < peak_end:
                return _solid_state("RED")
        return _solid_state("GREEN")

    # 兜底 → 灭灯（理论上不会触发）
    return _solid_state("OFF", 0)


def get_lamp_state(
    current_minute: float,
    ai_state: AIState,
    config: LampConfig,
) -> Dict[str, Union[str, int, Optional[float]]]:
    """
    核心函数：根据当前时间和 AI 状态返回灯状态。

    参数：
        current_minute: 当前分钟数，支持小数（秒级精度），如 539.75 = 08:59:45
        ai_state: AI 当前工作状态
        config: 配置实例

    返回值：
        dict: {
            "color": "RED" | "YELLOW" | "GREEN" | "OFF",
            "mode": "ON" | "FLASH" | "OFF",
            "pwm_brightness": int,       # 0–100，预留
            "flash_freq_hz": float | None  # 仅 mode=FLASH 时有效
        }

    过渡闪烁：每个边界（高峰开始/结束）前 transition_flash_duration 秒 +
    后 transition_flash_duration 秒 闪烁，总时长 2 × transition_flash_duration 秒。
    默认 15+15 = 30 秒。
    """
    # 过渡时长：秒 -> 分钟（小数）
    d = config.transition_flash_duration / 60.0

    # 第1层：需要介入 → 红灯常亮
    if ai_state == AIState.ALERT:
        return _solid_state("RED")

    # 第2层：休息期 → 灭灯
    if config.rest_period_enabled:
        if is_in_rest_period(current_minute, config.rest_period_start, config.rest_period_end):
            return _solid_state("OFF", 0)

    # 第3层：思考中 → 黄灯常亮
    if ai_state == AIState.BUSY:
        return _solid_state("YELLOW")

    # 第4层：空闲期 → 高峰期过渡（红灯闪烁，边界前/后各 d 分钟）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            # 高峰期开始前 transition_flash_duration 秒
            if peak_start - d >= 0 and \
               peak_start - d <= current_minute < peak_start:
                return _flash_state(config, "RED")
            # 高峰期开始后 transition_flash_duration 秒
            if peak_start <= current_minute < peak_start + d:
                return _flash_state(config, "RED")

    # 第5层：高峰期 + 空闲 → 红灯常亮（排除两端过渡区，过渡区留给第4/6层闪烁）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            solid_start = peak_start + d
            solid_end = peak_end - d
            if solid_start < solid_end and solid_start <= current_minute < solid_end:
                return _solid_state("RED")

    # 第6层：高峰期 → 空闲期过渡（绿灯闪烁，边界前/后各 d 分钟）
    if ai_state == AIState.IDLE:
        for peak_start, peak_end in config.peak_periods:
            # 高峰期结束前 transition_flash_duration 秒
            if peak_end - d <= current_minute < peak_end:
                return _flash_state(config, "GREEN")
            # 高峰期结束后 transition_flash_duration 秒
            if peak_end <= current_minute < peak_end + d:
                # 确保不超出 1440 分钟
                if peak_end + d <= 1440:
                    return _flash_state(config, "GREEN")

    # 第7层：普通空闲期 → 绿灯常亮
    if ai_state == AIState.IDLE:
        return _solid_state("GREEN")

    # 第8层：兜底 → 灭灯（理论上不会触发）
    return _solid_state("OFF", 0)


class LampStateMachine:
    """
    有状态的状态机包装器：内置"闪烁保底"。

    保证任何情况下连续闪烁不超过 max_flash_seconds 秒（默认 30 秒）：
    - 过渡窗口本身最长就是 2 × transition_flash_duration = 30 秒（默认配置）；
    - 若因任何原因（时钟跳变、轮询异常、指令丢失等）闪烁状态持续超过
      max_flash_seconds 秒，则强制回到正确的稳定状态，并抑制闪烁 60 秒。

    用法：
        machine = LampStateMachine(config)
        state = machine.update(current_minute, ai_state)   # 返回 dict，同 get_lamp_state
    """

    def __init__(
        self,
        config: Optional[LampConfig] = None,
        max_flash_seconds: float = 30.0,
        now_fn: Optional[Callable[[], float]] = None,
        on_timeout: Optional[Callable[[Dict], None]] = None,
    ):
        """
        config: 配置实例，默认 LampConfig()
        max_flash_seconds: 闪烁保底阈值（秒），默认 30
        now_fn: 时钟函数（测试用），默认 time.monotonic
        on_timeout: 保底触发时的回调（用于日志），参数为被中断的闪烁状态 dict
        """
        self.config = config if config is not None else LampConfig()
        self.max_flash_seconds = max_flash_seconds
        self._now = now_fn if now_fn is not None else time.monotonic
        self._on_timeout = on_timeout
        self._flash_start: Optional[float] = None      # 进入闪烁的时刻（单调钟）
        self._suppress_until: Optional[float] = None   # 保底后的闪烁抑制截止时刻

    def update(
        self,
        current_minute: float,
        ai_state: AIState,
    ) -> Dict[str, Union[str, int, Optional[float]]]:
        """
        计算当前应显示的灯状态（带闪烁保底）。

        参数同 get_lamp_state（current_minute 支持小数分钟）。
        """
        now = self._now()

        # 闪烁抑制期：直接返回稳定状态
        if self._suppress_until is not None:
            if now < self._suppress_until:
                return get_steady_state(current_minute, ai_state, self.config)
            self._suppress_until = None

        raw = get_lamp_state(current_minute, ai_state, self.config)

        if raw["mode"] == "FLASH":
            if self._flash_start is None:
                self._flash_start = now
            elif now - self._flash_start >= self.max_flash_seconds:
                # 闪烁保底触发：强制回到稳定状态并抑制闪烁
                self._flash_start = None
                self._suppress_until = now + 60.0
                if self._on_timeout is not None:
                    try:
                        self._on_timeout(raw)
                    except Exception:
                        pass
                return get_steady_state(current_minute, ai_state, self.config)
            return raw

        # 非闪烁状态：重置闪烁计时
        self._flash_start = None
        return raw
