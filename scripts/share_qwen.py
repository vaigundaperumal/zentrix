"""Run on the Windows PC with Tailscale, Python 3.10+ and Ollama. Ctrl+C stops sharing."""
import json, secrets, subprocess, http.client, threading, ipaddress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "qwen3:8b"
key = secrets.token_urlsafe(32)
busy = threading.Lock()

def query(path, data=None):
    conn = http.client.HTTPConnection('127.0.0.1',11434,timeout=85)
    try:
        conn.request('GET' if data is None else 'POST',path,data,{'Content-Type':'application/json'})
        response=conn.getresponse()
        if response.status!=200: raise ValueError()
        return json.loads(response.read())
    finally:
        conn.close()

class Bridge(BaseHTTPRequestHandler):
    timeout=95
    def log_message(self,*args): pass
    def do_POST(self):
        if self.path!='/api/chat' or self.headers.get('Origin') or not secrets.compare_digest(
            self.headers.get('Authorization','').encode(),('Bearer '+key).encode()):
            return self.send_error(403)
        if not busy.acquire(False): return self.send_error(429)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=32768:return self.send_error(413)
            payload=json.loads(self.rfile.read(length))
            if payload['model']!=MODEL or payload.get('stream'):return self.send_error(400)
            messages=[{'role':m['role'],'content':m['content']} for m in payload['messages']]
            if [m['role'] for m in messages]!=['system','user'] or not all(isinstance(m['content'],str) for m in messages):
                return self.send_error(400)
            body=dict(model=MODEL,messages=messages,stream=False,think=False,
                      format=payload['format'],keep_alive='1m',
                      options=dict(num_ctx=4096,num_predict=512,temperature=0,seed=42))
            result=json.dumps(query('/api/chat',json.dumps(body))).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(result)))
            self.end_headers()
            self.wfile.write(result)
        except Exception:
            self.send_error(502,'Check Ollama and the selected model')
        finally:
            busy.release()

if __name__=='__main__':
    if MODEL not in [m['name'] for m in query('/api/tags')['models']]:
        raise SystemExit('Run ollama pull qwen3:8b first.')
    addr=subprocess.check_output(['tailscale','ip','-4'],text=True).strip()
    if ipaddress.ip_address(addr) not in ipaddress.ip_network('100.64.0.0/10'):
        raise SystemExit('Check Tailscale sign-in')
    with ThreadingHTTPServer((addr,11435),Bridge) as server:
        print('Share these two lines privately with the Zentrix user only. Ctrl+C stops sharing.')
        print('ZENTRIX_QWEN_IP='+addr)
        print('ZENTRIX_QWEN_TOKEN='+key)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
