import React,{useState,useEffect,useRef} from 'react'

function useScene(ms){
 const ref=useRef(null),[frame,set]=useState(0),[paused]=useState(()=>matchMedia('(prefers-reduced-motion: reduce)').matches)
 useEffect(()=>{
  if(paused)return
  let timer
  const watch=new IntersectionObserver(([entry])=>{
   clearInterval(timer)
   if(entry.isIntersecting)timer=setInterval(()=>set(t=>t+1),ms)
  })
  watch.observe(ref.current)
  return ()=>{watch.disconnect();clearInterval(timer)}
 },[paused,ms])
 return [ref,frame,paused]
}
export function Chat(){
 const [ref,t]=useScene(850),phase=t%16
 const tools=['connect_zentrix','preview_strategy','backtest_preview','open_backtest_report']
 return <div className="terminal" ref={ref}>
 <div className="sceneTitle">Claude Desktop · Demo</div>
 <div className="linkRow">Claude <span>● Connected</span> Zentrix AI</div>
 <div className="question">Test a NIFTY short straddle at 09:20 with a 25% stop on each leg. Exit at 15:15.</div>
 {tools.map((tool,i)=>{
 const elapsed=phase-[0,2,8,11][i]
 return <div className={'callRow '+(elapsed<0?'waiting':'')} key={tool}><code>{tool}</code><span>{elapsed<0?'Queued':elapsed<2?<i className="spinner"/>:'✓'}</span></div>
 })}
 <div className="statusLine">{phase<4?'Checking the strategy…':phase<7?'Review required · 2 legs · 1 lot each':phase<8?'Backtest approved ✓':phase<13?'Replaying expiry days…':'Report ready ↗'}</div>
 </div>
}
const quote=(t,i)=>[149,113,85,63,47][i]+Math.sin(t*.48+i*.25)*3+Math.cos(t*.83)*1.6
export function Chain(){
 const [ref,t]=useScene(700)
 return <div className="terminal" ref={ref}><div className="sceneTitle">NIFTY · Sample data</div>
 <div className="strip"><span>CE OI</span><span>CE ₹</span><span>Strike</span><span>PE ₹</span><span>PE OI</span></div>
 {[0,1,2,3,4].map(i=>{
 const oi=(j,side)=>{
 const n=[26,44,68,82,56][j]+Math.round(Math.sin(t*.3+j)*4)
 return <span style={{background:'linear-gradient(to '+side+',#85efc62b '+n+'%,transparent 0)'}}>{n}k</span>}
 const price=(j,d)=><span style={{color:quote(t*d,j)>quote((t-1)*d,j)?'#85efc6':'#f8a59a'}}>{quote(t*d,j).toFixed(2)}</span>
 return <div className={'strip '+(i===2?'atMoney':'')} key={i}>{oi(i,'left')}{price(i,1)}<b>{24900+50*i}</b>{price(4-i,-1)}{oi(4-i,'right')}</div>
 })}
 <a href="strategy.html#chain" className="statusLine">View option chain ↗</a></div>
}
export function Feed(){
 const [ref,t,paused]=useScene(700),phase=t%32
 const lost=phase>=10&&phase<13,backup=phase>=13&&phase<27
 const n=Math.floor(t/32)*29+Math.min(phase,10)+Math.max(0,phase-13)
 const value=x=>85+4*Math.sin(x*.51)+2*Math.cos(x*1.37)
 const bars=Array.from({length:12},(_,i)=>{
 const x=n-11+i,o=value(x-1),c=value(x)
 return [o,Math.max(o,c)+1.2,Math.min(o,c)-.9,c]
 })
 const y=x=>85-(x-85)*9
 return <section className="blockSection"><div className="shell" ref={ref}>
 <div className="eyebrow">Option analytics / Feed recovery</div><h2>When the feed goes quiet.</h2>
 <div className="terminal feedDemo">
 <div className="sceneTitle">Simulated feed · NIFTY 25000 CE</div>
 <div className="sources">{[['Kotak','kotak',lost?'No signal':backup?'Reconnecting':'Streaming'],['FYERS','fyers',backup?'Streaming':'Standby']].map(([name,file,status],i)=>
 <div key={name} className={status==='Streaming'?'lit':''}><img src={'/'+file+'.ico'} alt=""/><div><small>{i?'Backup':'Primary'}</small><br/><b>{name}</b><small style={{display:'block',color:status==='Streaming'?'#85efc6':'#adbcb7'}}>● {status}</small></div></div>)}</div>
 <svg viewBox="0 0 600 42" className="w-full" aria-hidden="true">{[150,450].map((x,i)=><path key={x} d={'M'+x+' 0 C'+x+' 26 300 10 300 42'} fill="none" stroke={!lost&&Number(backup)===i?'#85efc6':'#364843'} strokeWidth="1.5" strokeDasharray="4 6">{!paused&&!lost&&Number(backup)===i&&<animate attributeName="stroke-dashoffset" from="20" to="0" dur="1s" repeatCount="indefinite"/>}</path>)}</svg>
 <div className="linkRow">{lost?'Feed not received':backup?'Switched to FYERS':phase>=27?'Kotak restored':'Receiving Kotak quotes'}<span>{new Date((34200+n)*1000).toISOString().slice(11,19)} IST</span></div>
 <div className="tape"><svg viewBox="0 0 480 170" role="img" aria-label="Simulated option candles">{[25,65,105,145].map(y=><path key={y} d={'M0 '+y+'H480'} stroke="#293b35" strokeDasharray="3 5"/>)}
 {bars.map(([o,h,l,c],i)=><g key={i} transform={'translate('+(20+i*40)+' 0)'} fill={c>o?'#85efc6':'#f08a79'}><rect x="-1" width="2" y={y(h)} height={y(l)-y(h)}/><rect x="-12" width="24" y={y(Math.max(o,c))} height={Math.max(2,Math.abs(o-c)*9)}/></g>)}</svg>
 <div>{bars.at(-1).map((v,i)=><div className="linkRow" key={i}>{'OHLC'[i]} <b>{v.toFixed(2)}</b></div>)}</div></div>
 </div></div></section>
}
export function Architecture(){
 return <section id="architecture" className="blockSection"><div className="shell">
 <div className="eyebrow">System architecture</div><h2>Inside Zentrix.</h2>
 <div className="terminal map">
 {[
 ['Backtesting','React workspace → FastAPI','Zentrix AI Agent · Manual Builder','Strategy validation → Python engine','DuckDB · Minute candles','Trades · Reports · Combinations'],
 ['MCP','Claude Desktop → Local MCP server','Device pairing · Account access','Strategy preview → Approval','Shared backtest engine','PostgreSQL · Account identity'],
 ['Option analytics','Kotak quotes → FastAPI','One-second polling','Option chain · Open interest','Straddles · Browser alerts','Paper orders · PostgreSQL']
 ].map(([title,...items])=><div key={title}><div className="sceneTitle">{title}</div>{items.map((x,i)=><div className="mapNode" style={{"--layer":i}} key={x}>{x}</div>)}</div>)}
 </div></div></section>
}
 
