import React,{useEffect,useState,useRef} from 'react'
import {Activity,CalendarDays,ArrowUpRight,Plus,Radio,ChevronDown} from 'lucide-react'
import './algo.css'

const fmt=v=>v==null?'—':Number(v).toLocaleString('en-IN',{maximumFractionDigits:2,minimumFractionDigits:2})
const cash=v=>v==null?'—':'₹'+fmt(v)
const tone=v=>v>0?'gain':v<0?'loss':''
const isActive=r=>['Running','Scheduled'].includes(r.status)
export async function api(path,method='GET',body){
 const r=await fetch('/api/'+path,{method,body:JSON.stringify(body),cache:'no-store',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId,'X-Zentrix-Market':'read'}})
 if(r.status===401){location.reload();throw Error('Sign in again')}
 const data=await r.json()
 if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'Unable to load this workspace.')
 return data
}
function Orders({run,closed}){
 const positions=closed?run.trades:run.positions
 if(!positions.length)return <p>{run.status==='Scheduled'?'Waiting for the scheduled session.':'No fills yet.'}</p>
 return <div className="algoScroll"><table><thead><tr>{['Leg','Contract','Side','Qty','Entry','Fill','Initial SL','Trail / BE','Target','LTP / Exit','Exit time','Reason','P&L'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>
 {positions.map((p,i)=><tr key={i}><td>{p.leg}</td><td>{p.contract}</td><td>{p.side}</td><td>{p.units}</td><td>{p.entry}</td><td>{fmt(p.entry_price)}</td><td>{p.stop??"—"}</td><td>{fmt(p.trail)}</td><td>{p.target??"—"}</td><td>{fmt(p.exit_price??p.last)}</td><td>{p.exit||'—'}</td><td>{p.reason||'Open'}</td><td className={tone(p.pnl)}>{cash(p.pnl)}</td></tr>)}
 </tbody></table></div>
}
function Rules({version,factor}){
 if(!version.request?.portfolio)return <p>Saved rules unavailable</p>
 const {portfolio:p,settings}=version.request
 return <div className="algoRules">{p.items.filter(i=>i.enabled).map(item=>{
  const s=p.strategies.find(x=>x.id===item.strategy_id)
  return <div key={s.id}><strong>{s.id} · {s.entry} – {s.exit} IST</strong><p>{s.legs.map(l=>l.side.toUpperCase()+' '+l.option+' × '+l.lots*item.multiplier*factor).join('   /   ')}{s.lazy?.length?' · '+s.lazy?.length+' lazy':''}</p></div>
 })}
 <span>65 units / lot · {settings?.slippage_pct??0}% slippage</span>
 <details><summary>All saved rules</summary><pre>{JSON.stringify(p,null,2)}</pre></details></div>
}
export function Algo(){
 const [baskets,setBaskets]=useState([]),[page,turn]=useState(0),[query,search]=useState('')
 const [factor,multiply]=useState(1)
 const refreshed=useRef(0)
 const [runs,setRuns]=useState([]),[versions,setVersions]=useState([]),[selected,select]=useState(sessionStorage.getItem('algo.version')||'')
 const [when,schedule]=useState('today')
 const [expiry,choose]=useState(''),[snap,update]=useState(null),[feed,feedError]=useState(''),[error,fail]=useState(''),[busy,lock]=useState(false),[filter,tab]=useState('Active'),[ready,setReady]=useState(false),[issue,problem]=useState(''),[clock,tick]=useState(Date.now())
 const library=[...baskets,...versions].sort((a,b)=>Number(b.record_id===selected)-Number(a.record_id===selected)).filter(v=>v.name.toLowerCase().includes(query.toLowerCase()))
 const pages=Math.max(1,Math.ceil(library.length/8))
 const active=runs.filter(isActive),shown=filter==='Active'?active:runs.filter(r=>!isActive(r))
 const stale=!snap||!!feed||clock-Date.parse(snap.received)>5000
 const marked=active.filter(x=>x.status==='Running')
 const total=marked.some(x=>x.mtm==null||clock-Date.parse(x.received)>5000||x.error)||issue?null:marked.reduce((n,x)=>n+x.mtm,0)
 useEffect(()=>{
  let alive=true
  sessionStorage.removeItem('algo.version')
  api('paper/baskets').then(setBaskets).catch(e=>fail(e.message))
  api('paper/library').then(v=>{if(alive){setVersions(v);setReady(true)}}).catch(e=>fail(e.message))
  function monitor(path,onData,onError){
   let timer
   async function load(){
    const start=performance.now()
    try{const d=await api(path);if(alive&&(path!=='paper/desk'||start>=refreshed.current)){onData(d);onError('')}}
    catch(e){if(alive)onError(e.message)}
    if(alive)timer=setTimeout(load,Math.max(40,1000-performance.now()+start))
   }
   load()
   return ()=>clearTimeout(timer)
  }
  const desk=monitor('paper/desk',d=>setRuns(d.runs),problem)
  const quotes=monitor('market',d=>{update(d);choose(old=>d.expiries.includes(old)?old:d.expiry)},feedError)
  const interval=setInterval(()=>tick(Date.now()),1000)
  return ()=>{alive=false;desk();quotes();clearInterval(interval)}
 },[])
 async function action(path,label){
  if(!window.confirm(label))return
  lock(true);fail('')
  try{await api('paper/'+path,'POST');refreshed.current=performance.now();setRuns((await api('paper/desk')).runs);tab(path.startsWith('stop')?'History':'Active')}
  catch(e){fail(e.message)}
  finally{lock(false)}
 }
 return <div className="algo">
 <div className="algoTop"><div><h1>Forward Test <small>Paper</small></h1><p>NIFTY · Intraday · IST</p></div><a href="#manual"><Plus size={16}/> Build strategy</a></div>
 <div className="algoTape">
 <div><span><Radio size={15}/> Kotak · 1s</span><b className={stale?'loss':'gain'}>{stale?'Waiting for feed':snap.received.slice(11,19)+' IST'}</b></div>
 <div><span>NIFTY spot</span><b>{stale?'—':fmt(snap.spot)}</b></div>
 <div><span>Scheduled</span><b>{active.length-marked.length}</b></div>
 <div><span>Open legs</span><b>{marked.reduce((n,r)=>n+r.positions.length,0)}</b></div>
 <div><span>Running MTM</span><b className={tone(total)}>{cash(total)}</b></div>
 </div>
 {[error,issue,feed].filter(Boolean).map((msg,i)=><p role="alert" key={i}>{msg}</p>)}
 <div className="algoGrid deskRuns">
 <section className="runBook"><h2>Running MTM · {active.length} / 3 free slots used</h2>{marked.length?<Curve points={combined(marked)}/>:active.length>0&&<p>Waiting for the scheduled session. MTM begins with the first eligible quote.</p>}<div className="algoTabs">{['Active','History'].map(x=><button key={x} aria-pressed={filter===x} onClick={()=>tab(x)}>{x} · {x==='Active'?active.length:runs.length-active.length}</button>)}</div>
 {!shown.length&&<div className="emptyBook"><Activity size={30}/><h2>{filter==='Active'?'No active deployments':'No past deployments'}</h2><p>{filter==='Active'?'Select a saved version and an expiry to schedule your first paper run.':'Stopped and completed sessions will appear here.'}</p></div>}
 {shown.map(r=>{
 const old=r.status==='Running'&&(!r.received||clock-Date.parse(r.received)>5000||issue)
 return <article key={r.record_id}>
 <div className="algoTop"><div><strong><button onClick={e=>{const d=e.currentTarget.closest("article").querySelector("details");d.open=!d.open}}>{r.name}</button> · {r.multiplier||1}×</strong> <small>{r.status}</small><p>{r.status==="Scheduled"?"Scheduled for ":"Session "}{r.session||r.expiry} · {r.start} – {r.end} IST · Option expiry {r.expiry} · {r.version.slice(-6)}</p></div>
 <b className={tone(r.mtm)}>MTM {old?'Stale':cash(r.mtm)}</b></div>
 {(r.error||old)&&<p role="alert">{r.error||'Last recorded prices only. Waiting for quotes.'}</p>}
 <p>Realized {cash(r.realized)} · {r.positions.length} open · {r.waiting} pending {r.received?' · '+r.received.slice(11,19)+' IST':''}</p>
 <Run run={r}/>
 {isActive(r)&&<button disabled={busy} onClick={()=>action('stop/'+r.record_id,'Cancel pending entries and close any open paper legs?')}>{r.positions.length?'Square off & stop':'Cancel deployment'}</button>}
 </article>
 })}
 </section></div>
 <section><div className="algoTop"><h2>Available strategies and baskets</h2><a href="#baskets">Create basket ↗</a></div>
 <div className="bookControls"><label>Search<input type="search" value={query} onChange={e=>{search(e.target.value);turn(0)}}/></label>
 <label>Trade on<select value={when} onChange={e=>schedule(e.target.value)}><option value="today">Today (IST)</option><option value="expiry">Expiry day</option></select></label>
 <label>Option expiry<select value={expiry} onChange={e=>choose(e.target.value)}>{snap?.expiries.map(d=><option key={d}>{d}</option>)}</select></label>
 <label>Lot multiplier<select value={factor} onChange={e=>multiply(+e.target.value)}>{Array.from({length:100},(_,i)=><option key={i} value={i+1}>{i+1}×</option>)}</select></label></div>
 {!library.length&&<p>{ready?'No matches. Save a strategy or basket to deploy.':'Loading…'}</p>}
 {library.slice(page*8,page*8+8).map(v=><div className="algoTop avail" key={v.record_id}><details><summary>{v.name} <small>{v.members?'Basket · '+v.members.length:'Strategy'}</small> · {v.record_id.slice(-6)}</summary>
 {(v.members||[v.record_id]).map(id=>{const item=versions.find(x=>x.record_id===id);return item&&<div key={id}><p>{item.name}</p><Rules version={item} factor={factor}/></div>})}</details>
 <button className="primary" disabled={busy||active.length>=3||!expiry||stale} onClick={()=>action('deploy/'+v.record_id+'?expiry='+expiry+'&multiplier='+factor+'&today='+(when==='today')+'&basket='+!!v.members,'Deploy '+v.name+' × '+factor+(when==='today'?' today':' on expiry day')+' using the '+expiry+' expiry? Starts immediately inside the entry window. Paper only.')}>Deploy on paper ↗</button></div>)}
 <div className="algoTop"><button disabled={!page} onClick={()=>turn(page-1)}>Previous</button>{page+1} / {pages}<button disabled={page+1>=pages} onClick={()=>turn(page+1)}>Next</button></div></section>
 <p>Paper fills use the first observed quote of each minute. MTM uses the latest received prices, including simulated fill slippage and excluding fees. Receipt times are local. No broker orders.</p>
 </div>
}

function combined(runs){
 if(runs.some(r=>r.error||r.mtm==null))return []
 const marks=runs.map(r=>new Map(r.curve||[])),last=marks.map(()=>0)
 return [...new Set(marks.flatMap(m=>[...m.keys()]))].sort().map(t=>[t,marks.reduce((n,m,i)=>n+(last[i]=m.get(t)??last[i]),0)])
}
export function Curve({points=[]}){
 const [cursor,set]=useState(null)
 if(!points.length)return <p>Waiting for MTM observations</p>
 const vals=points.map(x=>x[1]),lo=Math.min(0,...vals),hi=Math.max(0,...vals),y=v=>10+100*(hi-v)/(hi-lo||1)
 const idx=Math.min(points.length-1,cursor??points.length-1),x=i=>800*i/Math.max(1,points.length-1)
 return <div className="mtmPlot"><span>{points[idx][0]} · {cash(points[idx][1])}</span><svg viewBox="0 0 800 120" preserveAspectRatio="none" onMouseLeave={()=>set(null)} onMouseMove={e=>{const box=e.currentTarget.getBoundingClientRect();set(Math.max(0,Math.round((e.clientX-box.left)/box.width*(points.length-1))))}}>
 <path stroke="var(--line)" d={'M0 '+y(0)+'H800'} strokeDasharray="4 4"/>
 <polyline fill="none" stroke="var(--accent)" strokeWidth="2" points={points.map(([,v],i)=>x(i)+','+y(v)).join(' ')}/>
 <circle cx={x(idx)} cy={y(vals[idx])} r="4" fill="var(--ink)"/></svg></div>
}
function Run({run:r}){
 return <details className="runDetails"><summary><ChevronDown size={15}/>{r.children?'Basket members':'Positions and messages'} · {r.name} · {cash(r.mtm)}</summary>
 <Curve points={r.curve}/>
 {r.children?r.children.map(c=><Run key={c.version} run={c}/>):<><h3>Open legs</h3><Orders run={r}/><h3>Closed legs</h3><Orders run={r} closed/></>}
 <h3>Messages · IST</h3><div className="logWindow">{r.error&&<p role="alert">{r.error}</p>}{[...(r.events||[]),r.status+' · '+r.waiting+' pending'].reverse().map((v,i)=><p key={i}>{v}</p>)}</div></details>
}
