from dataclasses import dataclass


@dataclass
class LLMMetrics:
    latency_ms: float
    input_tokens: int
    output_tokens: int
    tokens_per_second: float
    success: bool
    error: str | None = None


def calculate_metrics(
    latency_ms: float,
    input_tokens: int,
    output_tokens: int,
    success: bool = True,
    error: str | None = None,
) -> LLMMetrics:

    # Avoid division by zero
    tokens_per_second = 0.0

    if latency_ms > 0:
        tokens_per_second = output_tokens / (latency_ms / 1000)

    return LLMMetrics(
        latency_ms=round(latency_ms, 2),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        tokens_per_second=round(tokens_per_second, 2),
        success=success,
        error=error,
    )
