import React,{useState} from 'react'
import {payoff} from './paper-engine.mjs'
import {risk} from './risk.mjs'
const fmt=n=>n==null?'—':n===Infinity?'Unlimited':n.toLocaleString('en-IN',{maximumFractionDigits:2})
export function Graph({legs,snap}){
 const [hover,point]=useState(null),[hours,delay]=useState(0),[shift,bump]=useState(0)
 if(!legs.length)return null
 const {roots,points}=payoff(legs),r=risk(legs,snap,roots)
 const start=Math.min(points[0][0],snap.spot*.99),end=Math.max(points.at(-1)[0],snap.spot*1.01)
 const x=v=>12+476*(v-start)/(end-start)
 const spots=[...new Set([...legs.map(p=>p.strike),...roots,...Array.from({length:121},(_,i)=>start+(end-start)*i/120)])].sort((a,b)=>a-b)
 const model=v=>r.model?.(v,+hours,+shift)
 const vals=spots.flatMap(v=>[r.expiry(v),model(v)??0])
 const lo=Math.min(0,...vals),hi=Math.max(0,...vals),y=v=>158-140*(v-lo)/(hi-lo||1)
 const base=y(0),line=fn=>spots.map(v=>x(v)+','+y(fn(v))).join(' ')
 const at=hover==null?snap.spot:start+hover*(end-start)
 return <div className="pay"><strong>Payoff analysis</strong>
 <div className="riskGrid">{[['Max profit ₹',r.max],['Max loss ₹',r.loss],['Model POP %',r.pop],['Reference IV %',snap.refIV],['Net delta',r.delta],['Theta ₹/day',r.theta],['Vega ₹/vol pt',r.vega]].map(([l,v])=><div key={l}><small>{l}</small><b>{fmt(v)}</b></div>)}</div>
 <p>Break-even · {roots.map(fmt).join(' / ')||'—'}</p>
 <div className="row"><label>Hours ahead<select value={hours} onChange={e=>delay(e.target.value)}>{[0,1,4,12,24].map(n=><option key={n}>{n}</option>)}</select></label>
 <label>IV shift (pts)<select value={shift} onChange={e=>bump(e.target.value)}>{[-5,-2,0,2,5].map(n=><option key={n}>{n}</option>)}</select></label></div>
 <p>Spot {fmt(at)} · Expiry ₹{fmt(r.expiry(at))} · <strong style={{color:'#529aff'}}>Model ₹{fmt(model(at))}</strong></p>
 <svg viewBox="0 0 500 188" role="img" aria-label="Expiry and model P&L by spot" onPointerLeave={()=>point(null)} onPointerMove={e=>{const b=e.currentTarget.getBoundingClientRect();point(Math.min(1,Math.max(0,((e.clientX-b.left)*500/b.width-12)/476)))}}>
 <defs><linearGradient id="profit" x1="0" x2="0" y1="0" y2="188" gradientUnits="userSpaceOnUse"><stop offset={base/188} stopColor="var(--up)"/><stop offset={base/188} stopColor="var(--down)"/></linearGradient></defs>
 <path d={'M0 '+base+'H500'} stroke="var(--muted)" strokeDasharray="4 5"/>
 <polyline points={line(r.expiry)} stroke="url(#profit)" strokeWidth="3" fill="none"/>
 {r.model&&<polyline points={line(model)} stroke="#529aff" strokeWidth="2" fill="none"/>}
 {roots.map(v=><circle key={v} cx={x(v)} cy={base} r="3" fill="var(--ink)"/>)}
 <path d={'M'+x(at)+' 5V164'} stroke="var(--muted)" strokeDasharray="3 3"/>
 <circle cx={x(at)} cy={y(r.expiry(at))} r="4" fill="var(--ink)"/>
 {r.model&&<circle cx={x(at)} cy={y(model(at))} r="4" fill="#529aff"/>}
 <text x="12" y="183">{fmt(start)}</text><text x="488" textAnchor="end" y="183">{fmt(end)}</text></svg>
 <div className="scroll"><table><thead><tr>{['Contract','OI','IV %','Delta','Theta','Vega'].map(a=><th key={a}>{a}</th>)}</tr></thead><tbody>{r.data.map(p=><tr key={p.id}><td>{p.strike} {p.d===1?'CE':'PE'}</td>{['oi','iv','delta','theta','vega'].map(k=><td key={k}>{fmt(p.q?.[k])}</td>)}</tr>)}</tbody></table></div>
 <small>Gross open legs + basket. Excludes fees, stops and pending orders. Blue uses forward pricing at constant basis and zero discount, capped at expiry. POP uses the reference IV and a lognormal expiry distribution. Estimates only. Missing IV or expired quotes show —. Assumed expiry {snap.market==='MCX'?'23:30':'15:30'} IST.</small></div>
}
