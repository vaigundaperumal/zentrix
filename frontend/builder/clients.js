(()=>{
 const choices={
  claude:['Claude Desktop','Your existing local Claude connector uses its original pairing. To configure a new installation, merge the JSON printed by this command into Claude Desktop’s MCP settings.','config claude'],
  gemini:['Gemini CLI','The project includes Gemini CLI settings. Start Gemini from the project root and check /mcp. Sign in to Google when prompted.','npx.cmd @google/gemini-cli'],
  chatgpt:['ChatGPT','Use a private OpenAI tunnel with access restricted to you. Install tunnel-client and create a tunnel in OpenAI Platform. Run this command and keep it open. Add a custom MCP server in ChatGPT and select that tunnel. Never share the tunnel or app.','tunnel chatgpt'],
  deepseek:['DeepSeek via Cline','Install and open Cline in VS Code, choose DeepSeek as provider, then run this command and reload Cline. Enter your API key only in Cline. Provider fees may apply.','install deepseek'],
  vscode:['VS Code','Open this project and use MCP: List Servers to start zentrix. To regenerate the project settings run the command below.','install vscode'],
  cursor:['Cursor','Open this project in Cursor and enable zentrix in MCP settings. To regenerate the settings run the command below.','install cursor'],
  codex:['Codex CLI','Run this command to register Zentrix in your Codex settings, then start a new session.','install codex']
 }
 const byId=id=>document.getElementById(id)
 const menu=byId('client')
 for(const [key,[title]] of Object.entries(choices))menu.add(new Option(title,key))
 const preferred=new URLSearchParams(location.search).get('client')
 if(Object.hasOwn(choices,preferred))menu.value=preferred
 function drawSetup(){
  const [,info,command]=choices[menu.value]
  byId('setup').textContent=info+' Run commands in the Zentrix project terminal.'
  byId('snippet').textContent=command.startsWith('npx')?command:'.\\.venv\\Scripts\\python.exe scripts\\zentrix_mcp.py '+command
  byId('copySetup').textContent='Copy setup command'
 }
 menu.onchange=drawSetup
 byId('copySetup').onclick=async()=>{
  try{await navigator.clipboard.writeText(byId('snippet').textContent);byId('copySetup').textContent='Copied'}
  catch{byId('copySetup').textContent='Select and copy the command above'}
 }
 drawSetup()
})()
