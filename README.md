# GUI Agent (MVP)

基于 Python 的 CLI 视觉识别 Agent：

- 按显示器编号截图
- 通过 OpenAI 兼容 Responses API 进行多轮推理
- 模型可多次调用截图工具，直到发出完成信号

## 1. 安装

```bash
cd e:\\code\\GUI_agent
python -m venv .venv
.venv\\Scripts\\activate
pip install -e .
```

## 2. 配置

支持三层配置，优先级：**CLI > ENV > 配置文件**。

环境变量：

- `GUI_AGENT_API_BASE_URL`
- `GUI_AGENT_API_KEY`
- `GUI_AGENT_MODEL`
- `GUI_AGENT_TIMEOUT`
- `GUI_AGENT_MAX_ROUNDS`
- `GUI_AGENT_TEMPERATURE`
- `GUI_AGENT_MONITOR_ID`

默认从当前工作目录读取 `config.yaml`。你可以复制 `config.example.yaml` 为 `config.yaml` 并填入实际值。

如果使用阿里云百炼 Qwen，`api_base_url` 可设为：

- `https://dashscope.aliyuncs.com/api/v2/apps/protocols/compatible-mode/v1`

## 3. 运行

```bash
gui-agent --task "观察当前屏幕上的主要内容并总结"
```

或交互输入任务：

```bash
gui-agent
```

常用参数：

- `--api-base-url`
- `--api-key`
- `--model`
- `--monitor-id`
- `--max-rounds`
- `--temperature`
- `--debug`

## 4. 工作流

1. CLI 接收任务并启动 Agent 循环
2. 模型通过 tools 调用 `capture_screenshot`
3. 本地执行截图并把图像（data URL）回传给模型
4. 模型可继续多轮调用，最终通过 `finish_task` 结束
5. 若未结束，达到 `max_rounds` 自动停止

> 可随时使用 `Ctrl+C` 手动中断。