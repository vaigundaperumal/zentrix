import {Forward} from './forward'
import tools from './mcp-tools.json'
import {AgentSteps,CombinationTyping,Chat,Chain,Feed,Architecture} from './scenes'
import {digits} from './digits'
import React,{useState,useEffect,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowUpRight,ArrowRight,Play,Menu,X,Plus,SlidersHorizontal,History,Rewind,Plug,ChartSpline,Sparkles,Check,Layers3,Workflow,ChevronDown} from 'lucide-react'
import {Brand} from './brand'

if(!location.hash)document.documentElement.classList.add('introMotion')
const manual='strategy.html#manual',agent='strategy.html#agent'
const nav=[['AI Agent','features'],['Backtesting','workflow'],['Forward Test','forward'],['MCP','connect'],['Tools','tools'],['Analytics','analytics'],['System','architecture'],['Pricing','pricing'],['FAQ','faq']]
const ideas={
 Straddle:'Sell an ATM straddle at 09:30 with 20% SL. On SL re-ASAP twice. Exit 15:15.',
 Breakout:'Buy ATM CE with spot RBO high until 09:45, SL 15%, target 30%.',
 'Lazy leg':'Entry 09:30 exit 15:15. L1: sell ATM PE SL 20% on SL activate A1. A1: buy OTM1 CE momentum up 5%.'
}
const trades=[['04 Jan','ATM CE',12750],['11 Jan','ATM CE',-2210],['18 Jan','ATM CE',14360],['25 Jan','ATM CE',11270],['01 Feb','ATM CE',-4521],['08 Feb','ATM CE',9240],['15 Feb','ATM CE',-1850],['22 Feb','ATM CE',13113]]
const equity=trades.reduce((a,t)=>[...a,a.at(-1)+t[2]],[0])

