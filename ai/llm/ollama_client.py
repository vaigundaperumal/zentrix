import time
import ollama

from ai.evaluation.metrics import calculate_metrics

from ai.config import GENERATION, HOST, MODEL_NAME, OPTIONS

SYSTEM_PROMPT = """
You are an AI assistant for a NIFTY options backtesting platform.

Your responsibilities:
1. Understand NIFTY options trading strategies.
2. Understand option buying and selling.
3. Understand CE and PE contracts.
4. Understand ATM, ITM and OTM strike selection.
5. Understand entry conditions and exit conditions.
6. Understand stop loss, targets and re-entry rules.

Important rules:
1. Never invent unsupported platform features.
2. Ask questions if the user's strategy is ambiguous.
3. Do not calculate actual backtesting results yourself.
4. Be clear and concise.
5. Do not execute live trades.
"""


def ask_ollama_with_metrics(prompt: str):

    start_time = time.perf_counter()

    with GENERATION:
        response = ollama.Client(host=HOST, timeout=120, trust_env=False).chat(
            options=OPTIONS, keep_alive="1m",
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ]
        )

    end_time = time.perf_counter()

    latency_ms = (end_time - start_time) * 1000

    metrics = calculate_metrics(
        latency_ms=latency_ms,
        input_tokens=response.prompt_eval_count or 0,
        output_tokens=response.eval_count or 0,
    )

    return response.message.content, metrics


def ask_ollama(prompt: str) -> str:
    answer, _ = ask_ollama_with_metrics(prompt)
    return answer


