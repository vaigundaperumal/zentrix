"""Windows MCP launcher. Run from the project venv."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=Path(__file__).resolve()
PROFILES=("claude","gemini","deepseek","chatgpt","cursor","vscode","codex")


def configuration(client):
    entry=dict(command=sys.executable,args=[str(SCRIPT),"serve",client])
    if client=="vscode":
        return {"servers":{"zentrix":{"type":"stdio",**entry}}}
    if client=="gemini":
        entry["trust"]=False
    if client=="deepseek":
        entry.update(disabled=False,autoApprove=[])
    return {"mcpServers":{"zentrix":entry}}


def install(client):
    if client=="codex":
        subprocess.run(["codex","mcp","add","zentrix","--",sys.executable,str(SCRIPT),"serve","codex"],check=True)
        return
    files={"gemini":ROOT/".gemini/settings.json","vscode":ROOT/".vscode/mcp.json",
           "cursor":ROOT/".cursor/mcp.json",
           "deepseek":Path(os.environ["APPDATA"])/"Code/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json"}
    path=files[client]
    if client=="deepseek" and not path.parent.exists():
        sys.exit("Open Cline in VS Code once, then retry. Use 'config deepseek' for manual setup.")
    doc=json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    key,entries=next(iter(configuration(client).items()))
    servers=doc.setdefault(key,{})
    if "zentrix" in servers and servers["zentrix"]!=entries["zentrix"]:
        sys.exit(f"Existing Zentrix configuration differs. Review {path} before replacing it.")
    servers.update(entries)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".zentrix.tmp")
    temp.write_text(json.dumps(doc,indent=2)+"\n",encoding="utf8")
    temp.replace(path)
    print(path)


def tunnel():
    import getpass
    import re
    exe=shutil.which("tunnel-client")
    if not exe:
        sys.exit("Install the OpenAI tunnel-client from https://github.com/openai/tunnel-client/releases/latest and add it to PATH.")
    if input("Only use an unshared personal tunnel. Anyone using it can access the paired account. Type PERSONAL to continue: ")!="PERSONAL":
        sys.exit("Cancelled")
    env=os.environ.copy()
    if not env.get("CONTROL_PLANE_API_KEY"):
        env["CONTROL_PLANE_API_KEY"]=getpass.getpass("OpenAI tunnel key (hidden): ")
    profile=["--profile","zentrix"]
    tid=input("Tunnel ID (leave empty to reuse existing zentrix profile): ").strip()
    if tid:
        if not re.fullmatch(r"tunnel_[A-Za-z0-9_-]+",tid):
            sys.exit("Invalid tunnel ID")
        cmd=subprocess.list2cmdline([sys.executable,str(SCRIPT),"serve","chatgpt"])
        subprocess.run([exe,"init","--sample","sample_mcp_stdio_local",*profile,"--tunnel-id",tid,"--mcp-command",cmd],env=env,check=True)
    subprocess.run([exe,"doctor",*profile],env=env,check=True)
    subprocess.run([exe,"run",*profile],env=env,check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["serve","config","install","tunnel"])
    parser.add_argument("client",choices=PROFILES)
    args=parser.parse_args()
    if args.action=="serve":
        os.environ.pop("CONTROL_PLANE_API_KEY",None)
        os.environ["ZENTRIX_MCP_CLIENT"]=args.client
        os.chdir(ROOT)
        sys.path.insert(0,str(ROOT))
        from ai.mcp.desktop import desktop
        desktop.run(transport="stdio")
    elif args.action=="config":
        print(json.dumps(configuration(args.client),indent=2))
    elif args.action=="tunnel" and args.client=="chatgpt":
        tunnel()
    elif args.action=="install" and args.client not in ("chatgpt","claude"):
        install(args.client)
    else:
        parser.error("Use tunnel chatgpt or config claude")
