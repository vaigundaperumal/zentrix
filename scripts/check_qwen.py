"""Verify the configured private model with a synthetic message only."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ai.agents.local_model import Rewrite, model_client
client,model=model_client()
if model!='qwen3:8b':
    sys.exit('Set both ZENTRIX_QWEN_IP and ZENTRIX_QWEN_TOKEN in the project .env first.')
try:
    result=client.chat(model=model,format=Rewrite.model_json_schema(),messages=[
        dict(role='system',content='Return a suggestion field containing just OK.'),
        dict(role='user',content='Connection test')])
    Rewrite.model_validate_json(result.message.content,strict=True)
    print('Qwen3 8B responded with valid structured JSON.')
except Exception:
    sys.exit('Connection failed. Check Tailscale, sharing, the current token, firewall and Ollama.')
