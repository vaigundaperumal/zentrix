(()=>{
 const lab=$('lab')
 lab.innerHTML=`<div id="intro"><div id="wave"></div><h1>What would you like to backtest?</h1><small>Local rules &middot; Model off</small></div>
 <div id="labpanel"></div><output role="status"></output><div id="labview"></div>`
 const panel=$('labpanel'),view=$('labview'),note=lab.querySelector('output')
 const tell=s=>note.textContent=s
 let thread=localStorage.getItem('z.thread.'+window.workspaceId)||crypto.randomUUID(),waiting=!!localStorage.getItem('z.question.'+window.workspaceId),version=null,timer,epoch=0
 localStorage.setItem('z.thread.'+window.workspaceId,thread)
 const request=()=>({portfolio,start:data.start,end:data.end,settings:{slippage_pct:+data.slippage,brokerage:+data.brokerage,paths:+data.paths}})
 const safe=fn=>async()=>{try{await fn()}catch(e){tell(e.message)}}
 function button(parent,label,fn){
  const b=document.createElement('button');b.textContent=label;b.onclick=safe(fn);parent.append(b);return b
 }
 function line(label){
  const div=document.createElement('div');div.className='labline';div.textContent=label+'  ';view.append(div);return div
 }
 async function send(name,body){
  const r=await fetch('/api/ai/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId},body:JSON.stringify(body)})
  if(r.status===401){location.reload();throw Error('Sign in again.')}
  if(!r.headers.get('content-type')?.includes('json'))throw Error('Workspace service unavailable')
  const x=await r.json()
  if(!r.ok)throw Error(x.detail||'Workspace request failed')
  return x
 }
 const chat=(action,args)=>send('chat',{thread,action,arguments:args})
 const canonical=x=>JSON.stringify(x,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?
   Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)
 async function apply(req,parent=null){
  const previous=data
  $('form').inert=true
  try{
   data=toDraft(req);render()
   const roundtrip=await send('validate_strategy',{request:request()})
   if(canonical(req)!==canonical(roundtrip)||!days.includes(data.start)||!days.includes(data.end))
    throw Error('This configuration cannot be represented exactly in the builder. Original preserved.')
   version=parent
   location.hash='manual'
   $('results').replaceChildren();$('resultsLink').hidden=true
  }catch(e){data=previous;render();throw e}
  finally{$('form').inert=false}
 }
 async function draft(reply=false){
  const message=$('instruction').value.trim()
  if(!message)throw Error('Enter a strategy or change.')
  if(waiting&&!reply){
   thread=crypto.randomUUID();localStorage.setItem('z.thread.'+window.workspaceId,thread)
   localStorage.removeItem('z.question.'+window.workspaceId);waiting=false
  }
  view.replaceChildren()
  const action=reply?'resume':$('intent').value
  const before=canonical(request())
  tell('Checking the strategy…')
  const args=reply?{message}:{message,request:request()}
  if(action==='generate_strategy')args.use_builder_defaults=$('useDefaults').checked
  if(action==='generate_strategy' && ['auto','direct'].includes($('helpQwen')?.value)){
   args.assist=true
   args.direct=$('helpQwen').value==='direct'
   tell(args.direct?'Waiting for structured JSON from Qwen…':'Checking local rules, then Qwen if needed…')
  }
  if(!portfolio||!days.length)throw Error('Session dates are loading. Retry Preview in a moment.')
  let response
  try{response=await chat(action,args)}
  catch(error){
   if(args.direct||reply||location.hostname!=='127.0.0.1'&&location.hostname!=='localhost')throw error
   const res=await fetch('/api/draft',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({message,request:args.request,create:action==='generate_strategy',defaults:!!args.use_builder_defaults})})
   const result=await res.json()
   if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'Check the strategy settings and session dates.')
   response={answer:result,offline:true}
  }
  waiting=!!response.question
  if(waiting)localStorage.setItem('z.question.'+window.workspaceId,response.question)
  else localStorage.removeItem('z.question.'+window.workspaceId)
  $('reply').hidden=!waiting
  view.replaceChildren()
  if(waiting){
   tell(response.question+' · Reply to continue or edit the original and preview again.')
   const original=line('Your instruction · '+message)
   button(original,'Edit original',()=>{$('instruction').value=message})
   if(response.example){
    const example=line('Related example with its own settings · '+response.example)
    button(example,'Use example',()=>{$('instruction').value=response.example;$('intent').value='generate_strategy'})
   }
   $('instruction').value=''
   return
  }
  const req=response.answer
  tell('Review the proposal · '+req.start+' to '+req.end+' · Verify the settings below.')
  const pre=document.createElement('pre')
  pre.textContent=JSON.stringify(req,null,2)
  if(response.offline)line('Local preview. Conversation history unavailable.')
  const preview=message
  button(view,'Save strategy',async()=>{
   const name=await window.versionNamePrompt('NIFTY · '+req.portfolio.strategies[0].entry)
   if(!name)return
   if($('instruction').value.trim()!==preview||before!==canonical(request()))throw Error('Preview your changes first.')
   const id=await send('save_strategy',{name,request:req})
   tell('Saved to My strategies.')
   button(view,'Open Forward Test',()=>window.goAlgo(id))
  })
  const launch=button(view,'Run backtest',async()=>{
   if($('instruction').value.trim()!==preview||before!==canonical(request()))throw Error('Settings changed. Preview again.')
   launch.disabled=true
   try{
    tell('Running historical sessions...')
    const res=await fetch('/api/backtest',{method:'POST',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId},body:JSON.stringify(req)})
    const report=await res.json()
    if(!res.ok)throw Error(typeof report.detail==='string'?report.detail:'Check the proposed strategy settings.')
    delete report.settings.capital
    showReport(report,req)
    view.querySelector('.inlineGrid')?.remove()
    if(req.portfolio.strategies.length===1&&!req.portfolio.stop_inr&&!req.portfolio.strategies[0].cancel_at)inlineGrid($('results'),req)
    $('resultsLink').hidden=false
    tell('Backtest complete. Manual Builder is unchanged.')
    $('results').scrollIntoView()
   }finally{launch.disabled=false}
  })
  launch.className='primary'
  if(req.portfolio.strategies.length===1&&!req.portfolio.stop_inr&&!req.portfolio.strategies[0].cancel_at)button(view,'Apply to builder',()=>{
   if($('instruction').value.trim()!==preview||canonical(request())!==before)throw Error('Builder changed. Preview again.')
   return apply(req,action==='update_strategy'?version:null)
  }).className='primary'
  if(req.portfolio.stop_inr)line('Portfolio stop '+rupee(req.portfolio.stop_inr)+' · Close all sets and cancel pending entries')
  for(const summary of req.portfolio.strategies){
  line(summary.id+' / '+summary.entry+' – '+summary.exit+' IST')
  const actionText=a=>a.mode==='activate'?'activate '+a.leg_ids.join(', '):
   (a.reverse?'reverse ':'')+({asap:'RE-ASAP',repeat_entry:'repeat entry rules',at_cost:'at cost'}[a.mode])+' × '+a.count
  for(const leg of [...summary.legs,...summary.lazy]){
   const risk=k=>leg[k]?leg[k].value+' '+units[leg[k].unit]:'off'
   const st=leg.strike
   const strike=st.method==='strike_offset'?(st.steps?(st.steps>0?'OTM':'ITM')+Math.abs(st.steps):'ATM'):
    methods[st.method]+' '+(st.value??st.signed_factor??(st.low+'–'+st.high+' '+st.pick))
   const extra=[]
   if(leg.momentum)extra.push('Momentum '+leg.momentum.direction+' '+leg.momentum.value+' '+units[leg.momentum.unit])
   if(leg.breakout)extra.push('RBO '+leg.breakout.source+' '+leg.breakout.edge+' until '+leg.breakout.until)
   if(leg.trail)extra.push('Trail '+leg.trail.move_stop+' every '+leg.trail.every+' '+units[leg.trail.unit])
   for(const key of ['stop','target']){
    const a=leg['on_'+key]
    if(a)extra.push('On '+key+': '+actionText(a)+(a.wait_minutes?' after '+a.wait_minutes+' min':''))
   }
   line([leg.id+(summary.lazy.includes(leg)?' (lazy)':''),leg.side.toUpperCase()+' '+strike+' '+leg.option,
    leg.lots+' lot'+(leg.lots===1?'':'s'),'SL '+risk('stop'),'Target '+risk('target'),...extra].join(' · '))
  }
  const b=summary.basket
  const settings=[summary.square_off+' square off','Break-even '+summary.breakeven]
  if(b.stop)settings.push('Overall SL '+rupee(b.stop.value))
  if(b.target)settings.push('Overall target '+rupee(b.target.value))
  if(b.profit_lock)settings.push('Lock '+rupee(b.profit_lock.lock_inr)+' at '+rupee(b.profit_lock.trigger_inr))
  if(b.trail)settings.push('Trail '+rupee(b.trail.move_stop_inr)+' every '+rupee(b.trail.every_inr))
  if(summary.positive_set)settings.push('Only if '+summary.positive_set+' MTM is positive at entry')
  if(summary.cancel_at)settings.push('Cancel pending initial entries at '+summary.cancel_at)
  if(summary.no_reentry_after)settings.push('Re-entry cutoff '+summary.no_reentry_after)
  if(summary.stop_monitoring_after)settings.push('Monitor until '+summary.stop_monitoring_after)
  line(settings.join(' · '))
  }
  line('Brokerage '+rupee(req.settings.brokerage)+' / order · Slippage '+req.settings.slippage_pct+'% · '+req.settings.paths+' paths')
  const details=document.createElement('details')
  const title=document.createElement('summary');title.textContent='View strategy JSON'
  details.append(title,pre);view.append(details)
  if(req.portfolio.strategies.length===1&&!req.portfolio.stop_inr&&!req.portfolio.strategies[0].cancel_at)inlineGrid(view,req)
 }
 function reset(){
  localStorage.removeItem('z.question.'+window.workspaceId);thread=crypto.randomUUID();localStorage.setItem('z.thread.'+window.workspaceId,thread);waiting=false
  switchTo('Draft')
 }
 async function showRun(id){
  const result=await send('get_backtest_results',{id})
  if(result.report)tell('Saved report · '+result.results.length+' sessions')
  delete result.settings.capital
  const frozen=await send('get_run_configuration',{id})
  showReport(result,frozen);window.reportGrid(frozen);$('resultsLink').hidden=false;$('results').scrollIntoView()
 }
 async function watch(id,stamp=epoch){
  clearTimeout(timer)
  const s=await send('get_backtest_status',{id})
  if(stamp!==epoch)return
  view.replaceChildren()
  const count=s.rows.filter(r=>r.status==='completed').length
  tell(count+' / '+s.rows.length+' completed · '+s.metric+' · Historical sample')
  if(!s.done)button(view,'Cancel remaining',()=>send('cancel_backtest',{id}))
  optimizer.table(view,s,(controls,r)=>{
   const m=r.metrics||{}
   if(m.sessions)button(controls,'Report',()=>showRun(r.id))
   button(controls,'Load',async()=>apply(await send('get_run_configuration',{id:r.id})))
   if(s.done&&['failed','cancelled'].includes(r.status))button(controls,'Retry',async()=>watch((await send('retry_backtest',{id:r.id})).job_id))
  })
  if(new Set(s.rows.filter(r=>r.coverage).map(r=>JSON.stringify(r.coverage))).size>1)
   line('Session coverage differs across runs. Compare dates before interpreting scores.')
  if(s.done&&s.rows.length>1&&days.some(d=>d>s.end)){
   const later=days.filter(d=>d>s.end)
   const group=line('Test the original ranking winner on later dates (filters do not change selection) ')
   const menus=['Test start','Test end'].map(name=>{
    const el=document.createElement('select');el.setAttribute('aria-label',name)
    for(const date of later)el.add(new Option(date,date))
    group.append(el);return el
   })
   menus[1].value=later.at(-1)
   button(group,'Run holdout',async()=>watch((await send('walk_forward_test',{id,start:menus[0].value,end:menus[1].value})).job_id))
  }
  if(!s.done)timer=setTimeout(safe(()=>watch(id,stamp)),1800)
  else if(s.rows.length>1)button(view,'Parameter sensitivity',async()=>{
   const groups=await send('analyze_parameter_sensitivity',{id,metric:s.metric})
   for(const [key,values] of Object.entries(groups)){
    line(optimizer.title(key)+' · mean '+s.metric)
    for(const [v,sample] of Object.entries(values))line(v+' → '+sample.mean+' ('+sample.count+' runs)')
   }
  })
 }
 function inlineGrid(parent,base){
  const frozen=structuredClone(base)
  const cfg={...frozen.portfolio.strategies[0],settings:frozen.settings}
  const box=document.createElement('section')
  box.className='inlineGrid'
  box.innerHTML='<h2>Strategy combinations</h2><p></p><div class="gridEditor"></div><output role="status"></output><div class="ranked"></div>'
  parent.append(box)
  box.querySelector('p').textContent=frozen.start+' to '+frozen.end+' | Select a parameter below to vary it. Other settings stay fixed.'
  const status=box.querySelector('output'),ranked=box.querySelector('.ranked')
  const control=(parent,label,fn)=>{
   const b=document.createElement('button')
   b.textContent=label
   b.onclick=async()=>{try{await fn()}catch(e){status.textContent=e.message}}
   parent.append(b);return b
  }
  let running=false
  async function launch(grid,metric){
   if(running)return
   running=true
   try{
    const args={request:frozen}
    if(grid)Object.assign(args,{grid,metric})
    ranked.replaceChildren()
    status.textContent='Starting historical runs...'
    const res=await send('chat',{thread:crypto.randomUUID(),action:grid?'optimize_strategy':'run_backtest',arguments:args})
    const id=res.answer.job_id
    while(box.isConnected){
     const job=await send('get_backtest_status',{id})
     status.textContent=job.rows.filter(r=>r.status==='completed').length+' / '+job.rows.length+' completed'
     if(job.done){
      optimizer.table(ranked,job,(actions,r)=>{
       if(r.metrics?.sessions)control(actions,'Report',()=>showRun(r.id))
       control(actions,'Load',async()=>apply(await send('get_run_configuration',{id:r.id})))
      })
      break
     }
     if(!ranked.children.length)control(ranked,'Cancel remaining',()=>send('cancel_backtest',{id}))
     await new Promise(resolve=>setTimeout(resolve,1200))
     ranked.replaceChildren()
    }
   }finally{running=false}
  }
  optimizer.mount(box.querySelector('.gridEditor'),()=>cfg,launch,control,true)
 }
 window.reportGrid=req=>req.portfolio.strategies.length===1&&!req.portfolio.stop_inr&&!req.portfolio.strategies[0].cancel_at&&inlineGrid($('results'),req)
 async function submit(grid,metric){
  const args={request:request()}
  if(grid)Object.assign(args,{grid,metric})
  const res=await send('chat',{thread:crypto.randomUUID(),action:grid?'optimize_strategy':'run_backtest',arguments:args})
  await watch(res.answer.job_id)
 }
 async function library(){
  view.replaceChildren()
  for(const r of await send('list_strategies',{})){
   const row=line(r.name+' · '+new Date(r.created).toLocaleString())
   button(row,'Forward Test',()=>window.goAlgo(r.record_id))
   button(row,'Load version',()=>apply(r.request,r.record_id))
  }
  if(!view.children.length)tell('No saved versions yet.')
 }
 let rebuild
 document.addEventListener('builder-change',()=>{
  if(rebuild){rebuild();tell('Builder changed. Review the refreshed parameters.')}
 })
 async function switchTo(tab){
  rebuild=null
  clearTimeout(timer);epoch++;panel.replaceChildren();view.replaceChildren();tell('')
  for(const b of lab.querySelectorAll('nav button'))b.classList.toggle('active',b.textContent===tab)
  if(tab==='Draft'){
   panel.innerHTML=`<small>Include % or points for stops and targets. A new strategy replaces all legs and risk rules on approval.</small>
   <textarea id="instruction" rows="2" placeholder="Sell one lot NIFTY ATM straddle, enter 09:30, exit 15:15, SL 20%, target 40%."></textarea>
   <label class="opt-defaults"><input type="checkbox" id="useDefaults" checked> For new drafts, use 1 lot and the builder’s entry and exit times when omitted.</label>
   <div class="actions"><select aria-label="Instruction type"  id="intent"><option value="generate_strategy">New strategy</option><option value="update_strategy">Edit current strategy</option></select></div>`
   const examples=document.createElement('select')
   examples.setAttribute('aria-label','Example prompts')
   examples.add(new Option('Try a strategy prompt…',''))
   for(const [label,text] of [
    ['RE-ASAP reverse','Sell ATM straddle SL 20%, on SL re-ASAP reverse 2 times wait 3 minutes'],
    ['Momentum and repeat entry','Buy ATM CE momentum up 5% SL 12% target 25% on SL repeat entry rules 2'],
    ['Range breakout','Buy ATM PE spot RBO low until 09:45 SL 10 points target 25 points'],
    ['Lazy leg activation','Entry 09:30 exit 15:15. L1: sell ATM PE SL 20% on SL activate A1. A1: buy OTM1 CE momentum up 5%.'],
    ['Multiple legs and MTM','Entry 09:30 exit 15:15 overall SL 2000 overall target 4000 L1: sell ATM CE SL 20% on SL at cost 2 L2: sell ATM PE SL 25% trail SL by 3% every 6%']
   ])examples.add(new Option(label,text))
   examples.onchange=()=>{if(examples.value){$('instruction').value=examples.value;$('intent').value='generate_strategy'}}
   const a=panel.querySelector('.actions');a.append(examples)
   button(a,'Preview',()=>draft(false)).className='primary'
   button(a,'Reply to question',()=>draft(true)).id='reply'
   button(a,'New conversation',reset)
   $('reply').hidden=!waiting
   if(waiting)tell(localStorage.getItem('z.question.'+window.workspaceId)+' · Choose Reply to question to continue or Preview to start fresh.')
   button(a,'Conversation',async()=>{
    view.replaceChildren()
    for(const m of await send('conversation_history',{thread}))
     line(m.role==='user'?(m.args.message||m.action):(m.question||m.answer.text||m.answer.job_id||'Draft prepared'))
   })
   if(window.workspaceId){
    const stats=await send('evaluation_dashboard',{})
    if(stats.model_enabled&&tab==='Draft'){
     lab.querySelector('small').textContent=stats.remote_qwen?'Qwen3 8B · Paired PC configured':'Local model enabled'
     if(stats.remote_qwen){
      const toggle=document.createElement('label')
      toggle.className='opt-defaults'
      toggle.innerHTML='<span>New strategy</span> <select id="helpQwen" aria-label="Strategy interpretation"><option value="auto">Local first, then Qwen</option><option value="direct">Qwen directly · JSON</option><option value="local">Local rules only</option></select> <small>Qwen receives the prompt on the paired PC.</small>'
      a.before(toggle)
     }
     button(a,'Suggest wording',async()=>{
      const text=await send('suggest_wording',{message:$('instruction').value})
      button(line(text),'Use wording',()=>{$('instruction').value=text})
      tell('Check the model suggestion against your original request.')
     })
    }
   }
  }else if(tab==='Combinations'){
   if(!portfolio){
    tell('Loading session dates...')
    const current=epoch
    window.addEventListener('builder-ready',()=>{if(epoch===current)safe(()=>switchTo(tab))()},{once:true})
    return
   }
   rebuild=optimizer.mount(panel,()=>({...portfolio.strategies[0],settings:request().settings}),submit,button)
  }else if(tab==='Versions'){
   panel.innerHTML='<div class="actions"><input id="vname" aria-label="Strategy name" placeholder="Strategy name" maxlength="80"></div>'
   button(panel.firstChild,'Save current version',async()=>{
    version=await send('save_strategy',{name:$('vname').value.trim(),request:request(),parent:version})
    tell('Saved in your local workspace.');await library()
   })
   await library()
  }else if(tab==='History'){
   const reportId=new URLSearchParams(location.search).get('report')
   if(reportId)await showRun(reportId)
   for(const r of await send('retrieve_backtest_history',{})){
    const row=line(new Date(r.created).toLocaleString()+' · '+r.ids.length+' runs · '+r.metric)
    button(row,'Open',()=>watch(r.record_id))
    if(r.base.portfolio.strategies.length===1&&!r.base.portfolio.strategies[0].cancel_at)button(row,'Load base',()=>apply(r.base))
   }
   if(!view.children.length)tell('No saved runs yet.')
  }else{
   const stats=await send('evaluation_dashboard',{})
   line(stats.run_count+' runs · '+stats.average_ms+' ms average · '+JSON.stringify(stats.statuses))
   for(const m of stats.models)line(m.model+' · '+m.latency_ms+' ms · '+(m.success?m.input_tokens+' in / '+m.output_tokens+' out · '+m.tokens_per_second+' tokens/s':'failed'))
   for(const r of stats.calls)line(r.tool+' · '+r.status+' · '+r.calls+' calls · '+r.avg_ms+' ms average')
   tell('Workspace audit · Signed-in account')
  }
 }

 let pending=new URLSearchParams(location.search).has('draft')?sessionStorage.getItem('z.idea'):''
 window.openWorkspacePanel=name=>safe(async()=>{
  if($('instruction'))pending=$('instruction').value
  if(['Manual','Market','Chain','Paper','Algo'].includes(name)){clearTimeout(timer);epoch++;rebuild=null;return}
  const loading=switchTo(name)
  if(name==='Draft'&&pending){
   $('instruction').value=pending
   sessionStorage.removeItem('z.idea')
  }
  await loading
 })()
})()
