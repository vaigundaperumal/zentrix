import {enrich} from './risk.mjs'
import {Paper} from './paper'
import React,{useEffect,useState} from 'react'
const guest=!!document.querySelector('meta[name="guest-demo"]')
const symbols={NSE:['NIFTY','BANKNIFTY','FINNIFTY','MIDCPNIFTY','NIFTYNXT50'],BSE:['SENSEX','BANKEX'],MCX:['CRUDEOIL','GOLD','SILVER','NATURALGAS','COPPER','MCXBULLDEX','MCXENRGDEX','MCXMETLDEX']}
const fmt=n=>n==null?'—':n.toLocaleString('en-IN',{maximumFractionDigits:2})
const total=r=>r?.call?.price!=null&&r?.put?.price!=null?+(r.call.price+r.put.price).toFixed(4):null
const at=(snap,k)=>snap?.rows.find(r=>r.strike===k)
function Notifications({snap,row,running}){
 const [limit,setLimit]=useState(5),[enabled,toggle]=useState(false)
 const [events,setEvents]=useState([])
 const anchor=React.useRef(null)
 const valid=enabled&&running&&+limit>0&&row?.call?.price>0&&row?.put?.price>0
 useEffect(()=>{
  const price=total(row),time=Date.parse(snap.received)
  const old=anchor.current
  if(!valid||!Number.isFinite(time)){anchor.current=null;return}
  const day=snap.received.slice(0,10)
  if(!old||day!==old.day||time-old.time>20000||time<old.time){
   anchor.current={day,time,price}
   return
  }
  old.time=time
  const change=100*(price-old.price)/old.price
  if(Math.abs(change)>=+limit){
   const message=snap.received.slice(11,19)+' IST · '+row.strike+' · '+(change>0?'Spike +':'Decline ')+change.toFixed(2)+'% · '+fmt(old.price)+' → '+fmt(price)
   setEvents(list=>[message,...list].slice(0,5))
   old.price=price
  }
 },[snap,valid,limit])
 return <div style={{borderTop:'1px solid var(--line)',marginTop:16,paddingTop:12}}>
 <div className="quoteBar"><strong>Notifications</strong>
 <label>Spike / decline % <input type="number" min=".01" step=".01" style={{width:82}} value={limit} onChange={e=>{anchor.current=null;setLimit(e.target.value)}}/></label>
 <button disabled={!enabled&&!(+limit>0)} onClick={()=>toggle(!enabled)}>{enabled?'Disable alerts':'Enable alerts'}</button></div>
 <small>{enabled?(valid?'Watching '+row.strike:'Waiting for fresh quotes'):'Off'} · From the first quote or last alert. Resets on strike changes or feed gaps. Only while viewing analytics.</small>
 <div role="status">{events.map((event,i)=><p key={i}>{event}</p>)}</div></div>
}
function Plot({values,rolling}){
 const [index,set]=useState(null)
 const points=values.map(r=>rolling?r.rolling:r.fixed)
 const valid=points.filter(x=>x!=null)
 if(!valid.length)return <p>Waiting for a quoted call and put at the selected strike.</p>
 const min=Math.min(...valid),max=Math.max(...valid),pad=Math.max(0.5,(max-min)*.12)
 const y=v=>240-210*(v-min+pad)/(max-min+2*pad)
 const x=i=>16+i*660/Math.max(1,points.length-1)
 const j=Math.min(index??points.length-1,points.length-1)
 return <div><div className="quoteBar">{values[j].time} IST · Strike {rolling?values[j].atm:values[j].strike} · <b>{fmt(points[j])}</b></div>
 <svg viewBox="0 0 760 280" aria-label="Straddle premium by snapshot time" role="img" onPointerLeave={()=>set(null)} onPointerMove={e=>{
 const b=e.currentTarget.getBoundingClientRect()
 set(Math.max(0,Math.round(((e.clientX-b.left)*760/b.width-16)/660*(points.length-1))))
 }}>
 {[0,1,2,3,4].map(i=><g key={i}><path d={'M16 '+(30+52.5*i)+'H676'} stroke="var(--line)" strokeDasharray="4 5"/><text x="688" y={35+52.5*i}>{fmt(max+pad-i*(max-min+2*pad)/4)}</text></g>)}
 <path d={points.map((v,i)=>v==null?'':(points[i-1]==null?'M':'L')+x(i)+' '+y(v)).join(' ')} stroke="var(--accent)" strokeWidth="2.4" fill="none"/>
 {points.map((v,i)=>v!=null&&(i===j||rolling&&values[i-1]?.atm!==values[i].atm)?<circle key={i} cx={x(i)} cy={y(v)} r="4" fill="var(--accent)"/>:null)}
 <text x="16" y="270">{values[0].time}</text><text x="676" y="270" textAnchor="end">{values.at(-1).time}</text></svg>
 <small>One observation per minute while open · {rolling?'Dots mark minimum-premium strike changes':'Fixed strike'} · Hover for premium</small></div>
}
export function Market({chain,paper}){
 const [m,market]=useState('NSE'),[s,symbol]=useState('NIFTY'),[exp,expiry]=useState('')
 const [snap,update]=useState(null),[error,fail]=useState(''),[running,poll]=useState(true)
 const [k,strike]=useState(null),[rolling,roll]=useState(true),[values,series]=useState([])
 const [cols,columns]=useState(['oi','change','total'])
 const factors={oi:'OI',change:'Change OI',iv:'IV %',delta:'Delta',theta:'Theta',vega:'Vega',total:'CE + PE'}
 const fields=Object.keys(factors).filter(x=>x!=='total'&&cols.includes(x))
 const [draft,setDraft]=useState(null)
 useEffect(()=>{if(!paper&&!chain)setDraft(null)},[paper,chain])
 function priceCell(r,type){
  const price=r[type]?.price
  return <td className={"quickPrice "+(r[type]?.move>0?"rise":r[type]?.move<0?"fall":"")}>{fmt(price)}
   {!guest&&price>0&&<span>{['Buy','Sell'].map(side=><button key={side} disabled={!running||!!error}
    aria-label={side+' '+r.strike+' '+(type==='call'?'CE':'PE')+' on paper'}
    onClick={()=>{setDraft({side,type,strike:r.strike});if(!chain&&!paper)location.hash='paper'}}>{side[0]}</button>)}</span>}
  </td>
 }
 const [nonce,retry]=useState(0)
 function reset(){roll(true);setDraft(null);update(null);series([]);strike(null);fail('');poll(true)}
 useEffect(()=>{
  if(!running)return
  const controller=new AbortController()
  let timer
  async function load(){
   if(document.hidden){timer=setTimeout(load,1000);return}
   const started=performance.now()
   try{
    const r=await fetch('/api/market?'+new URLSearchParams({market:m,symbol:s,expiry:exp}),{headers:{'X-Zentrix-Market':'read'},signal:controller.signal})
    const a=await r.json()
    if(!r.ok)throw Error(a.detail||'Feed unavailable')
    if(controller.signal.aborted)return
    update(prev=>enrich(a,prev,m));fail('')
    strike(old=>old??enrich(a,null,m).atm??null)
    timer=setTimeout(load,Math.max(0,1000-(performance.now()-started)))
   }catch(e){if(!controller.signal.aborted){fail(e.message);timer=setTimeout(load,3000)}}
  }
  load()
  return()=>{controller.abort();clearTimeout(timer)}
 },[m,s,exp,running,nonce])
 useEffect(()=>{
  if(!snap)return
  const day=snap.received.slice(0,10),time=snap.received.slice(11,16)
  const point={day,time,expiry:snap.expiry,strike:k,atm:snap.atm,fixed:total(at(snap,k)),rolling:total(at(snap,snap.atm))}
  series(old=>{
   const prev=old.at(-1)
   if(!prev||prev.day!==day||prev.expiry!==snap.expiry||prev.strike!==k)return [point]
   return [...(prev.time===time?old.slice(0,-1):old),point].slice(-1440)
  })
 },[snap,k])
 useEffect(()=>{
  const panel=document.querySelector('.chainPanel'),row=panel?.querySelector('.atm')
  if(row)panel.scrollTop=row.getBoundingClientRect().top-panel.getBoundingClientRect().top+panel.scrollTop-panel.clientHeight/2
 },[snap?.expiry,chain,paper])
 const center=snap?.center??-1
 const visible=center<0?[]:snap.rows.slice(Math.max(0,center-10),center+11)
 const row=at(snap,rolling?snap?.atm:k)
 const choose=value=>{strike(value);roll(false)}
 const chainTable=<section className="chainPanel">
 <details className="fieldPicker"><summary>Columns · {cols.length?cols.map(k=>factors[k]).join(' / '):'Prices only'}</summary>
 <button onClick={()=>columns([])}>Prices only</button> <button onClick={()=>columns(Object.keys(factors))}>All</button>
 {Object.entries(factors).map(([id,label])=><label key={id}><input type="checkbox" checked={cols.includes(id)} onChange={()=>columns(cols.includes(id)?cols.filter(x=>x!==id):[...cols,id])}/>{label}</label>)}</details>
 <table><thead><tr>{[...fields.map(x=>'CE '+factors[x]),'CE','Strike','PE',...fields.slice().reverse().map(x=>'PE '+factors[x]),...(cols.includes('total')?['CE + PE']:[])].map(x=><th key={x}>{x}</th>)}</tr></thead>
 <tbody>{visible.map(r=><tr key={r.strike} className={r.strike===snap.atm?'atm':''}>
 {fields.map(x=><td key={x}>{fmt(r.call?.[x])}</td>)}{priceCell(r,'call')}<td><button onClick={()=>choose(r.strike)}>{r.strike}</button></td>{priceCell(r,'put')}{fields.slice().reverse().map(x=><td key={x}>{fmt(r.put?.[x])}</td>)}{cols.includes('total')&&<td>{fmt(total(r))}</td>}</tr>)}</tbody></table></section>
 return <div className="marketDesk">
 <style>{`
 .chainPanel .quickPrice{min-width:76px}
 .quickPrice span{display:flex;justify-content:center;gap:3px}
 .chainPanel .quickPrice button{padding:3px 7px;color:#06281c;background:#85efc6;font-size:12px;font-weight:700}
 .chainPanel .quickPrice button+button{background:#ffaba6;color:#45120e}
 @media(hover:hover) and (pointer:fine){
 .quickPrice{position:relative}
 .quickPrice span{position:absolute;inset:0;align-items:center;opacity:0;pointer-events:none}
 .chainPanel tr:hover .quickPrice span,.quickPrice:focus-within span{opacity:1;pointer-events:auto}
 }`}</style>
 <div className="quoteBar">
 <select aria-label="Exchange" value={m} onChange={e=>{market(e.target.value);symbol(symbols[e.target.value][0]);expiry('');reset()}}>{Object.keys(symbols).map(x=><option key={x}>{x}</option>)}</select>
 <select aria-label="Underlying" value={s} onChange={e=>{symbol(e.target.value);expiry('');reset()}}>{symbols[m].map(x=><option key={x}>{x}</option>)}</select>
 <select aria-label="Expiry" value={exp||snap?.expiry||''} onChange={e=>{expiry(e.target.value);reset()}}>{snap?.expiries.map(x=><option key={x}>{x}</option>)}</select>
 <button onClick={()=>{poll(!running);retry(nonce+1)}}>{running?'Pause feed':error?'Retry':'Resume feed'}</button>
 <small>Kotak · {running?(error?'Retrying':'1s polling'):'Paused'} · {snap?'Received '+snap.received.slice(11,19)+' IST':'No snapshot'}</small></div>
 {error&&<p role="alert">{error} {snap?'Last snapshot shown.':''}</p>}
 {!snap&&!error&&running&&<p>Requesting the option chain…</p>}
 {snap&&<>
 <div className="ticker">{[[m==='MCX'?'Reference':'Spot',snap.spot],['Min straddle strike',snap.atm],['Synthetic future',snap.f],['Strike',row?.strike],['CE',row?.call?.price],['PE',row?.put?.price],['Straddle',total(row)]].map(([label,val])=><div key={label}><small>{label}</small><b>{fmt(val)}</b></div>)}</div>
 <small>Snapshot receipt time only. Prices may be stale outside market hours. A dash means unavailable.</small>
 {!snap.atm&&<p>No valid near-spot pair. Rolling series unavailable.</p>}
 {guest&&(chain||paper)&&<><p>Guest demo · Read-only Kotak quotes</p>{chainTable}</>}
 { !guest&&(chain||paper)&&<Paper dashboard={paper} chain={chainTable} draft={draft} key={s+snap.expiry} book={'zentrix.paper.'+window.workspaceId+'.'+m+'.'+s+'.'+snap.expiry} snap={snap} running={running&&!error} />}
 <div className={chain||paper?'':'splitQuotes'}>
 {!chain&&!paper&&<section><div className="quoteBar"><button className={!rolling?'primary':''} onClick={()=>roll(false)}>Straddle</button><button className={rolling?'primary':''} disabled={!snap.atm} onClick={()=>roll(true)}>Rolling min straddle</button>
 <select aria-label="Fixed strike" value={k??''} onChange={e=>choose(+e.target.value)}>{snap.rows.map(r=><option key={r.strike}>{r.strike}</option>)}</select></div><Plot values={values} rolling={rolling}/>
 <Notifications key={[s,snap.expiry,rolling,row?.strike].join('/')} snap={snap} row={row} running={running&&!error}/></section>}
 {!paper&&!chain&&chainTable}
 </div></>}
 </div>
}
