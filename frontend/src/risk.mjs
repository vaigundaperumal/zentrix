import {sign,pnl} from './paper-engine.mjs'
const pdf=x=>Math.exp(-x*x/2)/Math.sqrt(2*Math.PI)
function cdf(x){
 const t=1/(1+.2316419*Math.abs(x))
 const q=pdf(x)*t*(.31938153+t*(-.356563782+t*(1.781477937+t*(-1.821255978+t*1.330274429))))
 return x<0?q:1-q
}
export function quote(f,k,d,t,v){
 const w=v*Math.sqrt(t)
 if(!(w>0&&f>0))return Math.max(0,d*(f-k))
 const a=Math.log(f/k)/w+w/2
 return d*(f*cdf(d*a)-k*cdf(d*(a-w)))
}
function metrics(f,k,d,t,price){
 if(!(f>0&&t>0&&price>Math.max(0,d*(f-k))&&price<quote(f,k,d,t,10)))return {}
 let lo=0,hi=10
 for(let i=0;i<32;i++){
  const v=(lo+hi)/2
  if(quote(f,k,d,t,v)<price)lo=v
  else hi=v
 }
 const w=hi*Math.sqrt(t),a=Math.log(f/k)/w+w/2
 return {iv:hi*100,delta:d*cdf(d*a),theta:-f*pdf(a)*hi/(730*Math.sqrt(t)),vega:f*pdf(a)*Math.sqrt(t)/100}
}
export function enrich(a,prev,market){
 const center=a.rows.findIndex(r=>r.strike===a.atm)
 const candidates=center<0?[]:a.rows.slice(Math.max(0,center-10),center+11).filter(r=>r.call?.price>0&&r.put?.price>0)
 const cost=r=>Math.round((r.call.price+r.put.price)*1e6)
 const best=candidates.sort((r,s)=>cost(r)-cost(s)||Math.abs(r.strike-a.spot)-Math.abs(s.strike-a.spot))[0]
 const f=best?best.strike+best.call.price-best.put.price:null
 const t=(Date.parse(a.expiry+(market==='MCX'?'T23:30':'T15:30')+':00+05:30')-Date.parse(a.received))/31536000000
 const rows=a.rows.map(r=>{
  const old=prev?.expiry===a.expiry&&prev.rows.find(o=>o.strike===r.strike)
  function leg(type,d){
   const q=r[type],last=old?.[type]?.price
   return q&&{...q,...metrics(f,r.strike,d,t,q.price),move:last>0&&q.price>0?Math.sign(q.price-last):0}
  }
  return {...r,call:leg('call',1),put:leg('put',-1)}
 })
 return {...a,market,rows,center,atm:best?.strike,f,t,refIV:rows.find(r=>r.strike===best?.strike)?.call?.iv}
}
export function risk(legs,snap,roots){
 const {f,t,refIV}=snap
 const data=legs.map(p=>({...p,q:snap.rows.find(r=>r.strike===p.strike)?.[p.type],d:p.type==='call'?1:-1}))
 const expiry=x=>data.reduce((n,p)=>n+pnl(p,Math.max(0,p.d*(x-p.strike))),0)
 const ks=[0,...new Set(data.map(p=>p.strike))].sort((a,b)=>a-b)
 const values=ks.map(expiry),tail=data.reduce((n,p)=>n+(p.d===1?sign(p)*p.units:0),0)
 const max=tail>0?Infinity:Math.max(0,...values),loss=tail<0?Infinity:Math.max(0,...values.map(v=>-v))
 const valid=data.every(p=>p.q?.iv>0)
 const model=valid?(x,hours,shift)=>data.reduce((n,p)=>n+pnl(p,quote(Math.max(0,x+f-snap.spot),p.strike,p.d,Math.max(0,t-hours/8760),Math.max(.0001,(p.q.iv+shift)/100))),0):null
 const sum=k=>valid?data.reduce((n,p)=>n+sign(p)*p.units*p.q[k],0):null
 let pop=null
 if(refIV>0&&t>0){
  const w=refIV/100*Math.sqrt(t),prob=x=>x===0?0:x===Infinity?1:cdf((Math.log(x/f)+w*w/2)/w)
  const cuts=[...new Set([...ks,...roots,Infinity])].sort((a,b)=>a-b)
  pop=0
  for(let i=1;i<cuts.length;i++){
   const a=cuts[i-1],b=cuts[i]
   if(expiry(b===Infinity?a+1:(a+b)/2)>1e-7)pop+=100*(prob(b)-prob(a))
  }
 }
 return {data,max,loss,pop,model,expiry,delta:sum('delta'),theta:sum('theta'),vega:sum('vega')}
}