const money=x=>(x<0?'−':'')+'₹'+Math.abs(x).toLocaleString('en-IN')
// Illustrative marks between the eight sample closes.
const samplePath=[0]
let seed=713
for(const [,,gain] of trades){
 const start=samplePath.at(-1)
 let noise=0
 for(let i=1;i<=32;i++){
  seed=seed*16807%2147483647
  noise=.72*noise+1800*(seed/2147483647-.5)
  const mark=Math.round(start+gain*i/32+noise*Math.sin(Math.PI*i/32))
  samplePath.push(Math.max(start+Math.min(0,gain),Math.min(start+Math.max(0,gain),mark)))
 }
}
let high=0
const dips=samplePath.map(v=>{high=Math.max(high,v);return v-high})
const dd=-Math.min(...dips)
function Curve({small=false,draw=false}){
 const id=draw?'dips':small?'mini':'sample', [hover,setHover]=useState(null)
 const data=draw?dips:samplePath
 const color=draw?'#ff857e':'#85efc6'
 const step=480/(data.length-1)
 const points=data.map((v,i)=>[10+step*i,draw?12-v*142/dd:155-v*142/Math.max(...samplePath)])
 const path='M'+points.map(p=>p.join(' ')).join(' L')
 return <div className="relative"><svg viewBox="0 0 500 172" className="w-full" role="img" aria-label={draw?'Sample drawdown in rupees':'Sample cumulative net profit in rupees'}
 onPointerMove={e=>{const b=e.currentTarget.getBoundingClientRect();setHover(Math.max(0,Math.min(data.length-1,Math.round(((e.clientX-b.left)/b.width*500-10)/step))))}} onPointerLeave={()=>setHover(null)}>
 <defs><linearGradient id={id} x2="0" y1={draw?1:0} y2={draw?0:1}><stop stopColor={color} stopOpacity=".26"/><stop offset="1" stopColor={color} stopOpacity="0"/></linearGradient></defs>
 {[35,75,115,155].map(y=><path key={y} d={'M10 '+y+'h480'} stroke="#ffffff19" strokeDasharray="3 5"/>)}
 <path d={path+(draw?'V12H10Z':'V165H10Z')} fill={'url(#'+id+')'}/><path d={path} className={small?'trace':''} pathLength="1" fill="none" stroke={color} strokeWidth="1.35" strokeLinejoin="round"/>
 {points.map(([x,y],i)=>(i===hover||i===points.length-1)&&<circle key={x} cx={x} cy={y} r={hover===i?6:3} fill={color}/>)}</svg>
 <div className="flex justify-between text-xs text-fog font-mono"><span>04 Jan</span><span style={{color}}>{draw?'Drawdown':'Equity'} · {money(data[hover??data.length-1])}</span><span>22 Feb</span></div></div>
}
function Demo(){
 const card=useRef(null),[visible,showCard]=useState(false)
 const [step,set]=useState(0),[play]=useState(!matchMedia('(prefers-reduced-motion: reduce)').matches)
 useEffect(()=>{
  const observer=new IntersectionObserver(([e])=>showCard(e.isIntersecting),{threshold:.25})
  observer.observe(card.current)
  return ()=>observer.disconnect()
 },[])
 useEffect(()=>{
  if(!play||!visible)return
  const timer=setTimeout(()=>set((step+1)%3),1800)
  return ()=>clearTimeout(timer)
 },[step,play,visible])
 return <div ref={card} className="demo">
 <div className="flex items-center justify-between border-b border-white/10 pb-4"><span className="inline-flex gap-2 items-center text-sm"><Sparkles size={17} className="text-mint"/> Zentrix AI Agent</span><span className="micro">Sample data</span></div>
 <div className="flex flex-col justify-center min-h-[228px] py-4">
 {step===0?<div key="a" className="enter"><p className="text-fog mb-4 text-sm">What would you like to test?</p><div className="bubble">“Buy one ATM call at 09:30 with 20% SL. Exit at 15:15.”</div></div>:step===1?<div key="b" className="enter"><div className="line"><span>Session</span><b>09:30 → 15:15</b></div><div className="line"><span>Strike</span><b>ATM CE · 1 lot</b></div><div className="line"><span>Stop loss</span><b>20%</b></div></div>:<div key="c" className="enter"><Curve small/></div>}
 </div>
 <div className={"demoSteps "+(play&&visible?"cycling":"")}>{['Idea','Rules','Equity'].map((x,i)=><button key={x} aria-pressed={i===step} className="phase" onClick={()=>{set(i)}}>{i+1}. {x}</button>)}</div>
 </div>
}
function Prompt(){
 const [text,set]=useState(ideas.Straddle)
 return <form className="prompt" onSubmit={e=>{e.preventDefault();if(!text.trim())return;sessionStorage.setItem('z.idea',text);location.assign('strategy.html?draft=1#agent')}}>
 <label htmlFor="ask" className="inline-flex gap-2 text-mint items-center"><Sparkles size={18}/> Zentrix AI Agent</label>
 <textarea id="ask" maxLength={1200} required value={text} onChange={e=>set(e.target.value)} rows="4"/>
 <div className="flex flex-wrap gap-2 items-center">{Object.keys(ideas).map(k=><button type="button" key={k} className="chip" onClick={()=>set(ideas[k])}>{k}</button>)}<button disabled={!text.trim()} className="cta sm:ml-auto">Open draft <ArrowUpRight size={16}/></button></div>
 </form>
}
function Header(){
 const [user,setUser]=useState(null)
 useEffect(()=>{fetch("/api/account/me").then(r=>r.ok?r.json():null).then(setUser).catch(()=>{})},[])
 const [open,set]=useState(false)
 return <header><div className="shell flex h-[74px] items-center justify-between gap-4"><Brand/>
 <nav className={open?'opened':''}>{nav.map(([x,id])=><a onClick={()=>set(false)} key={id} href={'#'+id}>{x}</a>)}</nav>
 <div className="flex items-center gap-3 sm:gap-6"><a className="text-sm hover:text-mint" href="account.html">{user?'Account':'Log in'}</a><a className="cta" href={user?manual:"account.html?register=1"}>{user?'Workspace':'Start free'} <ArrowUpRight size={16}/></a><button className="lg:hidden" aria-expanded={open} aria-label="Menu" onClick={()=>set(!open)}>{open?<X/>:<Menu/>}</button></div></div></header>
}
const steps=[
 [SlidersHorizontal,'Build','Set your legs and exits manually, or ask Zentrix AI Agent to draft the rules.'],
 [History,'Backtest','Run those rules on one-minute NIFTY expiry data with your own trading costs.'],
 [Rewind,'Replay','Review the sequence of entries, adjustments and exits in the trade list.'],
 [Plug,'Compare','Vary entry times, stops or strikes and compare results across the same dates.']]
