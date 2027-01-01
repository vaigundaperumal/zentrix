const el=id=>document.getElementById(id)
const params=new URLSearchParams(location.search)
let register=params.has('register')
const old=localStorage.getItem('z.key')
let current
async function api(action,body){
 const response=await fetch('/api/account/'+action,body?{method:'POST',headers:{'Content-Type':'application/json',...(current?{'X-Zentrix-Owner':current}:{})},body:JSON.stringify(body)}:{})
 if(response.status===404&&location.port==='8766'){
  location.replace('http://127.0.0.1:8768/account.html'+location.search+location.hash)
  throw Error('Opening the updated account service…')
 }
 const result=await response.json()
 if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Check your details and try again.')
 return result
}
const handle=fn=>async e=>{
 e?.preventDefault()
 el('notice').textContent=''
 try{await fn()}catch(error){el('notice').textContent=error.message==="Failed to fetch"?"Cannot reach Zentrix. Open http://127.0.0.1:8768/account.html after starting the website.":error.message}
}
function draw(){
 el('auth').hidden=false
 el('title').textContent=el('enter').textContent=register?'Create account':'Sign in'
 el('intro').textContent=register?'Create your Zentrix research workspace.':'Continue to your Zentrix workspace.'
 el('question').textContent=register?'Already have an account?':'New to Zentrix?'
 el('toggle').textContent=register?'Sign in':'Create account'
 el('notice').textContent=''
 el('rules').hidden=el('length').hidden=!register
 el('username').placeholder=register?'Choose a username':'Enter your username'
 el('password').placeholder=register?'Create a password':'Enter your password'
 mask(true)
 el('password').autocomplete=register?'new-password':'current-password'
 el('importLabel').hidden=!register||!old
}
function mask(hidden){
 el('password').type=hidden?'password':'text'
 el('reveal').setAttribute('aria-label',hidden?'Show password':'Hide password')
}
el('reveal').onclick=()=>mask(el('password').type==='text')
el('toggle').onclick=()=>{register=!register;draw()}
el('auth').onsubmit=handle(async()=>{
 const importOld=register&&old&&el('legacy').checked
 await api(register?'register':'login',{username:el('username').value,password:el('password').value,...(importOld?{legacy:old}:{})})
 if(importOld)localStorage.removeItem('z.key')
 if(params.has('client')){
   await profile()
   el('client').focus()
   return
 }
 const dest=new URL(params.get('next')||'/strategy.html',location.origin)
 if(dest.origin!==location.origin||dest.pathname!='/strategy.html')return location.replace('/strategy.html')
 dest.hash=location.hash||'#manual'
 location.replace(dest.href)
})
async function profile(){
 const u=await api('me')
 current=u.id
 el('profile').hidden=false
 el('auth').hidden=true
 el('title').textContent=u.username
 el('identity').textContent='Workspace · '+u.id.slice(-8)
 el('devices').replaceChildren()
 for(const d of u.devices){
  const div=document.createElement('div'),button=document.createElement('button')
  div.textContent=(({claude:'Claude Desktop',gemini:'Gemini CLI',deepseek:'DeepSeek / Cline',chatgpt:'ChatGPT',vscode:'VS Code',cursor:'Cursor',codex:'Codex'})[d.client]||'MCP client')+' · '+d.id.slice(-6)+' · expires '+new Date(d.expires).toLocaleDateString()
  button.textContent='Disconnect'
  button.onclick=handle(async()=>{await api('revoke/'+d.id,{});await profile()})
  div.append(button);el('devices').append(div)
 }
}
el('pair').onsubmit=handle(async()=>{await api('pair',{code:el('code').value});el('code').value='';await profile();el('notice').textContent='Client connected.'})
el('logout').onclick=handle(async()=>{await api('logout',{});sessionStorage.removeItem('z.idea');location.replace('/account.html')})
profile().then(()=>{if(params.has('client'))el('client').focus()}).catch(draw)
