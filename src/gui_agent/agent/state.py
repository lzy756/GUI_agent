from dataclasses import dataclass


@dataclass
class AgentState:
    rounds: int = 0
    screenshots_taken: int = 0
    done: bool = False
    stop_reason: str = ""
    final_answer: str = ""
