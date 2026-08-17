# -*- coding: utf-8 -*-
"""
单元测试 - AI Lamp State Machine (v2)

v2 变更：过渡闪烁时长单位为秒；get_lamp_state 支持小数分钟（秒级精度）；
新增 LampStateMachine（闪烁保底看门狗）。
"""

import unittest
from lamp_state_machine import (
    AIState, LampConfig, LampStateMachine, get_lamp_state,
    get_steady_state, is_in_rest_period, validate_peak_periods
)


class TestLampConfig(unittest.TestCase):
    """测试配置类"""

    def test_default_config(self):
        config = LampConfig()
        self.assertTrue(config.rest_period_enabled)
        self.assertEqual(config.rest_period_start, 0)
        self.assertEqual(config.rest_period_end, 360)
        self.assertEqual(len(config.peak_periods), 2)
        self.assertEqual(config.transition_flash_duration, 15.0)  # 秒

    def test_invalid_rest_period_start(self):
        with self.assertRaises(ValueError):
            LampConfig(rest_period_start=-1)

    def test_invalid_rest_period_end(self):
        with self.assertRaises(ValueError):
            LampConfig(rest_period_end=1441)

    def test_rest_period_end_at_1440(self):
        """休息期结束允许 24:00（1440），与高峰期时段一致"""
        config = LampConfig(rest_period_start=22 * 60, rest_period_end=1440)
        self.assertEqual(config.rest_period_end, 1440)

    def test_invalid_transition_duration(self):
        with self.assertRaises(ValueError):
            LampConfig(transition_flash_duration=-1)

    def test_fractional_transition_duration(self):
        """过渡时长支持小数秒"""
        config = LampConfig(transition_flash_duration=0.5)
        self.assertEqual(config.transition_flash_duration, 0.5)

    def test_invalid_flash_freq(self):
        with self.assertRaises(ValueError):
            LampConfig(flash_freq_hz=0)

    def test_overlapping_peak_periods(self):
        with self.assertRaises(ValueError):
            LampConfig(peak_periods=[[540, 720], [700, 800]])

    def test_peak_period_start_gte_end(self):
        with self.assertRaises(ValueError):
            LampConfig(peak_periods=[[720, 540]])


class TestIsInRestPeriod(unittest.TestCase):
    """测试休息期判断函数"""

    def test_normal_range(self):
        self.assertTrue(is_in_rest_period(120, 0, 360))   # 02:00
        self.assertFalse(is_in_rest_period(400, 0, 360))  # 06:40

    def test_cross_midnight(self):
        self.assertTrue(is_in_rest_period(1380, 1320, 360))  # 23:00
        self.assertTrue(is_in_rest_period(120, 1320, 360))   # 02:00
        self.assertFalse(is_in_rest_period(720, 1320, 360))  # 12:00

    def test_equal_start_end(self):
        self.assertFalse(is_in_rest_period(500, 500, 500))

    def test_boundary(self):
        # 半开区间 [start, end)
        self.assertTrue(is_in_rest_period(0, 0, 360))
        self.assertFalse(is_in_rest_period(360, 0, 360))

    def test_fractional_minute(self):
        """小数分钟支持（秒级精度）"""
        self.assertTrue(is_in_rest_period(359.99, 0, 360))
        self.assertFalse(is_in_rest_period(360.01, 0, 360))


class TestValidatePeakPeriods(unittest.TestCase):
    """测试高峰期时段校验函数"""

    def test_valid_periods(self):
        self.assertTrue(validate_peak_periods([[540, 720], [840, 1080]]))
        self.assertTrue(validate_peak_periods([]))

    def test_overlapping(self):
        with self.assertRaises(ValueError):
            validate_peak_periods([[540, 720], [710, 800]])
        with self.assertRaises(ValueError):
            validate_peak_periods([[540, 720], [540, 600]])

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            validate_peak_periods([[-1, 720]])
        with self.assertRaises(ValueError):
            validate_peak_periods([[540, 1441]])


