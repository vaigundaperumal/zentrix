import {Library,Guide} from './library'
import {migrate} from './manual'
import {Algo} from './algo'
import React,{useState,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {createPortal} from 'react-dom'
import {Market} from './market'
import {Brand} from './brand'
import {Plug,SlidersHorizontal,Sparkles,Layers,History,Folder,Activity,Play,ChartSpline,Table2} from 'lucide-react'
const pages=[
 ['manual','Manual','Manual Builder',SlidersHorizontal],
 ['agent','Draft','Zentrix AI Agent',Sparkles],
 ['combinations','Combinations','Combinations',Layers],
 ['analytics','Market','Option Analytics',ChartSpline],
 ['chain','Chain','Option Chain',Table2],
 ['paper','Paper','Paper Trading',SlidersHorizontal],
 ['algo','Algo','Forward Test',Activity],
 ['versions','Versions','My strategies',Folder],
 ['history','History','Run history',History],
 ['activity','Activity','Tool activity',Activity],
 ['strategies','Algo','Strategy backtest',SlidersHorizontal],['baskets','Algo','Basket backtest',Layers],
 ['simulation','Algo','Simulator',Play],['guide','Algo','Documentation & user guide',Folder]]
function Menu(){
 const [user,profile]=useState('Profile'),[open,set]=useState(false),[active,select]=useState('')
 useEffect(()=>{
  function route(){
   if(location.hash==='#results')return
   const [key,name,label]=pages.find(p=>location.hash==='#'+p[0])||pages[location.search.includes('draft')?1:0]
   set(false);select(key)
   document.body.dataset.view=name
   document.title='Zentrix AI | '+label
   document.getElementById('locationTitle').textContent=label
   window.openWorkspacePanel(name)
   window.scrollTo(0,0)
  }
  if(!document.querySelector('meta[name="guest-demo"]'))migrate().catch(e=>window.alert(e.message))
  route()
  window.addEventListener('hashchange',route)
  fetch('/api/account/me').then(r=>r.json()).then(d=>{if(d.username)profile(d.username)}).catch(()=>{})
  document.addEventListener('pointerdown',e=>{if(!e.target.closest('#workspaceNav'))set(false)})
  document.addEventListener('keydown',e=>{if(e.key==='Escape')set(false)})
 },[])
 return <>{['strategies','baskets','simulation','guide'].includes(active)&&createPortal(active==='guide'?<Guide/>:<Library key={active} mode={active}/>,document.getElementById('market'))}{active==='algo'&&createPortal(<Algo/>,document.getElementById('market'))}{['analytics','chain','paper'].includes(active)&&createPortal(<Market paper={active==='paper'} chain={active==='chain'}/>,document.getElementById('market'))}<Brand/>
 {[[ 'Backtesting',[pages[10],pages[11],...pages.slice(0,3)]],['Algo Trade',[pages[6]]],['Option Analytics',[pages[5],pages[4],pages[3],pages[12]]],['MCP',[]],[user,[...pages.slice(7,10),pages[13]]]].map(([title,links],i)=>{
 const current=links.some(([key])=>active===key)

 return <div className="navGroup" key={i} onPointerEnter={e=>{if(e.pointerType==="mouse")set(i+1)}} onMouseLeave={()=>set(false)} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))set(false)}}>
 <button className={current?'here':''} aria-expanded={open===i+1} onClick={e=>set(open===i+1&&e.nativeEvent.pointerType!=="mouse"?false:i+1)}>{i===4&&<b>{user[0].toUpperCase()}</b>}{title} &#8964;</button>
 {open===i+1&&<div>{links.map(([key,,label,Icon])=><a key={key} className={active===key?'here':''} href={'#'+key} onClick={()=>set(false)}><Icon size={16}/>{label}</a>)}{i===1&&<span className="soon">Live Trade · Coming soon</span>}{i===3&&Object.entries({claude:'Claude Desktop',chatgpt:'ChatGPT',gemini:'Gemini CLI',deepseek:'DeepSeek via Cline',cursor:'Cursor',codex:'Codex CLI',vscode:'VS Code'}).map(([id,title])=><a key={id} href={'/account.html?client='+id+'#client'}>{title}</a>)}{i===4&&<a href="/account.html"><Plug size={16}/>Account &amp; MCP</a>}</div>}</div>
 })}</>
}
createRoot(document.getElementById('workspaceNav')).render(<Menu/>)
createRoot(document.getElementById('wave')).render(<svg viewBox="0 0 720 150" fill="currentColor" aria-hidden="true">{Array.from({length:1700},(_,i)=>{
 const x=i%100,y=i/100|0
 return <circle key={i} cx={x*7+10} cy={75+Math.sin(x*.096+y*.124)*39+(y-8)*3} r="1.6" opacity={Math.sin(x*.0314)*.74}/>
})}</svg>)
