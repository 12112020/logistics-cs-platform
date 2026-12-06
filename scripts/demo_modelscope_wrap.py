# -*- coding: utf-8 -*-
"""
魔搭 / 兼容 OpenAI 的「包一层」能自由调什么？

结论先说：
- 包一层 → 你能自由调 temperature、max_tokens（生成长度）、top_p 等
- 「业务步数」（分流→检索→润色→建卡）不是模型自带的，要自己写流程（你们已有 LangGraph）
- 魔搭有的是「推理 API（兼容 OpenAI）」，有的是「自己 download 权重本地跑」——不是只 pip 一下就万能

用法（任选一种）：
1) 魔搭兼容接口 / 其它 OpenAI 兼容网关（推荐先试这个）：
   set MODELSCOPE_API_KEY=你的key
   set MODELSCOPE_BASE_URL=https://api-inference.modelscope.cn/v1
   set MODELSCOPE_MODEL=Qwen/Qwen2.5-7B-Instruct
   python scripts/demo_modelscope_wrap.py

2) 本地 Ollama（也是同一套封装）：
   set MODELSCOPE_BASE_URL=http://127.0.0.1:11434/v1
   set MODELSCOPE_API_KEY=ollama
   set MODELSCOPE_MODEL=qwen2.5:7b
   python scripts/demo_modelscope_wrap.py
"""

from __future__ import annotations

import os
import sys


def make_client():
    """一层薄封装：换 base_url / model 就能切魔搭、Ollama、DeepSeek。"""
    try:
        from openai import OpenAI
    except ImportError:
        print("请先: pip install openai")
        sys.exit(1)

    api_key = (os.getenv("MODELSCOPE_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or "EMPTY").strip()
    base_url = (
        os.getenv("MODELSCOPE_BASE_URL")
        or os.getenv("DEEPSEEK_BASE_URL")
        or "https://api-inference.modelscope.cn/v1"
    ).strip()
    model = (
        os.getenv("MODELSCOPE_MODEL")
        or os.getenv("DEEPSEEK_MODEL")
        or "Qwen/Qwen2.5-7B-Instruct"
    ).strip()

    client = OpenAI(api_key=api_key, base_url=base_url)
    return client, model, base_url


def chat(
    client,
    model: str,
    user_text: str,
    *,
    # —— 这些才是「包一层就能自由调」的旋钮 ——
    temperature: float = 0.5,
    max_tokens: int = 256,  # 可当成生成「长度步数」上限
    top_p: float = 0.9,
    system: str = "你是物流客服话术润色助手。只改说法，不改业务对错，不承诺必赔。",
) -> str:
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_text},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        top_p=top_p,
    )
    return (resp.choices[0].message.content or "").strip()


def demo_business_steps_are_yours(draft: str) -> list[str]:
    """
    「业务步数」示意：这不是魔搭模型自带的，是你自己编排的。
    对应你们项目：rule_route → RAG → compose → polish →（可选）建卡。
    """
    steps = []
    steps.append("① 规则分流：判断 handbook / ticket / both（rule_router）")
    steps.append("② 手册检索：有命中才给依据（RAG，低分不硬套）")
    steps.append(f"③ 草稿：{draft[:40]}…")
    steps.append("④ 模型润色：只调说法（下面才调用魔搭/Ollama）")
    steps.append("⑤ 禁词校验：扫必赔等红线（scrub）")
    steps.append("⑥ 按需建卡：ticket/both 才写需求卡（不是模型决定）")
    return steps


def main() -> None:
    client, model, base_url = make_client()
    print("=== 薄封装信息 ===")
    print(f"base_url = {base_url}")
    print(f"model    = {model}")
    print()

    draft = "纸箱破了，请您先拍15秒拆箱视频和运单，我们登记后转同事核实，不承诺必赔。"
    print("=== 业务步数（要自己写，包模型解决不了）===")
    for line in demo_business_steps_are_yours(draft):
        print(line)
    print()

    prompt = f"请把下面客服草稿润色得口语一点，不要增加必赔承诺：\n{draft}"

    print("=== 同一模型，自由调「生成旋钮」对比 ===")
    try:
        short = chat(client, model, prompt, temperature=0.2, max_tokens=80)
        long = chat(client, model, prompt, temperature=0.7, max_tokens=220)
    except Exception as e:
        print("调用失败（没 Key / 没起服务 / 模型名不对都正常）：", type(e).__name__, e)
        print()
        print("你仍可看懂边界：")
        print("- 包一层 → 自由调 temperature / max_tokens / top_p")
        print("- 业务步数 → 仍要 rule_router + RAG + LangGraph + 禁词")
        return

    print("\n[短输出 max_tokens=80, temp=0.2]")
    print(short)
    print("\n[长输出 max_tokens=220, temp=0.7]")
    print(long)
    print()
    print("看出来了：旋钮能自由拧；但「先分流再检索再润色」不是拧旋钮出来的。")


if __name__ == "__main__":
    main()
