# -*- coding: utf-8 -*-
"""
单元测试 - AI Lamp State Machine
"""

import unittest
from lamp_state_machine import (
    AIState, LampConfig, get_lamp_state,
    is_in_rest_period, validate_peak_periods
)


class TestLampConfig(unittest.TestCase):
    """测试配置类"""

    def test_default_config(self):
        config = LampConfig()
        self.assertTrue(config.rest_period_enabled)
        self.assertEqual(config.rest_period_start, 0)
        self.assertEqual(config.rest_period_end, 360)
        self.assertEqual(len(config.peak_periods), 2)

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
    """测试核心状态机函数"""

    def setUp(self):
        self.config = LampConfig(
            rest_period_enabled=True,
            rest_period_start=0,
            rest_period_end=360,       # 00:00–06:00
            peak_periods=[[540, 720]], # 09:00–12:00
            transition_flash_duration=1,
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
            transition_flash_duration=1,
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
            transition_flash_duration=1,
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


if __name__ == "__main__":
    unittest.main()
