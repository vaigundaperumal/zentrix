import React,{useState} from 'react'

const examples=[
 ['Opening straddle','09:20',[0,-220,-140,320,460,200,580,440,690,740,680,620,850]],
 ['Midday strangle','11:20',[0,0,0,0,0,70,-90,-250,110,230,120,-120,-340]],
 ['Afternoon hedge','13:20',[0,0,0,0,0,0,0,0,0,-80,-120,-40,80]]
]
const cash=n=>(n<0?'−':'')+'₹'+Math.abs(n).toLocaleString('en-IN')
export function Forward(){
 const [on,toggle]=useState([true,true,false]),[at,inspect]=useState(12)
 const values=examples[0][2].map((_,j)=>examples.reduce((sum,[,,series],i)=>sum+(on[i]?series[j]:0),0))
 const y=v=>140-v/11
 const path=values.map((v,i)=>(i?'L':'M')+(i*40)+' '+y(v)).join(' ')
 const clock=560+at*30
 return <section id="forward" className="blockSection"><div className="shell pair">
 <div><div className="eyebrow">Basket backtesting / Forward Test</div>
 <h2>Test together.<br/><span>Track each leg.</span></h2>
 <p className="lead">Backtest up to 50 saved strategies in one basket. Then paper-test a strategy or basket on Kotak quotes. Start today or schedule it for expiry day.</p>
 <p className="mb-7 text-fog">Three free slots. Each basket uses one. Expand a run to inspect fills, exits and stop updates.</p>
 <div className="flex flex-wrap gap-5 items-center"><a href="strategy.html#algo" className="cta">Open Forward Test ↗</a><a href="strategy.html#baskets" className="text-mint">Build a basket →</a></div></div>
 <div className="terminal basketDemo"><div className="eyebrow">NIFTY · Sample data</div>
 <div className="flex justify-between items-center mt-5"><span>Combined MTM</span><strong>{cash(values[at])}</strong></div>
 <svg viewBox="-6 0 492 206" role="img" aria-label="Sample combined mark-to-market curve" onPointerMove={e=>{const box=e.currentTarget.getBoundingClientRect();inspect(Math.max(0,Math.min(12,Math.round(((e.clientX-box.left)/box.width*492-6)/40))))}} onPointerLeave={()=>inspect(12)}>
 <defs><linearGradient id="basketWash" x2="0" y2="1"><stop stopColor="#85efc6" stopOpacity=".25"/><stop offset="1" stopColor="#85efc6" stopOpacity="0"/></linearGradient></defs>
 {[40,90,140].map(v=><path key={v} d={'M0 '+v+'H480'} stroke="#2e423b" strokeDasharray="4 4"/>)}
 <path d={path+'V140H0Z'} fill="url(#basketWash)"/><path d={path} fill="none" stroke="#85efc6" strokeWidth="2.5"/>
 <path d={'M'+at*40+' 12V177'} stroke="#759489" strokeDasharray="3 5"/><circle cx={at*40} cy={y(values[at])} r="5" fill="#85efc6"/>
 <text x="0" y="200" fill="#aac1b8">09:20</text><text x="240" textAnchor="middle" y="200" fill="#85efc6">{String(Math.floor(clock/60)).padStart(2,'0')}:{clock%60} IST</text><text x="480" textAnchor="end" y="200" fill="#aac1b8">15:20</text></svg>
 <p className="text-sm text-fog mt-5 mb-3">Select strategies to compare their combined P&amp;L.</p>
 {examples.map(([name,time,data],i)=><button key={name} aria-pressed={on[i]} onClick={()=>toggle(on.map((v,k)=>i===k?!v:v))}><span>{on[i]?'✓':'+'}</span>{name}<small>{time}</small><b>{on[i]?cash(data[at]):'—'}</b></button>)}
 </div></div></section>
}
