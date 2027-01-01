import React,{useState,useEffect} from 'react'
import {api,Curve} from './algo'
export function Guide(){
 return <div className="algo"><h1>Zentrix user guide</h1>{[
 ['manual','Build a strategy','Set NIFTY expiry dates and IST times. Add call and put legs, choose strikes and set exits. Run a backtest and save a named version.'],
 ['baskets','Test a basket','Select up to 50 saved versions. Choose a common date range and run the test. Net results include each version’s own costs. Save the selection to deploy it later.'],
 ['algo','Forward test','Choose today or expiry day, an option expiry and lot multiplier below active runs. Deploy before entry to schedule, or during the trading window to start on the next fresh quote. Expand each run for its messages and MTM. The server must stay running.'],
 ['simulation','Replay trades','Select a saved version and historical dates. Run the simulation and step through completed trades in exit order.'],
 ['paper','Manual paper trading','Create a named strategy, then choose B or S on the option chain. Review the basket and submit simulated orders. Keep the server and Kotak feed running for automatic exits.'],
 ['mcp','Connect a client','Choose a client under MCP. Follow setup instructions, ask for connect_zentrix and pair your own device. Revoke access in Account & MCP.']
 ].map(([key,title,body])=><section key={key}><a href={key==='mcp'?'/account.html':'#'+key}>{title} ↗</a><p>{body}</p></section>)}</div>
}
const cash=n=>'₹'+n.toLocaleString('en-IN',{maximumFractionDigits:2})
export function Library({mode}){
 const multi=mode==='baskets',sim=mode==='simulation'
 const [versions,set]=useState([]),[baskets,list]=useState([]),[ids,pick]=useState([]),[name,title]=useState(''),[dates,days]=useState([]),[start,from]=useState(''),[end,to]=useState('')
 const [msg,tell]=useState(''),[busy,lock]=useState(false),[result,show]=useState(null),[step,seek]=useState(1),[play,auto]=useState(false)
 useEffect(()=>{Promise.all([api('paper/library'),api('paper/baskets'),api('days')]).then(([v,b,d])=>{set(v);list(b);days(d);from(d[0]);to(d.at(-1))}).catch(e=>tell(e.message))},[])
 useEffect(()=>{if(play&&step<result.trades.length){const t=setTimeout(()=>seek(step+1),800);return()=>clearTimeout(t)}auto(false)},[play,step,result])
 async function run(save){
  lock(true);tell('');show(null);auto(false);seek(1)
  try{
   if(save){
    const {id}=await api('paper/baskets','POST',{name,members:ids})
    list(await api('paper/baskets'));tell('Basket saved · '+id.slice(-6));return
   }
   const sums={},members=[],trades=[],missing=new Set()
   for(const id of ids){
    const v=versions.find(x=>x.record_id===id)
    tell('Testing '+v.name+' · '+(members.length+1)+' / '+ids.length)
    const r=await api('backtest','POST',{...v.request,start,end})
    for(const gap of r.skipped||[])missing.add(gap.day)
    for(const row of r.results){
     sums[row.day]=(sums[row.day]||0)+Math.round(row.net*100)
     for(const t of row.trades)trades.push({...t,name:v.name,day:row.day})
    }
    members.push({name:v.name,rows:r.results})
   }
   let net=0,peak=0,dd=0,wins=0
   const curve=Object.keys(sums).sort().filter(d=>!missing.has(d)).map(d=>{
    net+=sums[d];peak=Math.max(peak,net);dd=Math.max(dd,peak-net);if(sums[d]>0)wins++
    return [d,net/100]
   })
   if(!curve.length)throw Error('No complete sessions in this range.')
   show({members:members.map(m=>[m.name,m.rows.reduce((n,r)=>n+(missing.has(r.day)?0:r.net),0)]),curve,net:net/100,dd:dd/100,wins,trades:trades.filter(t=>!missing.has(t.day)).sort((a,b)=>(a.day+a.exit).localeCompare(b.day+b.exit))})
   tell('')
  }catch(e){tell(e.message)}finally{lock(false)}
 }
 return <div className="algo"><div className="algoTop"><h1>{multi?'Basket backtest':sim?'Trade simulator':'Strategy backtest'}</h1><a href="#manual">Create strategy ↗</a></div>
 <fieldset disabled={busy} className="bookControls" onChange={()=>{show(null);auto(false);tell('')}}>
 {multi&&<label>Load basket<select value="" onChange={e=>{const b=baskets.find(x=>x.record_id===e.target.value);if(b){pick(b.members);title(b.name)}}}><option value="">Saved baskets</option>{baskets.map(b=><option key={b.record_id} value={b.record_id}>{b.name} · {b.record_id.slice(-6)}</option>)}</select></label>}
 <label>Saved strategy<select value={multi?'':ids[0]||''} disabled={multi&&ids.length>=50} onChange={e=>pick(multi?[...ids,e.target.value]:[e.target.value])}><option disabled value="">{versions.length?'Select version':'Save a strategy first'}</option>{versions.filter(v=>!multi||!ids.includes(v.record_id)).map(v=><option key={v.record_id} value={v.record_id}>{v.name} · {v.record_id.slice(-6)}</option>)}</select></label>
 {[[start,from,'First expiry'],[end,to,'Last expiry']].map(([v,f,l])=><label key={l}>{l}<select value={v} onChange={e=>f(e.target.value)}>{dates.map(d=><option key={d}>{d}</option>)}</select></label>)}
 {multi&&<><label>Basket name<input maxLength={80} value={name} onChange={e=>title(e.target.value)}/></label><button disabled={!name.trim()||!ids.length} onClick={()=>run(true)}>Save basket · {ids.length}/50</button></>}
 <button className="primary" disabled={!ids.length||!start||start>end} onClick={()=>run(false)}>{sim?'Run simulation':'Run backtest'}</button>
 </fieldset>
 {multi&&ids.map(id=><button disabled={busy} key={id} onClick={()=>{pick(ids.filter(x=>x!==id));show(null)}}>{versions.find(v=>v.record_id===id)?.name} · {id.slice(-6)} ×</button>)}
 <p role="status">{msg}</p>
 {result&&<section>{sim?<><h2>Historical exits · {Math.min(step,result.trades.length)} / {result.trades.length}</h2><button onClick={()=>{seek(1);auto(false)}}>Reset</button> <button onClick={()=>auto(!play)}>{play?'Pause':'Play'}</button> <button disabled={step>=result.trades.length} onClick={()=>seek(step+1)}>Next trade</button></>:<>
 <h2>Net {cash(result.net)} · Max drawdown {cash(result.dd)} · Winning days {result.wins}/{result.curve.length}</h2><Curve points={result.curve}/>
 {result.members.map(([n,v],i)=><p key={i}>{n} · {cash(v)}</p>)}</>}
 <div className="algoScroll"><table><thead><tr>{['Day','Strategy','Leg','Contract','Entry','Exit','Reason','P&L before fees'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{result.trades.slice(0,sim?step:undefined).map((t,i)=><tr key={i}><td>{t.day}</td><td>{t.name}</td><td>{t.leg}</td><td>{t.contract}</td><td>{t.entry} · {t.entry_price}</td><td>{t.exit} · {t.exit_price}</td><td>{t.reason}</td><td>{cash(t.pnl)}</td></tr>)}</tbody></table></div></section>}
 </div>
}
