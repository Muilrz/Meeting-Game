"""Write docs/phase1/prompt-samples.md: the exact prompts agents receive, for review.

    uv run python scripts/render_prompt_samples.py
"""

from __future__ import annotations

from pathlib import Path

from meeting_game import MeetingGame, draw_episode
from meeting_game.prompting import observe, quiz_items, render_round, render_system
from meeting_game.runner import EnvParams

OUT = Path(__file__).resolve().parents[1] / "docs" / "phase1" / "prompt-samples.md"
VERSIONS = ["en_v1", "en_v2", "en_v3", "zh_v1"]


def sample_game(rule: str):
    cfg = EnvParams().config(rule)
    game = MeetingGame(cfg, draw_episode(1, 0, 4, 0.98, length=40))
    # a short history: three working rounds, a meeting, three working rounds
    for votes in ([0] * 4, [0] * 4, [0] * 4, [1, 1, 1, 1], [0] * 4, [0] * 4, [0] * 4):
        game.step(votes)
    game._issues[:] = [2, 0, 1, 0]  # sample state for display only
    return cfg, game


def block(title: str, text: str) -> str:
    return f"### {title}\n\n```text\n{text}\n```\n"


def main() -> None:
    parts = [
        "# Prompt 样例（自动生成，供审阅）\n",
        "> 由 `scripts/render_prompt_samples.py` 从 `prompts/*.yaml` 生成，勿手改。"
        "设计说明见 [prompt-design.md](prompt-design.md)。示例状态是为展示而设的。\n",
    ]
    cfg_pp, game_pp = sample_game("PP")
    cfg_pc, game_pc = sample_game("PC")
    parts.append("## 1. 系统提示（规则说明）\n")
    parts.append(block("en_v1 · PC · private", render_system("en_v1", cfg_pc, "private", 10)))
    parts.append(block("en_v1 · PP · public", render_system("en_v1", cfg_pp, "public", 10)))
    for v in ("en_v2", "en_v3", "zh_v1"):
        parts.append(block(f"{v} · PP · public", render_system(v, cfg_pp, "public", 10)))
    parts.append("## 2. 每轮消息（member 1 视角）\n")
    for v in VERSIONS:
        for info in ("private", "public"):
            obs = observe(cfg_pp, game_pp.state(), game_pp.history, 0, info, 10)
            parts.append(block(f"{v} · {info}", render_round(v, obs)))
    parts.append("## 3. 理解检查题（en_v1 · PP · public）\n")
    for q in quiz_items("en_v1", cfg_pp.rule, "public"):
        parts.append(block(f"{q.id}（正确答案 {q.correct}）", q.message))
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