function ReportCharts(){
 const ref=useRef(null)
 useEffect(()=>{
  const watch=new IntersectionObserver(([e])=>{
   if(e.isIntersecting){e.target.classList.add('drawing');watch.disconnect()}
  },{threshold:.12})
  watch.observe(ref.current)
  return ()=>watch.disconnect()
 },[])
 return <div ref={ref} className="reportCharts"><Curve/><Curve draw/></div>
}
function Film(){
 const player=useRef(null),[chapter,select]=useState(0)
 const chapters=['AI Agent','Builder','Report','Combinations','MCP','Option chain','Baskets','Forward Test','Payoff','Paper trading']
 function jump(i){
  const v=player.current
  v.currentTime=i*4
  v.play().catch(()=>{})
  select(i)
 }
 useEffect(()=>{
  const video=player.current
  if(matchMedia('(prefers-reduced-motion: reduce)').matches)return
  const watch=new IntersectionObserver(([entry])=>{
   if(entry.intersectionRatio>=.28)video.play().catch(()=>{})
   else video.pause()
  },{threshold:.28})
  watch.observe(video)
  return ()=>watch.disconnect()
 },[])
 return <section id="film" className="blockSection"><div className="shell">
 <div className="eyebrow">Product film · 40 seconds</div>
 <h2>From an idea to a paper trade.</h2>
 <video className="launch" onTimeUpdate={e=>select(Math.min(chapters.length-1,Math.floor(e.currentTarget.currentTime/4)))} ref={player} controls muted playsInline loop preload="none" poster="assets/perspective.jpg" src="assets/Zentrix-Research.mp4" aria-label="Animated NIFTY straddle walkthrough with sample market quotes"><track kind="captions" src="assets/research.vtt" srcLang="en" label="English"/></video>
 <a className="inline-flex mt-4 text-mint text-sm" href="assets/Zentrix-Research.mp4" download="Zentrix-Research.mp4">Download narrated film ↓</a>
 <div className="chapters" role="group" aria-label="Jump to a video chapter">{chapters.map((name,i)=><button key={name} aria-pressed={i===chapter} onClick={()=>jump(i)}><small>{String(i+1).padStart(2,'0')}</small>{name}</button>)}</div>
 </div></section>
}
function Report(){
 return <section id="report" className="blockSection"><div className="shell">
 <div className="eyebrow">Backtesting report · Sample data</div>
 <h2>Read the trades behind the curve.</h2>
 <div className="report grid gap-8 lg:grid-cols-[1.15fr_1fr]">
 <div><div className="flex justify-between gap-3 mb-8">{[['Net P&L',money(equity.at(-1))],['Max drawdown',money(dd)],['Win rate',(trades.filter(t=>t[2]>0).length/trades.length*100)+'%']].map(([label,n])=><div key={label}><span className="text-xs text-fog">{label}</span><strong className="block text-lg sm:text-3xl mt-1">{n}</strong></div>)}</div><ReportCharts/><p className="text-xs text-fog mt-6">Sample trades with simulated price moves between closes.</p></div>
 <table className="text-sm text-left w-full"><thead><tr>{['Date','Trade','Net P&L'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{trades.map(([d,t,v])=><tr key={d}><td>{d}</td><td>Buy {t}</td><td className={v>0?'text-mint':''}>{money(v)}</td></tr>)}</tbody></table>
 </div></div></section>
}
const questions=[
 ['Which indices can I backtest?','NIFTY 0 DTE is available now.'],
 ['Do I need to write code?','No. Pick the strikes, entry conditions and exits in Manual Builder, or describe them to Zentrix AI Agent. Review the draft before running it.'],
 ['How does the Zentrix AI Agent work?','Zentrix AI Agent uses a local strategy parser, example matching and validation tools. A paired language model can also produce structured rules directly. Unsupported instructions can require clarification.'],
 ['How are trading costs handled?','You can set slippage per fill and brokerage per order. Reports also include estimated transaction charges.'],
 ['Can I close the browser after submitting a paper order?','Yes. The server checks limits, stops, targets and trailing stops about once a second during trading hours. Keep the server, database and Kotak feed running. Missed prices during downtime are not replayed.'],
 ['Can I start after the entry time?','Choose Today in Forward Test. Before entry the strategy waits. During its trading window it evaluates the rules on a fresh quote. Choose the option expiry separately.'],
 ['Does Zentrix send orders to a broker?','No. The analytics workspace reads Kotak quotes. Orders are simulated. Your strategies and positions are saved to your account. The feed recovery animation uses sample data.']]
const clients=[
 ['claude','Claude Desktop','Local'],['chatgpt','ChatGPT','Private tunnel'],
 ['gemini','Gemini','CLI'],['deepseek','DeepSeek','Via Cline'],
 ['vscode','VS Code','Workspace'],['cursor','Cursor','Workspace'],['codex','Codex','CLI']
]
function ClientLogo({id}){
 const ext=['claude','deepseek'].includes(id)?'ico':'png'
 return <img src={'/clients/'+id+'.'+ext} alt="" width="36" height="36"/>
}
function Connections(){

 return <>
 <section className="blockSection mcpSection" id="connect"><div className="shell">
 <div className="eyebrow">Model Context Protocol · MCP</div>
 <h2>Connect your AI client to <span>Zentrix.</span></h2>
 <p className="lead">Describe a strategy in your chat. Review the rules, run a historical test and open the full report in your Zentrix workspace.</p>
 <div className="pair splitMcp"><Chat/>

 <div className="orbitBox"><div className="orbit">
 <div className="nucleus"><svg viewBox="0 0 40 40" aria-label="Zentrix" role="img"><path fill="currentColor" d="M5 5h32l-6 8H1zM15 16h14L19 26H5zM9 29h30l-6 7H3z"/></svg></div>
 <div className="wheel">{clients.map(([id,name],i)=>{
 const angle=i*Math.PI*2/clients.length
 return <div className="satellite" key={id} style={{left:(50+50*Math.sin(angle))+'%',top:(50-50*Math.cos(angle))+'%'}}>
 <a className="client" href={'/account.html?client='+id} aria-label={'Set up '+name} title={name}><ClientLogo id={id}/></a></div>
 })}</div>
 </div></div>
 </div>
 <div className="clientsList">{clients.map(([id,name,method])=><a href={'/account.html?client='+id} key={id}><ClientLogo id={id}/>{name}<small>{method} ↗</small></a>)}</div>
 <a className="cta mt-8" href="/account.html">Set up an MCP client <ArrowUpRight size={16}/></a></div></section>
 <section id="tools" className="blockSection"><div className="shell"><div className="eyebrow">Research tools</div>
 <h2>Explore the <span>{tools.length} MCP tools.</span></h2>
 <p className="lead">Preview a strategy, compare combinations or trace a drawdown back to individual trades.</p>
 <ol className="catalog">{tools.map((name,i)=><li key={name} style={{'--lag':i*55+'ms'}}><span>{String(i+1).padStart(2,'0')}</span><code>{name}</code></li>)}</ol>
 <a className="ghost mt-8" href="strategy.html#combinations">Try combinations <ArrowRight size={16}/></a>
 </div></section></>
}
function StoryLine(){
 const ref=useRef(null)
 useEffect(()=>{
  const node=ref.current
  if(matchMedia('(prefers-reduced-motion: reduce)').matches)return
  let frame=0
  function reveal(){
   frame=0
   const box=node.getBoundingClientRect()
   const progress=(innerHeight*.94-box.top)/(innerHeight*.42+box.height*.45)
   const count=Math.round(Math.min(1,Math.max(0,progress))*node.children.length)
   if(node.dataset.count===String(count))return
   node.dataset.count=count
   Array.from(node.children).forEach((word,i)=>word.classList.toggle('litWord',i<count))
  }
  function schedule(){if(!frame)frame=requestAnimationFrame(reveal)}
  reveal()
  window.addEventListener('scroll',schedule,{passive:true})
  window.addEventListener('resize',schedule)
  return ()=>{cancelAnimationFrame(frame);window.removeEventListener('scroll',schedule);window.removeEventListener('resize',schedule)}
 },[])
 return <p className="storyLine shell" ref={ref}>{'What changes if you enter ten minutes later? Keep the other rules fixed and compare the trades, expiry by expiry.'.split(' ').map((word,i)=><span key={i}>{word} </span>)}</p>
}
function App(){
 const [coverage,setCoverage]=useState('One-minute NIFTY spot and options data')

 useEffect(()=>{
  digits()

  const observer=new IntersectionObserver(items=>items.forEach(e=>{if(e.isIntersecting){e.target.classList.add('seen');observer.unobserve(e.target)}}),{threshold:0.03})
  document.querySelectorAll('.blockSection .shell, .catalog').forEach(el=>observer.observe(el))
  fetch('/api/days').then(r=>r.json()).then(d=>{if(!d.length)return;const fmt=v=>new Date(v+'T00:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});setCoverage(fmt(d[0])+' – '+fmt(d.at(-1))+' · One-minute NIFTY spot and options data')}).catch(()=>{})
  return()=>{observer.disconnect()}
 },[])
 return <><Header/>
 <main>
 <section className="hero opening">
 <canvas id="sky" aria-hidden="true"/>
 <div className="shell relative"><blockquote>Give your rules<br/><span>a past.</span></blockquote></div>
 <a className="down" href="#research" aria-label="Explore backtesting"><ChevronDown/></a>
 </section>
 <section id="research" className="research blockSection"><div className="shell relative grid items-center gap-12 lg:grid-cols-[1.25fr_1fr] lg:gap-[6vw]">
 <div><div className="eyebrow">Zentrix AI Agent &nbsp; / &nbsp; Historical research</div>
 <h1>Test your trading idea <span>before you risk money</span></h1>
 <p className="lead">Build without code and test your rules on past expiries.</p>
 <div className="flex flex-wrap gap-3"><a className="cta" href="account.html?register=1">Start free <ArrowUpRight size={17}/></a><a className="ghost" href="#film"><Play size={15} fill="currentColor"/> Watch film · 40s</a></div></div>
 <Demo/></div><a href="#film" className="down" aria-label="How it works"><ChevronDown/></a></section>
 <Film/>
 <StoryLine/>
 <section className="blockSection" id="features"><div className="shell"><div className="eyebrow">Zentrix AI Agent</div><div className="pair"><div><h2>Describe a trade.<br/><span>Replay every expiry.</span></h2><p className="lead">Zentrix combines historical market data with AI. Build each leg yourself or start with a prompt.</p><a href={manual} className="text-mint inline-flex items-center gap-2">Open Manual Builder <ArrowRight size={17}/></a></div><Prompt/></div></div></section>
 <section className="blockSection whole" id="agent-tools"><div className="shell"> <div className="pair"><div><Workflow className="text-mint"/><h2>Zentrix AI Agent <span>and tools.</span></h2><p className="lead">Turn a prompt into rules, check the configuration and run the backtest. Each step uses the same engine as Manual Builder.</p><a className="cta" href={agent}>Open AI Agent ↗</a></div>
 <AgentSteps/></div></div></section>
 <section className="blockSection" id="workflow"><div className="shell"><div className="eyebrow">How it works</div><h2>Backtest your rules.</h2>
 <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">{steps.map(([Icon,title,text],i)=><article key={title} className="step" style={{'--delay':i*80+'ms'}}><div className="flex items-center justify-between text-mint"><Icon/><span className="micro">0{i+1}</span></div><h3>{title}</h3><p>{text}</p></article>)}</div></div></section>
 <section className="blockSection"><div className="shell"> <div className="pair"><div><Layers3 className="text-mint"/><h2>Compare combinations.</h2><p>Vary entry time, strikes, stops and targets. Filter reports by drawdown, win rate or expectancy and review each simulated trade.</p><a href="strategy.html#combinations" className="mt-5 inline-flex text-mint gap-2 items-center">Open Combinations <ArrowRight size={17}/></a></div>
 <CombinationTyping/></div>
 <div className="text-sm text-fog mt-12">{coverage}</div></div></section>
 <Report/>
 <Forward/>
 <Connections/>
 <section id="analytics" className="blockSection"><div className="shell pair">
 <div><div className="eyebrow">Option analytics</div><h2>Follow both sides of the strike.</h2>
 <p className="lead">Follow the lowest call-plus-put premium near spot. Set spike and decline alerts, filter the chain by Greeks or open interest, and explore the payoff before you submit a paper basket.</p>
 <a className="cta" href="strategy.html#analytics">Open analytics <ArrowUpRight size={17}/></a></div>
 <Chain/></div></section>
 <section className="blockSection"><div className="shell pair"><div><div className="eyebrow">Paper trading</div><h2>Close the tab.<br/><span>Keep testing.</span></h2><p className="lead">Give each strategy a name and submit a basket from the option chain. The server monitors submitted orders while you’re away, as long as Zentrix and its data feed stay online.</p><a className="cta" href="strategy.html#paper">Open paper trading ↗</a></div>
 <div className="terminal"><div className="eyebrow">Inside the workspace</div>
 {[[ '01','Check the payoff','Compare expiry and model P&L. Adjust time and IV to see how risk changes.','chain'],['02','Set your exits','Choose market or limit orders with a stop, target and trailing distance per leg.','paper'],['03','Replay past trades','Step through historical exits and inspect the reason behind each trade.','simulation']].map(([n,t,d,k])=><a className="block py-6 border-b border-line" href={'strategy.html#'+k} key={k}><span className="text-mint mr-4">{n}</span>{t} ↗<p className="text-fog text-sm mt-2">{d}</p></a>)}</div></div></section><Feed/><Architecture/>
 <section className="blockSection" id="pricing"><div className="shell"><div className="eyebrow">Pricing</div><h2>Plans for options research.</h2><p className="mb-7">Illustrative prices only. Paid plans are not available yet.</p><div className="grid md:grid-cols-3 gap-4">{['Free','Pro','Max'].map((x,i)=><article className="step" key={x}><h3 className="!mt-0">{x}</h3><div className="text-4xl my-7">{['₹0','₹499','₹999'][i]} <small className="text-sm text-fog">/ month</small></div>{i?<span className="text-fog text-sm">Illustrative price</span>:<a href={manual} className="text-mint">Start free ↗</a>}</article>)}</div></div></section>
 <section className="blockSection" id="faq"><div className="shell pair !items-start"><h2>Questions</h2><div>{questions.map(([q,a])=><details key={q}><summary>{q}<Plus size={18}/></summary><p>{a}</p></details>)}</div></div></section>
 <section className="blockSection ending"><div className="shell text-center"><h2>How would your idea have traded?</h2><a href={agent} className="cta">Ask Zentrix AI Agent <ArrowUpRight size={17}/></a></div></section></main>
 <footer className="shell py-12 border-t border-line"><div className="flex justify-between items-center"><Brand/><a href="#top" className="text-sm">Back to top ↑</a></div><p className="mt-7 text-xs text-fog">Options trading involves risk of loss. Historical simulations and sample data do not predict future returns. Zentrix AI is a research tool and does not provide investment advice.</p></footer>
 </>
}
createRoot(document.getElementById('root')).render(<App/>)
