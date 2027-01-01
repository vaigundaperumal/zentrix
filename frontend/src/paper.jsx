import React,{useEffect,useState} from 'react'
import {manual,migrate} from './manual'
import {pnl} from './paper-engine.mjs'
const money=x=>x==null?'—':x.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})
const contract=p=>p.side+' '+p.strike+(p.type==='call'?' CE':' PE')+' × '+p.lots
const group=p=>p.strategy||'Legacy positions'
const tone=n=>n<0?'negative':n>0?'positive':''
import {Graph} from './payoff'
export function Paper({draft,book,snap,running,chain,dashboard}){
 const [orders,set]=useState([]),[names,save]=useState([]),[busy,lock]=useState(false),[ready,loaded]=useState(false),[issue,warn]=useState('')
 const revision=React.useRef(-1)
 function apply(b){
  if(b.revision<revision.current)return
  revision.current=b.revision;set(b.orders);save(b.names);loaded(true);warn('')
 }
 const [filter,select]=useState(''),[creating,create]=useState(false),[error,fail]=useState('')
 const [ticket,show]=useState(null),[basket,stage]=useState([]),[limit,mode]=useState(false)
 const groups=[...new Set([...names,...orders.map(group)])]
 const overview=dashboard&&!filter&&!creating&&!ticket
 const active=running&&!document.hidden&&Math.abs(Date.now()-Date.parse(snap.received))<5000
 const price=p=>snap.rows.find(r=>r.strike===p.strike)?.[p.type]?.price
 async function change(body){
  lock(true)
  try{apply(await manual(book,body));fail('');return true}
  catch(e){fail(e.message);return false}
  finally{lock(false)}
 }
 useEffect(()=>{
  let closed=false,timer
  async function refresh(){
   try{const state=await manual(book);if(!closed)apply(state)}
   catch(e){if(!closed)warn(e.message)}
   if(!closed)timer=setTimeout(refresh,1000)
  }
  migrate().catch(e=>fail(e.message)).finally(refresh)
  return()=>{closed=true;clearTimeout(timer)}
 },[book])
 useEffect(()=>{
  if(!draft)return
  show(draft);mode(false)
  if(!filter&&!groups.length)create(true)
  document.querySelector('.paper')?.scrollIntoView({block:'nearest'})
 },[draft])
 async function add(e){
  e.preventDefault()
  const name=e.target.elements.titleInput.value.trim()
  if(!name||groups.some(g=>g.toLowerCase()===name.toLowerCase()))return fail('Enter a unique strategy name.')
  if(await change({action:'create',name})){select(name);create(false)}
 }
 function queue(e){
  e.preventDefault()
  const values=Object.fromEntries([...new FormData(e.target)].map(([k,v])=>[k,Number(v)]))
  const units=values.lots*snap.lotSize*snap.multiplier
  if(!filter||!units||!Number.isFinite(units))return fail('Select a strategy and check lot size.')
  const leg={...ticket,...values,units,strategy:filter,id:crypto.randomUUID()}
  stage(old=>[...old,leg]);fail('')
 }
 async function send(){
  if(!active||!running||Math.abs(Date.now()-Date.parse(snap.received))>=5000||basket.some(p=>!(price(p)>0)||p.strategy!==filter))return fail('Waiting for current quotes for every leg.')
  if(await change({action:'submit',legs:basket})){stage([]);show(null)}
 }
 const mark=p=>p.closed?p.exit:active&&price(p)>0?price(p):null
 const sum=list=>list.filter(p=>p.entry!=null).reduce((n,p)=>n==null||mark(p)==null?null:n+pnl(p,mark(p)),0)
 const shown=orders.filter(p=>!filter||group(p)===filter)
 const legs=[...shown.filter(p=>p.entry!=null&&!p.closed),...basket.map(p=>({...p,entry:p.limit||price(p)}))]
 return <div className="paper">
 <div className="row"><h2>Paper trading</h2><select aria-label="Strategy filter" value={filter} disabled={!!basket.length} onChange={e=>select(e.target.value)}><option value="">All strategies</option>{groups.map(g=><option key={g}>{g}</option>)}</select>
 <button className="primary right" disabled={busy||!ready||!!basket.length} onClick={()=>create(true)}>＋ New strategy</button></div>
 {creating&&<form className="row" onSubmit={add}><input autoFocus required maxLength={60} placeholder="Strategy name" name="titleInput"/><button>Create strategy</button><button type="button" onClick={()=>{create(false);if(!filter)show(null)}}>Cancel</button></form>}
 <p>{snap.expiry} · {ready?'Saved to your account':'Loading account…'} · Server checks submitted orders during trading hours, even with this tab closed. Paper fills before fees.</p>
 {issue&&<p role="alert">{issue}</p>}{error&&<p role="alert">{error}</p>}
 <div className={overview?'overview':'paperSplit'}>{!overview&&chain}<section>
 <div className="row"><h2>Positions</h2><strong className={'right '+tone(sum(shown))}>MTM ₹{money(sum(shown))}</strong></div>
 {!filter&&<p>{groups.length?'Select a strategy to add orders.':'Name your first strategy to start.'} {!overview&&'Hover over CE or PE prices for Buy and Sell.'}</p>}
 {ticket&&filter&&<form className="ticket" key={ticket.strike+ticket.side+ticket.type} onSubmit={queue}>
 <strong>{ticket.side} {ticket.strike} {ticket.type==='call'?'CE':'PE'} · ₹{money(price(ticket))}</strong>
 <div className="grid"><label>Order<select value={limit?'Limit':'Market'} onChange={e=>mode(e.target.value==='Limit')}><option>Market</option><option>Limit</option></select></label>
 {Object.entries({lots:'Lots',...(limit?{limit:'Limit ₹'}:{}),sl:'SL points',target:'Target points',trail:'Trailing SL points'}).map(([k,v])=><label key={k}>{v}<input name={k} type="number" required={['lots','limit'].includes(k)} min={k==='lots'?1:0.01} step={k==='lots'?1:0.01} max={k==='lots'?1000:10000000} defaultValue={k==='lots'?1:undefined} placeholder="Off"/></label>)}</div>
 <button disabled={busy} className="primary">Add to basket</button> <button type="button" onClick={()=>show(null)}>Cancel</button></form>}
 {!!basket.length&&<div className="ticket">{basket.map(p=><p key={p.id}>{contract(p)} · {p.limit?'Limit ₹'+p.limit:'Market ₹'+money(price(p))} · SL {p.sl||'—'} / Target {p.target||'—'} / Trail {p.trail||'—'} <button disabled={busy} onClick={()=>stage(basket.filter(t=>t!==p))}>Remove</button></p>)}
 <button className="primary" disabled={!active||busy||!ready||!!issue} onClick={send}>Submit paper basket ({basket.length})</button></div>}
 {groups.filter(g=>!filter||filter===g).map(g=>{
 const list=shown.filter(p=>group(p)===g)
 return <div className="ticket" key={g}><div className="row"><button onClick={()=>select(g)}>{g}</button><small>{list.filter(p=>!p.closed&&p.entry!=null).length} open · {list.filter(p=>!p.closed&&p.entry==null).length} pending</small><strong className={'right '+tone(sum(list))}>₹{money(sum(list))}</strong></div>
 {!list.length?<p>No positions yet.</p>:<div className="scroll"><table><thead><tr>{['Contract','Entry','LTP / exit','P&L ₹','Action','SL / Target / Trail','Time IST'].map(v=><th key={v}>{v}</th>)}</tr></thead>
 <tbody>{list.map(p=><tr key={p.id}><td>{contract(p)}</td><td>{p.entry==null?'Limit '+p.limit:money(p.entry)}</td><td>{money(mark(p))}</td><td>{money(pnl(p,mark(p)))}</td>
 <td>{p.closed?p.reason||'Closed':p.entry==null?<button disabled={busy} onClick={()=>change({action:'cancel',id:p.id})}>Cancel limit</button>:<button disabled={busy||!mark(p)} onClick={()=>change({action:'exit',id:p.id})}>Exit paper</button>}</td><td>{p.sl||'—'} / {p.target||'—'} / {p.trail||'—'}</td><td>{(p.closed||p.opened||p.placed).slice(11,19)}</td></tr>)}</tbody></table></div>}</div>
 })}
 {legs.every(p=>p.entry>0)&&<Graph legs={legs} snap={snap}/>}
 </section></div></div>
}
