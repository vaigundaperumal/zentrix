const prefix=()=> 'zentrix.paper.'+window.workspaceId+'.'
export async function manual(key,body){
 const [market,symbol,expiry]=key.slice(prefix().length).split('.')
 const fields={market,symbol,expiry}
 const r=await fetch('/api/paper/manual'+(body?'':'?'+new URLSearchParams(fields)),{
  method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId},
  body:body?JSON.stringify({...fields,...body}):undefined,cache:'no-store'
 })
 if(!r.ok){
  const d=await r.json().catch(()=>({}))
  throw Error(typeof d.detail==='string'?d.detail:'Paper account unavailable. Check the server and sign in again.')
 }
 return r.json()
}
let pending
export function migrate(){
 if(pending)return pending
 pending=importBooks().finally(()=>{pending=null})
 return pending
}
async function importBooks(){
 const keys=new Set(Object.keys(localStorage).filter(k=>k.startsWith(prefix())).map(k=>k.replace(/\.names$/,'')))
 for(const key of keys){
  if(!/^[A-Z]+\.[A-Z0-9]+\.\d{4}-\d\d-\d\d$/.test(key.slice(prefix().length)))continue
  const marker='pg1.'+key
  if(localStorage.getItem(marker))continue
  try{
   const legacy=JSON.parse(localStorage.getItem(key)||'[]')
   const names=JSON.parse(localStorage.getItem(key+'.names')||'[]')
   await manual(key,{action:'import',legacy,names})
   localStorage.setItem(marker,'ok')
  }catch(e){throw Error('Paper import incomplete for '+key.slice(prefix().length)+'. Local copy retained. '+e.message)}
 }
}
