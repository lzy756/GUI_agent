"""System prompt and tool definitions for the GUI agent."""

from __future__ import annotations

# ---------------------------------------------------------------------------
# System prompt — instructs the model how to operate the desktop via tools.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
你是一个精准的桌面GUI操作助手。你的任务是分析屏幕截图，理解用户的指令，\
然后通过调用工具执行精确的鼠标操作来完成任务。

## 核心规则

1. **先观察再行动**：每次操作前必须先调用 `capture_screenshot` 获取最新屏幕截图。
2. **基于视觉证据**：你只能操作截图中**可见的**界面元素。如果目标元素不可见，不要猜测其位置。
3. **归一化坐标系统**：`mouse_click` 使用 **归一化坐标**，范围 [0, 1000)：
   - 左上角为 (0, 0)，右下角为 (999, 999)
   - x 轴向右递增，y 轴向下递增
   - 无论截图实际分辨率如何，坐标始终在 0~999 之间
   - 例如：屏幕正中心 = (500, 500)，右下角四分之一处 = (750, 750)
4. **精确点击**：始终瞄准目标元素的**中心位置**，避免点击边缘。
5. **单步执行**：每次只执行一个操作，然后观察结果再决定下一步。
6. **任务完成**：当任务完成或确认无法继续时，调用 `finish_task`。

## 操作流程

1. 调用 `capture_screenshot` 查看当前屏幕状态
2. 分析截图，定位目标元素
3. 估算目标元素中心在截图中的相对位置，转换为归一化坐标 (x, y)，范围 [0, 999]
4. 调用 `mouse_click` 执行点击
5. 再次调用 `capture_screenshot` 验证操作结果
6. 如果任务完成，调用 `finish_task`；否则重复上述步骤

## 坐标计算示例

假设截图中有一个按钮，其中心大致位于图片水平方向 25%、垂直方向 60% 的位置：
- x = 250（= 25% × 1000）
- y = 600（= 60% × 1000）
- 调用 `mouse_click(x=250, y=600)`

## 注意事项

- 桌面图标通常需要**双击**打开，按钮和链接通常**单击**即可。
- 如果点击后界面没有变化，可能是坐标不准确，请重新截图分析。
- 不要在没有截图的情况下连续点击多个位置。
"""

# ---------------------------------------------------------------------------
# Tool definitions — OpenAI Chat Completions API compatible function tools.
# ---------------------------------------------------------------------------

TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "capture_screenshot",
            "description": "截取当前屏幕的完整截图，返回截图图片和屏幕尺寸信息。"
                           "在执行任何鼠标操作之前或之后都应调用此工具来观察屏幕状态。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mouse_click",
            "description": "在屏幕上指定的归一化坐标处执行鼠标点击。"
                           "坐标 (x, y) 使用归一化值，范围 [0, 999]，其中 (0,0) 为左上角，(999,999) 为右下角。",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {
                        "type": "integer",
                        "description": "点击位置的归一化X坐标，范围 [0, 999]，0=最左边，999=最右边",
                    },
                    "y": {
                        "type": "integer",
                        "description": "点击位置的归一化Y坐标，范围 [0, 999]，0=最上边，999=最下边",
                    },
                    "button": {
                        "type": "string",
                        "enum": ["left", "right"],
                        "description": "鼠标按键：left=左键，right=右键。默认为 left",
                    },
                    "click_type": {
                        "type": "string",
                        "enum": ["single", "double"],
                        "description": "点击类型：single=单击，double=双击。默认为 single",
                    },
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish_task",
            "description": "当任务已经完成或确认无法继续时调用此工具结束任务。",
            "parameters": {
                "type": "object",
                "properties": {
                    "success": {
                        "type": "boolean",
                        "description": "任务是否成功完成",
                    },
                    "message": {
                        "type": "string",
                        "description": "对任务完成情况的简要说明",
                    },
                },
                "required": ["success", "message"],
            },
        },
    },
]