export function CombinationTyping(){
 const [ref,t,still]=useScene(78)
 const rows=[['Entry time','09:20, 09:30, 09:45'],['Exit time','15:10, 15:20'],['Call stop','15%, 20%'],['Put stop','20%, 25%'],['Re-entry','Off, RE-ASAP'],['Total','3 × 2 × 2 × 2 × 2 = 48 runs']]
 const length=rows.reduce((n,[,v])=>n+v.length,0)
 let cursor=still?length:t%(length+45)
 return <div className="toolflow typing" ref={ref}>{rows.map(([label,value])=>{
 const index=cursor
 cursor-=value.length
 return <div key={label} className="line"><span>{label}</span><b aria-label={value}>{value.slice(0,Math.max(0,index))}{index>=0&&index<value.length&&<i aria-hidden="true">▏</i>}</b></div>
 })}</div>
}
export function AgentSteps(){
 const [ref,t,still]=useScene(760)
 const phase=still?5:t%8
 return <div className="toolflow" ref={ref}>{['Draft strategy','Validate rules','Replay history','Read report'].map((label,i)=>
 <div key={label} className="line" style={{opacity:i>phase ? .32 : 1,transition:'opacity .3s'}}>
 <span>{label}</span><code style={{color:i<=phase?'#85efc6':'inherit'}}>{['generate_strategy','validate_strategy','run_backtest','get_backtest_results'][i]}</code>
 {phase===i?<i className="spinner"/>:<span className="text-mint">{i<phase?'✓':'·'}</span>}</div>)}</div>
}
