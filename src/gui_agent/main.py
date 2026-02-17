"""CLI entry point for the GUI agent."""

from __future__ import annotations

import argparse
import sys

from gui_agent.agent.loop import run_agent_loop
from gui_agent.config import load_config
from gui_agent.logging_setup import setup_logging
from gui_agent.tools.screenshot import setup_dpi_awareness


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="GUI 视觉自动化 Agent")
    p.add_argument("--task", type=str, default=None,
                   help="任务描述，省略则进入交互输入模式")
    p.add_argument("--api-base-url", type=str, default=None)
    p.add_argument("--api-key", type=str, default=None)
    p.add_argument("--model", type=str, default=None)
    p.add_argument("--timeout", type=float, default=None)
    p.add_argument("--max-rounds", type=int, default=None)
    p.add_argument("--temperature", type=float, default=None)
    p.add_argument("--monitor-id", type=int, default=None)
    p.add_argument("--enable-thinking", type=str, default=None,
                   help="启用思考模式: true/false")
    p.add_argument("--trust-env-proxy", type=str, default=None,
                   help="信任环境代理: true/false")
    p.add_argument("--debug", action="store_true", help="启用调试日志")
    return p


def main() -> None:
    # DPI awareness must be set before any Windows GUI API calls
    setup_dpi_awareness()

    parser = build_parser()
    args = parser.parse_args()
    logger = setup_logging(args.debug)

    try:
        config = load_config(args)
    except Exception as ex:
        print(f"配置错误: {ex}", file=sys.stderr)
        sys.exit(2)

    task = args.task
    if not task:
        try:
            task = input("请输入任务: ").strip()
        except KeyboardInterrupt:
            print("\n已取消")
            sys.exit(130)

    if not task:
        print("任务不能为空", file=sys.stderr)
        sys.exit(2)

    try:
        result = run_agent_loop(task=task, config=config, logger=logger, debug=args.debug)
    except KeyboardInterrupt:
        print("\n用户中断")
        sys.exit(130)
    except Exception as ex:
        print(f"运行失败: {ex}", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'━' * 40}")
    print(f"  {'✅' if result.stop_reason == 'model_done_signal' else '⏹️'}  {result.final_answer}")
    print(f"  📊 共 {result.rounds} 轮 | 📸 截图 {result.screenshots_taken} 次 | 停止: {result.stop_reason}")
    print(f"{'━' * 40}")


if __name__ == "__main__":
    main()