class TestGetLampState(unittest.TestCase):
    """测试核心状态机函数（分钟级行为，过渡时长 60 秒 = 前后各 1 分钟）"""

    def setUp(self):
        self.config = LampConfig(
            rest_period_enabled=True,
            rest_period_start=0,
            rest_period_end=360,       # 00:00–06:00
            peak_periods=[[540, 720]], # 09:00–12:00
            transition_flash_duration=60,   # 秒 -> 前后各 1 分钟
            flash_freq_hz=1.0,
        )

    def test_alert_highest_priority(self):
        """第1层：需要介入 → 红灯常亮，覆盖所有其他状态"""
        result = get_lamp_state(120, AIState.ALERT, self.config)  # 休息期
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

        result = get_lamp_state(600, AIState.ALERT, self.config)  # 高峰期
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

        result = get_lamp_state(800, AIState.ALERT, self.config)  # 空闲期
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

    def test_rest_period(self):
        """第2层：休息期 → 灭灯"""
        result = get_lamp_state(120, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "OFF")
        self.assertEqual(result["mode"], "OFF")

        result = get_lamp_state(120, AIState.BUSY, self.config)
        self.assertEqual(result["color"], "OFF")
        self.assertEqual(result["mode"], "OFF")

    def test_busy(self):
        """第3层：思考中 → 黄灯常亮"""
        result = get_lamp_state(600, AIState.BUSY, self.config)
        self.assertEqual(result["color"], "YELLOW")
        self.assertEqual(result["mode"], "ON")

    def test_transition_to_peak(self):
        """第4层：空闲→高峰期过渡 红灯闪烁"""
        # 高峰期开始前1分钟
        result = get_lamp_state(539, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "FLASH")

        # 高峰期开始后1分钟
        result = get_lamp_state(540, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "FLASH")

    def test_peak_period(self):
        """第5层：高峰期 + 空闲 → 红灯常亮"""
        result = get_lamp_state(600, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

    def test_transition_to_idle(self):
        """第6层：高峰期→空闲过渡 绿灯闪烁"""
        # 高峰期结束前1分钟
        result = get_lamp_state(719, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "FLASH")

        # 高峰期结束后1分钟
        result = get_lamp_state(720, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "FLASH")

    def test_idle(self):
        """第7层：普通空闲期 → 绿灯常亮"""
        result = get_lamp_state(800, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")

    def test_no_transition_flash(self):
        """过渡闪烁时长为0时，直接跳过闪烁层"""
        config = LampConfig(
            rest_period_enabled=False,
            peak_periods=[[540, 720]],
            transition_flash_duration=0,
        )
        # 本应是过渡闪烁的时间，现在直接进入高峰期
        result = get_lamp_state(540, AIState.IDLE, config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

        # 本应是过渡闪烁的时间，现在直接进入空闲期
        result = get_lamp_state(720, AIState.IDLE, config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")

    def test_boundary_peak_start_at_midnight(self):
        """高峰期从00:00开始：无'开始前'过渡，'开始后'1分钟仍闪烁"""
        config = LampConfig(
            rest_period_enabled=False,
            peak_periods=[[0, 360]],
            transition_flash_duration=60,
        )
        # 开始后1分钟（[0, 1)）仍处于过渡闪烁
        result = get_lamp_state(0, AIState.IDLE, config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "FLASH")

    def test_rest_period_overrides_transition(self):
        """休息期优先级高于过渡闪烁"""
        config = LampConfig(
            rest_period_enabled=True,
            rest_period_start=530,   # 08:50
            rest_period_end=550,     # 09:10
            peak_periods=[[540, 720]],
            transition_flash_duration=60,
        )
        # 539 本应是过渡闪烁，但处于休息期（08:50–09:10）
        result = get_lamp_state(539, AIState.IDLE, config)
        self.assertEqual(result["color"], "OFF")
        self.assertEqual(result["mode"], "OFF")

    def test_disabled_rest_period(self):
        """禁用休息期时，全天无灭灯"""
        config = LampConfig(
            rest_period_enabled=False,
            peak_periods=[[540, 720]],
        )
        result = get_lamp_state(120, AIState.IDLE, config)
        self.assertEqual(result["color"], "GREEN")  # 空闲期，不是灭灯

    def test_output_format(self):
        """验证输出字典格式正确"""
        result = get_lamp_state(600, AIState.IDLE, self.config)
        self.assertIn("color", result)
        self.assertIn("mode", result)
        self.assertIn("pwm_brightness", result)
        self.assertIn("flash_freq_hz", result)
        self.assertIsInstance(result["pwm_brightness"], int)
        self.assertTrue(0 <= result["pwm_brightness"] <= 100)


class TestFifteenSecondWindows(unittest.TestCase):
    """测试 15 秒过渡窗口（默认配置 transition_flash_duration=15 秒）"""

    def setUp(self):
        self.config = LampConfig(
            rest_period_enabled=False,
            peak_periods=[[540, 720]],   # 09:00–12:00
            transition_flash_duration=15,  # 15 秒
            flash_freq_hz=2.0,
        )

    def test_before_peak_start_window(self):
        """高峰开始前 15 秒内闪烁"""
        # 539.74 (08:59:44.4) 在窗口外 -> 绿灯常亮
        result = get_lamp_state(539.74, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")
        # 539.75 (08:59:45) 窗口开始 -> 红灯闪烁
        result = get_lamp_state(539.75, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "FLASH")
        self.assertEqual(result["flash_freq_hz"], 2.0)
        # 539.99 (08:59:59.4) 仍在窗口内
        result = get_lamp_state(539.99, AIState.IDLE, self.config)
        self.assertEqual(result["mode"], "FLASH")

    def test_after_peak_start_window(self):
        """高峰开始后 15 秒内闪烁"""
        # 540.0 (09:00:00) 窗口开始 -> 红灯闪烁
        result = get_lamp_state(540.0, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "FLASH")
        # 540.1 (09:00:06) 仍在窗口内
        result = get_lamp_state(540.1, AIState.IDLE, self.config)
        self.assertEqual(result["mode"], "FLASH")
        # 540.25 (09:00:15) 窗口结束 -> 红灯常亮
        result = get_lamp_state(540.25, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")
        self.assertEqual(result["flash_freq_hz"], None)

    def test_before_peak_end_window(self):
        """高峰结束前 15 秒内闪烁"""
        # 719.74 在窗口外 -> 红灯常亮
        result = get_lamp_state(719.74, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")
        # 719.75 窗口开始 -> 绿灯闪烁
        result = get_lamp_state(719.75, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "FLASH")

    def test_after_peak_end_window(self):
        """高峰结束后 15 秒内闪烁"""
        # 720.0 (12:00:00) -> 绿灯闪烁
        result = get_lamp_state(720.0, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "FLASH")
        # 720.1 -> 仍闪烁
        result = get_lamp_state(720.1, AIState.IDLE, self.config)
        self.assertEqual(result["mode"], "FLASH")
        # 720.25 (12:00:15) 窗口结束 -> 绿灯常亮
        result = get_lamp_state(720.25, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")

    def test_total_window_is_30_seconds(self):
        """单次过渡总闪烁时长 = 15 秒前 + 15 秒后 = 30 秒"""
        d = self.config.transition_flash_duration
        self.assertEqual(2 * d, 30.0)

    def test_flash_freq_passthrough(self):
        """闪烁频率透传给输出"""
        result = get_lamp_state(539.8, AIState.IDLE, self.config)
        self.assertEqual(result["flash_freq_hz"], 2.0)


class TestSteadyState(unittest.TestCase):
    """测试 get_steady_state（闪烁保底用的稳定状态）"""

    def setUp(self):
        self.config = LampConfig(
            rest_period_enabled=True,
            rest_period_start=0,
            rest_period_end=360,
            peak_periods=[[540, 720]],
            transition_flash_duration=15,
        )

    def test_alert(self):
        self.assertEqual(get_steady_state(100, AIState.ALERT, self.config)["color"], "RED")

    def test_rest(self):
        result = get_steady_state(100, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "OFF")

    def test_busy(self):
        self.assertEqual(get_steady_state(600, AIState.BUSY, self.config)["color"], "YELLOW")

    def test_idle_in_peak(self):
        # 即使处于过渡窗口内（540.1，高峰开始后 15 秒内），稳定状态也是红灯常亮（边界瞬间切换）
        result = get_steady_state(540.1, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")

    def test_idle_before_peak_transition(self):
        # 高峰开始前 15 秒窗口内（539.8），稳定状态仍是绿灯常亮（尚未入峰）
        result = get_steady_state(539.8, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")

    def test_idle_outside_peak(self):
        result = get_steady_state(800, AIState.IDLE, self.config)
        self.assertEqual(result["color"], "GREEN")
        self.assertEqual(result["mode"], "ON")


class TestLampStateMachine(unittest.TestCase):
    """测试 LampStateMachine：闪烁保底看门狗"""

    def setUp(self):
        # 注入可控制的时钟
        self.clock = {"t": 1000.0}
        self.config = LampConfig(
            rest_period_enabled=False,
            peak_periods=[[540, 720]],
            transition_flash_duration=15,
        )
        self.machine = LampStateMachine(
            config=self.config,
            max_flash_seconds=30.0,
            now_fn=lambda: self.clock["t"],
        )

    def advance(self, seconds):
        self.clock["t"] += seconds

    def test_normal_flash_within_limit(self):
        """30 秒内闪烁正常保持"""
        # 处于"高峰开始前"过渡窗口
        self.machine.update(539.8, AIState.IDLE)   # 进入闪烁
        self.advance(10)
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "FLASH")

    def test_flash_timeout_triggers_steady(self):
        """连续闪烁超过 30 秒 -> 自动回到稳定状态"""
        self.machine.update(539.8, AIState.IDLE)   # 进入闪烁 (t=1000)
        self.advance(29)
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "FLASH")  # 29 秒内仍闪烁
        self.advance(2)                            # 累计 31 秒 > 30
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "ON")     # 保底触发 -> 常亮
        self.assertEqual(result["color"], "GREEN") # 窗口内稳态是绿（未入峰）

    def test_suppression_after_timeout(self):
        """保底触发后 60 秒内抑制闪烁"""
        self.machine.update(539.8, AIState.IDLE)
        self.advance(31)
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "ON")
        # 抑制期内即使仍在窗口也不闪烁
        self.advance(30)
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "ON")
        # 60 秒后抑制解除，重新允许闪烁
        self.advance(31)
        result = self.machine.update(539.8, AIState.IDLE)
        self.assertEqual(result["mode"], "FLASH")

    def test_timeout_callback_fired(self):
        """保底触发时回调被调用"""
        fired = []
        machine = LampStateMachine(
            config=self.config,
            max_flash_seconds=30.0,
            now_fn=lambda: self.clock["t"],
            on_timeout=lambda raw: fired.append(raw),
        )
        machine.update(539.8, AIState.IDLE)
        self.advance(31)
        machine.update(539.8, AIState.IDLE)
        self.assertEqual(len(fired), 1)
        self.assertEqual(fired[0]["mode"], "FLASH")

    def test_non_flash_resets_timer(self):
        """非闪烁状态重置闪烁计时"""
        self.machine.update(539.8, AIState.IDLE)   # 闪烁开始
        self.advance(20)
        # 离开窗口 -> 非闪烁
        result = self.machine.update(541.0, AIState.IDLE)
        self.assertEqual(result["mode"], "ON")
        # 再进入闪烁 -> 计时重新开始
        self.advance(1)
        result = self.machine.update(539.9, AIState.IDLE)
        self.assertEqual(result["mode"], "FLASH")
        self.advance(29)
        result = self.machine.update(539.9, AIState.IDLE)
        self.assertEqual(result["mode"], "FLASH")  # 重新计时，未超时

    def test_alert_never_flashes(self):
        """ALERT 不受闪烁保底影响，始终红灯常亮"""
        self.advance(100)
        result = self.machine.update(539.8, AIState.ALERT)
        self.assertEqual(result["color"], "RED")
        self.assertEqual(result["mode"], "ON")


if __name__ == "__main__":
    unittest.main()
