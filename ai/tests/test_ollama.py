from ai.llm.ollama_client import ask_ollama


prompt = """
I want to sell NIFTY ATM CE and PE at 9:30 AM.
Both legs should have an individual 30% stop loss.
Explain what you understood.
"""

response = ask_ollama(prompt)

print("\nAI ASSISTANT RESPONSE:")
print(response)
