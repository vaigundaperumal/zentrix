// Reverse the builder's flat draft. The caller must verify a canonical round trip.
function toDraft(req){
 const p=req.portfolio, s=p.strategies[0], b=s.basket, settings=req.settings
 const d={start:req.start,end:req.end,slippage:settings.slippage_pct,brokerage:settings.brokerage,
  paths:settings.paths,entry:s.entry,exit:s.exit,square:s.square_off,be:s.breakeven,
  cut:s.no_reentry_after,monitor:s.stop_monitoring_after,loss:b.stop?.value,profit:b.target?.value,
  mtmMode:b.profit_lock?(b.trail?'both':'lock'):(b.trail?'trail':'off'),
  trigger:b.profit_lock?.trigger_inr,locked:b.profit_lock?.lock_inr,
  every:b.trail?.every_inr,raise:b.trail?.move_stop_inr,legs:[],lazy:[],next:1}
 for(const group of ['legs','lazy'])for(const l of s[group]){
  if(!/^[LA][1-9]\d{0,5}$/.test(l.id))throw Error('Invalid builder leg identifier')
  d[group].push(l.id)
  d.next=Math.max(d.next,1+Number(l.id.slice(1)))
  const f=(k,v)=>{d[l.id+'.'+k]=v}, st=l.strike
  for(const k of ['option','side','lots'])f(k,l[k])
  for(const k of ['method','value','low','high','pick'])f(k,st[k])
  f('factor',st.signed_factor)
  f('kind',st.steps<0?'ITM':st.steps>0?'OTM':'ATM')
  f('steps',Math.abs(st.steps||1))
  for(const k of ['stop','target']){
   f(k,l[k]?.unit);f(k+'Val',l[k]?.value)
   const a=l['on_'+k]
   if(a){
    f(k+'Mode',a.mode);f(k+'Wait',a.wait_minutes);f(k+'Ref',a.leg_ids?.[0])
    f(k+'Count',a.count);f(k+'Reverse',a.reverse?'reverse':'same')
   }
  }
  if(l.trail){f('trail',l.trail.unit);f('every',l.trail.every);f('move',l.trail.move_stop)}
  if(l.momentum){
   f('trigger','momentum');f('unit',l.momentum.unit);f('amount',l.momentum.value);f('dir',l.momentum.direction)
  }
  if(l.breakout){
   f('trigger','breakout')
   for(const k of ['until','source','edge'])f(k,l.breakout[k])
  }
 }
 return d
}
if(typeof module!=='undefined')module.exports=toDraft
