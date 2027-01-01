from ai.evaluation.metrics import calculate_metrics


metrics = calculate_metrics(
    latency_ms=2000,
    input_tokens=150,
    output_tokens=100,
)

print(metrics)
