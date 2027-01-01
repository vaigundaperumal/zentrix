
export const sign=p=>p.side==='Buy'?1:-1
export const pnl=(p,x)=>x==null||p.entry==null?null:sign(p)*(x-p.entry)*p.units
export function advance(p,x,time){
 if(p.closed||!(x>0))return p
 const d=sign(p)
 if(p.entry==null){
  if(p.limit&&d*(x-p.limit)>0)return p
  return {...p,entry:x,best:x,opened:time}
 }
 const move=d*(x-p.entry)
 const reason=p.sl&&move<=-p.sl?'Stop':p.target&&move>=p.target?'Target':p.trail&&d*((p.best??p.entry)-x)>=p.trail?'Trailing stop':null
 if(reason)return {...p,reason,closed:time,exit:x}
 return p.trail&&d*(x-(p.best??p.entry))>0?{...p,best:x}:p
}
export function payoff(legs){
 const value=x=>legs.reduce((n,p)=>n+pnl(p,Math.max(0,(x-p.strike)*(p.type==='call'?1:-1))),0)
 const strikes=[...new Set(legs.map(p=>p.strike))].sort((a,b)=>a-b)
 const last=strikes.at(-1)
 const points=[0,...strikes,last+1],roots=[]
 points.slice(1).forEach((b,i)=>{
  const a=points[i],y=value(a),z=value(b)
  if(y===0)roots.push(a)
  if(y!==z){
   const root=a-y*(b-a)/(z-y)
   if(root>a&&(root<b||a===last))roots.push(root)
  }
 })
 const pad=Math.max(50,...legs.map(p=>p.entry))*1.4
 const start=Math.max(0,Math.min(...strikes,...roots)-pad),end=Math.max(last,...roots)+pad
 return {roots,points:[start,...strikes,end].map(x=>[x,value(x)])}
}
