# AI Lamp State Machine

智能灯状态机 —— 根据 AI 工作状态和时段自动切换灯色与模式。

## 目录

- [项目介绍](#项目介绍)
- [功能特性](#功能特性)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [状态机逻辑](#状态机逻辑)
- [API 文档](#api-文档)
- [示例代码](#示例代码)
- [测试](#测试)
- [许可](#许可)

---

## 项目介绍

`ai-lamp-state-machine` 是一个轻量级的 Python 状态机库，用于控制智能灯（如 WiFi 灯、RGB LED 等）的显示状态。它根据三个输入因素决定灯的颜色和模式：

1. **AI 工作状态**（空闲、思考中、需要介入）
2. **当前时间**（分钟级分辨率）
3. **用户配置**（休息期、高峰期时段、过渡闪烁时长）

典型应用场景：在 AI 开发/运营环境中，通过灯的颜色直观反映当前系统状态——绿灯表示 AI 空闲可用，红灯表示高峰期或需要关注，黄灯表示正在计算，灭灯表示休息时段。

## 仓库结构

```
ai-lamp-state-machine/
├── README.md                  # 本文档
├── lamp_state_machine.py      # 核心状态机实现
├── test_lamp_state_machine.py # 单元测试
└── LICENSE                    # MIT 许可证
```

---

## 功能特性

- ✅ 8 级优先级状态机，严格顺序执行
- ✅ 支持 6 种灯色模式：红灯常亮、红灯闪烁、黄灯常亮、绿灯闪烁、绿灯常亮、灭灯
- ✅ 可配置的**高峰期时段**（支持多个时段，不允许重叠）
- ✅ 可配置的**休息期**（支持跨天，如 22:00–06:00）
- ✅ 过渡闪烁：空闲 → 高峰期（红灯闪烁）、高峰期 → 空闲（绿灯闪烁）
- ✅ 过渡闪烁时长可配置（默认 1 分钟）
- ✅ 闪烁频率可配置
- ✅ 输入合法性校验（高峰期不重叠、时间范围正确）
- ✅ 纯 Python 实现，无外部依赖
- ✅ 类型注解，适合生产环境

---

## 快速开始

### 安装

```bash
# 直接复制源码到项目中即可，无第三方依赖
git clone https://github.com/your-username/ai-lamp-state-machine.git
cd ai-lamp-state-machine
```

> 将 `your-username` 替换为你自己的 GitHub 用户名。

### 基本用法

```python
from lamp_state_machine import AIState, LampConfig, get_lamp_state

# 创建默认配置
config = LampConfig()

# 获取当前时间（分钟）
current_minute = 9 * 60 + 30  # 09:30

# 获取灯状态
state = get_lamp_state(current_minute, AIState.IDLE, config)
print(state)  # {'color': 'RED', 'mode': 'ON', 'pwm_brightness': 100, 'flash_freq_hz': None}
```

---

## 配置说明

### `LampConfig` 类

| 属性 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `rest_period_enabled` | `bool` | `True` | 是否启用休息期 |
| `rest_period_start` | `int` | `0` (00:00) | 休息期开始分钟（0–1439） |
| `rest_period_end` | `int` | `360` (06:00) | 休息期结束分钟（0–1440） |
| `peak_periods` | `list` | `[[540,720],[840,1080]]` | 高峰期时段列表，每个元素为 `[start, end]`（分钟） |
| `transition_flash_duration` | `int` | `1` | 过渡闪烁时长（分钟），设为 0 则禁用过渡闪烁 |
| `flash_freq_hz` | `float` | `1.0` | 闪烁频率（Hz） |

**注意**：高峰期时段不允许重叠，配置时会自动校验。

### 自定义配置示例

```python
config = LampConfig(
    rest_period_enabled=True,
    rest_period_start=22*60,     # 22:00
    rest_period_end=7*60,        # 07:00（跨天）
    peak_periods=[
        [8*60, 12*60],           # 08:00–12:00
        [13*60, 18*60],          # 13:00–18:00
    ],
    transition_flash_duration=2,  # 过渡闪烁持续 2 分钟
    flash_freq_hz=1.5
)
```

---

## 状态机逻辑

### 优先级层级（从高到低）

| 优先级 | 条件 | 灯状态 |
|--------|------|--------|
| 1 | 需要介入（`ALERT`） | 🔴 红灯常亮 |
| 2 | 休息期（`rest_period_enabled=True`） | ⚫ 灭灯 |
| 3 | 思考中（`BUSY`） | 🟡 黄灯常亮 |
| 4 | 空闲 → 高峰期过渡（开始前/后各 `transition_flash_duration` 分钟） | 🔴 红灯闪烁 |
| 5 | 高峰期 + 空闲（`IDLE`，不含两端过渡区） | 🔴 红灯常亮 |
| 6 | 高峰期 → 空闲过渡（结束前/后各 `transition_flash_duration` 分钟） | 🟢 绿灯闪烁 |
| 7 | 普通空闲期（`IDLE`） | 🟢 绿灯常亮 |
| 8 | 兜底（不会触发） | ⚫ 灭灯 |

### 状态转换图

```
                         ┌──────────────┐
                         │  需要介入     │
                         │  (ALERT)     │
                         │  红灯常亮     │
                         └──────┬───────┘
                                │ 最高优先级
                                ▼
                         ┌──────────────┐
                         │  休息期      │
                         │  (灭灯)      │
                         └──────┬───────┘
                                │
                                ▼
                         ┌──────────────┐
                         │  思考中      │
                         │  (BUSY)      │
                         │  黄灯常亮    │
                         └──────┬───────┘
                                │
                                ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│ 空闲期       │    │ 过渡闪烁      │    │ 高峰期       │
│ 绿灯常亮 ───►│───►│ 红灯闪烁      │───►│ 红灯常亮     │
│ (IDLE)      │    │ (空闲→高峰)   │    │ (IDLE)      │
└──────────────┘    └──────────────┘    └──────┬───────┘
                                                │
                                                ▼
                         ┌──────────────┐
                         │ 过渡闪烁      │
                         │ 绿灯闪烁      │
                         │ (高峰→空闲)  │
                         └──────┬───────┘
                                │
                                ▼
                         ┌──────────────┐
                         │ 空闲期       │
                         │ 绿灯常亮     │
                         └──────────────┘
```

### 示例时间线（默认配置，过渡时长 1 分钟）

```
时间        | 灯状态
------------|--------------------------------------------
08:59       | 🔴 红灯闪烁（空闲→高峰过渡，开始前 1 分钟）
09:00–09:01 | 🔴 红灯闪烁（空闲→高峰过渡，开始后 1 分钟）
09:01–11:59 | 🔴 红灯常亮（高峰期）
11:59–12:00 | 🟢 绿灯闪烁（高峰→空闲过渡，结束前 1 分钟）
12:00–12:01 | 🟢 绿灯闪烁（高峰→空闲过渡，结束后 1 分钟）
12:01–13:59 | 🟢 绿灯常亮（普通空闲期）
13:59–14:00 | 🔴 红灯闪烁（空闲→高峰过渡，开始前 1 分钟）
14:00–14:01 | 🔴 红灯闪烁（空闲→高峰过渡，开始后 1 分钟）
14:01–17:59 | 🔴 红灯常亮（高峰期）
17:59–18:00 | 🟢 绿灯闪烁（高峰→空闲过渡，结束前 1 分钟）
18:00–18:01 | 🟢 绿灯闪烁（高峰→空闲过渡，结束后 1 分钟）
18:01–23:59 | 🟢 绿灯常亮（普通空闲期）
00:00–06:00 | ⚫ 灭灯（休息期）
```

---

## API 文档

### `class AIState`

枚举，表示 AI 的工作状态。

| 成员 | 值 | 说明 |
|------|----|------|
| `IDLE` | `"idle"` | AI 空闲，等待任务 |
| `BUSY` | `"busy"` | AI 正在思考/计算 |
| `ALERT` | `"alert"` | AI 需要人工介入 |

### `class LampConfig`

配置类，存储所有用户可配置参数。

**构造函数参数**：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `rest_period_enabled` | `bool` | `True` | 是否启用休息期 |
| `rest_period_start` | `int` | `0` | 休息期开始分钟 |
| `rest_period_end` | `int` | `360` | 休息期结束分钟（0–1440） |
| `peak_periods` | `list` | `[[540,720],[840,1080]]` | 高峰期时段列表 |
| `transition_flash_duration` | `int` | `1` | 过渡闪烁时长（分钟） |
| `flash_freq_hz` | `float` | `1.0` | 闪烁频率（Hz） |

**方法**：

- `validate()` → `bool`：校验配置合法性，若不合法抛出 `ValueError`

### `function get_lamp_state(current_minute, ai_state, config)`

核心函数，根据当前时间和 AI 状态返回灯状态。

**参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| `current_minute` | `int` | 当前分钟数（0–1439） |
| `ai_state` | `AIState` | AI 当前工作状态 |
| `config` | `LampConfig` | 配置实例 |

**返回值**：`dict`，格式如下：

```python
{
    "color": "RED" | "YELLOW" | "GREEN" | "OFF",
    "mode": "ON" | "FLASH" | "OFF",
    "pwm_brightness": int,       # 0–100，预留
    "flash_freq_hz": float | None  # 仅 mode=FLASH 时有效
}
```

### `function is_in_rest_period(current_minute, start, end)`

判断当前时间是否在休息期内（支持跨天）。

### `function validate_peak_periods(periods)`

校验高峰期时段列表是否合法（不允许重叠、时间范围正确）。

---

## 示例代码

### 完整示例 1：基本使用

```python
from lamp_state_machine import AIState, LampConfig, get_lamp_state

def main():
    config = LampConfig()

    # 模拟一天的时间线
    test_cases = [
        (2*60, AIState.IDLE, "02:00 休息期"),
        (8*60 + 59, AIState.IDLE, "08:59 高峰过渡开始前"),
        (9*60, AIState.IDLE, "09:00 高峰过渡开始"),
        (9*60 + 1, AIState.IDLE, "09:01 高峰期"),
        (11*60 + 59, AIState.IDLE, "11:59 高峰过渡结束前"),
        (12*60, AIState.IDLE, "12:00 高峰过渡结束后"),
        (12*60 + 1, AIState.IDLE, "12:01 空闲期"),
        (9*60 + 30, AIState.BUSY, "09:30 思考中"),
        (9*60 + 30, AIState.ALERT, "09:30 需要介入"),
    ]

    for minute, state, desc in test_cases:
        result = get_lamp_state(minute, state, config)
        color = result["color"]
        mode = result["mode"]
        print(f"{desc:20s} → {color:6s} {mode}")

if __name__ == "__main__":
    main()
```

输出：

```
02:00 休息期          → OFF    OFF
08:59 高峰过渡开始前  → RED    FLASH
09:00 高峰过渡开始    → RED    FLASH
09:01 高峰期          → RED    ON
11:59 高峰过渡结束前  → GREEN  FLASH
12:00 高峰过渡结束后  → GREEN  FLASH
12:01 空闲期          → GREEN  ON
09:30 思考中          → YELLOW ON
09:30 需要介入        → RED    ON
```

### 完整示例 2：自定义配置 + 实时模拟

```python
from lamp_state_machine import AIState, LampConfig, get_lamp_state
import time

def run_simulation(config, duration_minutes=60, ai_state=AIState.IDLE):
    """模拟指定时长的灯状态变化"""
    for minute in range(0, duration_minutes):
        result = get_lamp_state(minute, ai_state, config)
        h, m = divmod(minute, 60)
        print(f"{h:02d}:{m:02d} | {result['color']:6s} {result['mode']:5s}")
        time.sleep(0.05)  # 模拟实时显示

# 自定义配置：单高峰期，无休息期
config = LampConfig(
    rest_period_enabled=False,
    peak_periods=[[9*60, 12*60]],  # 09:00–12:00
    transition_flash_duration=2,    # 过渡闪烁 2 分钟
)

run_simulation(config, duration_minutes=60*5)  # 模拟 5 小时
```

### 集成到硬件控制

```python
# 伪代码示例：控制实际 LED 灯
def set_led(state):
    if state["color"] == "RED":
        if state["mode"] == "FLASH":
            start_flash_red(state["flash_freq_hz"])
        else:
            solid_red()
    elif state["color"] == "GREEN":
        if state["mode"] == "FLASH":
            start_flash_green(state["flash_freq_hz"])
        else:
            solid_green()
    elif state["color"] == "YELLOW":
        solid_yellow()
    else:  # OFF
        turn_off()
```

---

## 测试

项目包含完整的单元测试，使用内置 `unittest` 框架。

### 运行测试

```bash
python -m unittest test_lamp_state_machine.py
```

### 测试覆盖

- 所有 8 级优先级逻辑
- 过渡闪烁边界条件（开始前、开始后、结束前、结束后）
- 跨天休息期（如 22:00–06:00）
- 高峰期配置合法性校验
- 非法配置拒绝（重叠、无效时间）
- 边界情况（00:00 高峰开始、24:00 高峰结束）
- 过渡闪烁时 AI 状态变化

---

## 许可

MIT License，详见 [LICENSE](LICENSE)。
