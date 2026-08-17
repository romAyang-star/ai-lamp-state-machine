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
- ✅ 过渡闪烁总时长 30 秒：边界**前 15 秒 + 后 15 秒**（可配置，秒级精度）
- ✅ **闪烁保底**：任何原因导致连续闪烁超过 30 秒，自动回到正确的稳定状态（长亮/灭灯）
- ✅ 闪烁频率可配置
- ✅ 输入合法性校验（高峰期不重叠、时间范围正确）
- ✅ 纯 Python 实现，无外部依赖
- ✅ 类型注解，适合生产环境

---

## 快速开始

### 安装

```bash
# 直接复制源码到项目中即可，无第三方依赖
git clone https://github.com/romAyang-star/ai-lamp-state-machine.git
cd ai-lamp-state-machine
```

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
| `transition_flash_duration` | `float` | `15` | 过渡闪烁时长（**秒**），边界前/后各闪烁该时长，总时长 = 2×该值（默认 15+15=30 秒） |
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
    transition_flash_duration=15,  # 边界前/后各闪烁 15 秒（总 30 秒）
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
| 4 | 空闲 → 高峰期过渡（开始前/后各 `transition_flash_duration` 秒） | 🔴 红灯闪烁 |
| 5 | 高峰期 + 空闲（`IDLE`，不含两端过渡区） | 🔴 红灯常亮 |
| 6 | 高峰期 → 空闲过渡（结束前/后各 `transition_flash_duration` 秒） | 🟢 绿灯闪烁 |
| 7 | 普通空闲期（`IDLE`） | 🟢 绿灯常亮 |
| 8 | 兜底（不会触发） | ⚫ 灭灯 |

**闪烁保底（v2 新增）**：过渡窗口本身最长 2×`transition_flash_duration` 秒（默认 30 秒）。若因任何原因（时钟跳变、轮询异常、指令丢失等）导致**连续闪烁超过 30 秒**，`LampStateMachine` 会自动回到正确的稳定状态（长亮/灭灯），并抑制闪烁 60 秒。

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

### 示例时间线（默认配置，过渡时长 15 秒/侧 = 总 30 秒）

```
时间            | 灯状态
----------------|--------------------------------------------
08:59:45–09:00  | 🔴 红灯闪烁（空闲→高峰过渡，开始前 15 秒）
09:00–09:00:15  | 🔴 红灯闪烁（空闲→高峰过渡，开始后 15 秒）
09:00:15–11:59:45 | 🔴 红灯常亮（高峰期）
11:59:45–12:00  | 🟢 绿灯闪烁（高峰→空闲过渡，结束前 15 秒）
12:00–12:00:15  | 🟢 绿灯闪烁（高峰→空闲过渡，结束后 15 秒）
12:00:15–13:59:45 | 🟢 绿灯常亮（普通空闲期）
13:59:45–14:00  | 🔴 红灯闪烁（空闲→高峰过渡，开始前 15 秒）
14:00–14:00:15  | 🔴 红灯闪烁（空闲→高峰过渡，开始后 15 秒）
14:00:15–17:59:45 | 🔴 红灯常亮（高峰期）
17:59:45–18:00  | 🟢 绿灯闪烁（高峰→空闲过渡，结束前 15 秒）
18:00–18:00:15  | 🟢 绿灯闪烁（高峰→空闲过渡，结束后 15 秒）
18:00:15–23:59  | 🟢 绿灯常亮（普通空闲期）
00:00–06:00     | ⚫ 灭灯（休息期）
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
| `transition_flash_duration` | `float` | `15` | 过渡闪烁时长（**秒**） |
| `flash_freq_hz` | `float` | `1.0` | 闪烁频率（Hz） |

**方法**：

- `validate()` → `bool`：校验配置合法性，若不合法抛出 `ValueError`

### `function get_lamp_state(current_minute, ai_state, config)`

核心函数，根据当前时间和 AI 状态返回灯状态。

**参数**：

| 参数 | 类型 | 说明 |
|------|------|------|
| `current_minute` | `float` | 当前分钟数（0–1439），**支持小数分钟（秒级精度）**，如 `539.75` = 08:59:45 |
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

判断当前时间是否在休息期内（支持跨天，`current_minute` 支持小数）。

### `function validate_peak_periods(periods)`

校验高峰期时段列表是否合法（不允许重叠、时间范围正确）。

### `class LampStateMachine`（v2 新增，闪烁保底）

有状态的状态机包装器，保证任何情况下**连续闪烁不超过 30 秒**（可配置）。

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `config` | `LampConfig` | `LampConfig()` | 配置实例 |
| `max_flash_seconds` | `float` | `30.0` | 闪烁保底阈值（秒） |
| `now_fn` | `callable` | `time.monotonic` | 时钟函数（测试注入用） |
| `on_timeout` | `callable` | `None` | 保底触发时的回调（参数为被中断的闪烁状态 dict） |

**方法**：

- `update(current_minute, ai_state)` → `dict`：同 `get_lamp_state`，但内置闪烁保底。闪烁状态持续超过 `max_flash_seconds` 秒时强制返回 `get_steady_state` 的稳定状态，并抑制闪烁 60 秒。

### `function get_steady_state(current_minute, ai_state, config)`

返回无过渡闪烁的稳定状态（闪烁保底用）。边界视为瞬间切换：ALERT→红灯常亮；休息期→灭灯；BUSY→黄灯常亮；IDLE 且处于高峰期→红灯常亮；其余→绿灯常亮。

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
- 15 秒过渡窗口边界（开始前/后、结束前/后，秒级精度）
- 过渡闪烁总时长 30 秒
- 闪烁保底（连续闪烁超 30 秒自动回稳态、超时后 60 秒抑制、计时重置、超时回调）
- 跨天休息期（如 22:00–06:00）
- 高峰期配置合法性校验
- 非法配置拒绝（重叠、无效时间）
- 边界情况（00:00 高峰开始、24:00 高峰结束）
- 过渡闪烁时 AI 状态变化

---

## 许可

MIT License，详见 [LICENSE](LICENSE)。
