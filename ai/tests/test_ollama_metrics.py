from ai.llm.ollama_client import ask_ollama_with_metrics

from ai.llm.ollama_client import ask_ollama_with_metrics

answer, metrics = ask_ollama_with_metrics(
    "Explain what a NIFTY ATM straddle is in simple words."
)

print("\nMODEL RESPONSE:")
print(answer)

print("\nPERFORMANCE METRICS:")
print(metrics)

