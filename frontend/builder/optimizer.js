const optimizer=(()=>{
 const names={entry:'Entry time',exit:'Exit time',lots:'Lots',stop:'Stop loss',target:'Target',
  'strike.steps':'Strike offset','strike.value':'Premium ₹','strike.low':'Premium low ₹','strike.high':'Premium high ₹',
  'strike.signed_factor':'Strike factor','trail.every':'Trail interval','trail.move_stop':'Trail move',
  'on_stop.count':'SL re-entries','on_target.count':'Target re-entries','on_stop.wait_minutes':'SL delay (min)',
  'on_target.wait_minutes':'Target delay (min)','momentum.value':'Momentum','breakout.until':'Range end',
  'basket.stop':'Overall SL ₹','basket.target':'Overall target ₹','basket.profit_lock.trigger_inr':'Lock trigger ₹',
  'basket.profit_lock.lock_inr':'Locked profit ₹','basket.trail.every_inr':'Trail interval ₹','basket.trail.move_stop_inr':'Trail move ₹',
  no_reentry_after:'Re-entry cutoff',stop_monitoring_after:'Monitoring cutoff'}
 Object.assign(names,{strike:'Strike type',side:'Position',option:'Option',square_off:'Square off',breakeven:'Break-even',
 'on_stop':'After SL','on_target':'After target','on_stop.mode':'SL re-entry mode','on_target.mode':'Target re-entry mode','on_stop.reverse':'SL reverse','on_target.reverse':'Target reverse',
 'momentum.direction':'Momentum direction','breakout.source':'RBO source','breakout.edge':'RBO edge',
 'settings.slippage_pct':'Slippage %','settings.brokerage':'Brokerage / order','settings.paths':'Monte Carlo paths'})
 const labels={premium_pct:'premium %',premium_points:'premium pts',underlying_pct:'spot %',underlying_points:'spot pts',inr:'₹'}
 const metrics={net:'Total return ₹',max_dd:'Max DD ₹',win_rate:'Win %',expectancy:'Expectancy',profit_factor:'Profit factor',return_dd:'R/MDD'}
 const timeValue=t=>Number(t.slice(0,2))*60+Number(t.slice(3))
 const fmt=n=>String(n).padStart(2,'0')
 function range(spec,start,end,step){
  const number=v=>{
   if(!/^-?\d+(?:\.\d{1,4})?$/.test(v)||Math.abs(+v)>1e7)throw Error('Enter a number with up to four decimals.')
   return Math.round(+v*10000)
  }
  const convert=v=>{
   if(!spec.time)return number(v)
   if(!/^\d\d:\d\d$/.test(v)||v<'09:15'||v>'15:30'||+v.slice(3)>59)throw Error('Use times between 09:15 and 15:30.')
   return timeValue(v)*10000
  }
  const a=convert(start),b=convert(end),d=number(step)
  if(d<=0||b<a)throw Error('End must be at least start. Step must be positive.')
  if((spec.time||spec.integer)&&[a,b,d].some(n=>n%10000))throw Error('Use whole numbers for this range.')
  if(a<spec.min*10000||b>spec.max*10000)throw Error('Range outside the allowed limits for '+spec.label+'.')
  const count=Math.floor((b-a)/d)+1
  const value=i=>{
   const n=(a+d*i)/10000
   return spec.time?fmt(Math.floor(n/60))+':'+fmt(n%60):spec.unit?{unit:spec.unit,value:n}:n
  }
  return {count,value}
 }
 function options(cfg,settings={}){
  const groups={}
  function add(id,label,obj){
   const fields=[]
   groups[id]={label,fields}
   function field(key,initial,step=5,opts={}){
    if(initial==null)return
    const path=(id?id+'.':'')+key
    fields.push({path,label:names[key]+(opts.suffix?' · '+opts.suffix:''),initial,step,min:0.0001,max:1e7,...opts})
   }
   if(!id){
    for(const k of ['entry','exit','no_reentry_after','stop_monitoring_after'])field(k,obj[k]??obj.exit,5,{time:true})
    field('square_off',obj.square_off||'partial',1,{choices:['partial','complete']})
    field('breakeven',obj.breakeven||'off',1,{choices:['off','all','stop_legs']})
    for(const k of ['brokerage','slippage_pct','paths'])field('settings.'+k,settings[k],1,{min:0,integer:k==='paths'})
    for(const k of ['stop','target'])field('basket.'+k,obj.basket[k]?.value??1000,500,{unit:'inr'})
    for(const k of ['profit_lock','trail'])for(const [key,v] of Object.entries(obj.basket[k]||{}))
     field('basket.'+k+'.'+key,v,100)
    return
   }
   for(const key of ['stop','target']){
    const current=obj[key]
    for(const unit of [...new Set([current?.unit,...Object.keys(labels)])].filter(u=>u&&u!=='inr'))
     field(key,current?.value??(key==='stop'?20:40),5,{unit,suffix:labels[unit]})
    const a=obj['on_'+key]
    field('on_'+key+'.count',a?.count,1,{integer:true,max:10})
    field('on_'+key+'.wait_minutes',a?.wait_minutes,1,{integer:true,min:0})
   }
   field('side',obj.side,1,{choices:['buy','sell']})
   field('option',obj.option,1,{choices:['CE','PE']})
   field('strike',scalar(obj.strike),1,{strike:true})
   for(const key of ['on_stop','on_target']){
    const a=obj[key]
    if(!a)field(key,'asap',1,{action:true})
    if(a&&a.mode!=='activate'){
     field(key+'.mode',a.mode,1,{choices:['asap','at_cost','repeat_entry']})
     field(key+'.reverse',String(a.reverse),1,{choices:['true','false']})
    }
   }
   field('momentum.direction',obj.momentum?.direction,1,{choices:['up','down']})
   field('breakout.edge',obj.breakout?.edge,1,{choices:['high','low']})
   field('breakout.source',obj.breakout?.source,1,{choices:['option','underlying']})
   field('lots',obj.lots,1,{integer:true,max:1000})
   field('strike.steps',obj.strike.steps,1,{integer:true,min:-100,max:100,suffix:'− ITM / + OTM'})
   for(const key of ['value','low','high','signed_factor'])
    field('strike.'+key,obj.strike[key],key==='signed_factor'?0.1:5,{min:key==='signed_factor'?-100:0.0001})
   for(const key of ['every','move_stop'])field('trail.'+key,obj.trail?.[key],1,{suffix:labels[obj.trail?.unit]})
   field('momentum.value',obj.momentum?.value,1,{suffix:labels[obj.momentum?.unit]})
   field('breakout.until',obj.breakout?.until,5,{time:true})
  }
  add('','Strategy',cfg)
  for(const l of [...cfg.legs,...cfg.lazy])add(l.id,l.id+' · '+l.side.toUpperCase()+' '+l.option+(cfg.lazy.includes(l)?' · lazy':''),l)
  return groups
 }
 function element(parent,tag,text){
  const el=document.createElement(tag);if(text!=null)el.textContent=text;parent.append(el);return el
 }
 function select(parent,entries,name){
  const el=element(parent,'select');el.setAttribute('aria-label',name)
  for(const [value,label] of entries)el.add(new Option(label,value))
  return el
 }
 function values(spec,text){
  const tokens=text.split(',').map(v=>v.trim())
  if(tokens.some(v=>!v))throw Error('Enter comma-separated values for '+spec.label+'.')
  const result=tokens.map(v=>{
   if(spec.action){
    if(v.toLowerCase()==='off')return null
    const m=/^(reverse )?(asap|re-asap|at cost|repeat entry rules|repeat)(?:\s+x?(\d+))?(?:\s+wait\s+(\d+))?$/i.exec(v)
    if(!m||+(m[3]||1)>10||+(m[3]||1)<1)throw Error('Use off, asap 2, reverse at cost 1 or repeat 2 wait 3. Enable the matching SL or target.')
    return {mode:m[2].toLowerCase().includes('asap')?'asap':m[2].toLowerCase()==='at cost'?'at_cost':'repeat_entry',reverse:!!m[1],count:+(m[3]||1),wait_minutes:+(m[4]||0)}
   }
   if(spec.strike){
    const m=/^(atm|otm|itm)\s*(\d*)$/i.exec(v)
    if(m&&((m[1].toLowerCase()==='atm'&&!m[2])||(m[1].toLowerCase()!=='atm'&&+m[2]>0&&+m[2]<=100)))
     return {method:'strike_offset',steps:m[2]?Number(m[2])*(m[1].toLowerCase()==='itm'?-1:1):0}
    const price=/^(closest|at least|at most)\s+(\d+(?:\.\d+)?)$/i.exec(v)
    if(price&&+price[2]>0)return {method:price[1].toLowerCase().replace(' ','_'),value:+price[2]}
    throw Error('Use ATM, OTM1, ITM2, closest 100, at least 80 or at most 120.')
   }
   if(spec.choices){
    const choice=spec.choices.find(x=>x.toLowerCase()===v.toLowerCase().replace(/[ -]/g,'_'))
    if(!choice)throw Error('Choose from '+spec.choices.join(', ')+'.')
    return ['true','false'].includes(choice)?choice==='true':choice
   }
   if(spec.time)v=v.padStart(5,'0')
   if(spec.unit?.endsWith('_pct'))v=v.replace(/%$/,'').trim()
   return range(spec,v,v,'1').value(0)
  })
  return [...new Map(result.map(v=>[JSON.stringify(v),v])).values()]
 }
 function mount(panel,getConfig,submit,button,inline=false){
  panel.innerHTML='<div class="opt-title"><strong>Combinations</strong><span aria-live="polite"></span></div><div class="opt-rows"></div><div class="actions"></div><small>Separate values with commas. Duplicate values count once. Up to 8 parameters and 100 runs. Enable advanced rules in the builder to vary their settings.</small>'
  const rows=panel.querySelector('.opt-rows'),bar=panel.querySelector('.actions'),total=panel.querySelector('span')
  let groups=options(getConfig(),getConfig().settings),busy=false
  const add=button(bar,'+ Add parameter',()=>insert())
  const metric=select(bar,Object.entries(metrics),'Rank by')
  const run=button(bar,'Run combinations',async()=>{
   const grid=calculate()
   if(!grid||busy)return
   busy=true;run.disabled=true
   try{await submit(grid,metric.value)}finally{busy=false;calculate()}
  })
  run.className='primary'
  button(bar,'Run current strategy',()=>submit(null))
  function calculate(){
   run.disabled=true;add.disabled=rows.children.length>=8
   try{
    if(!rows.children.length)throw Error('Add a parameter to start.')
    const ranges=new Map()
    let n=1n
    const factors=[]
    for(const row of rows.children){
     const [scope,param,input]=row.querySelectorAll('select,input')
     const spec=groups[scope.value]?.fields.find(f=>f.path+'|'+(f.unit||'')===param.value)
     if(!spec)throw Error('Choose a parameter for each leg.')
     if(ranges.has(spec.path))throw Error('Choose each leg parameter only once.')
     for(const k of ranges.keys())if(k.startsWith(spec.path+'.')||spec.path.startsWith(k+'.'))throw Error('Choose either strike type or its individual settings.')
     const r=values(spec,input.value)
     row.querySelector('small').textContent=r.length+' unique'
     ranges.set(spec.path,r);n*=BigInt(r.length);factors.push(r.length)
    }
    total.textContent=(factors.length>1?factors.join(' × ')+' = ':'')+n.toLocaleString('en-IN')+' combination'+(n===1n?'':'s')
    total.classList.toggle('negative',n>100n)
    if(n>100n){total.textContent+=' · limit 100';return}
    const grid=Object.fromEntries(ranges)
    const cfg=getConfig()
    for(const l of [...cfg.legs,...cfg.lazy])for(const event of ['stop','target']){
     if(grid[l.id+'.on_'+event]?.some(Boolean)&&!l[event]&&!grid[l.id+'.'+event])
      throw Error('Add '+l.id+' '+event+' before testing its re-entry rules.')
    }
    if((grid.entry||[cfg.entry]).some(a=>(grid.exit||[cfg.exit]).some(b=>a>=b)))throw Error('Every entry must precede every exit.')
    run.disabled=busy
    return grid
   }catch(e){total.classList.add('negative');total.textContent=e.message}
  }
  function insert(preset){
   const row=element(rows,'div');row.className='opt-row'
   const label=name=>element(row,'label',name)
   const scope=select(label('Scope'),Object.entries(groups).map(([k,g])=>[k,g.label]),'Scope')
   const param=select(label('Parameter'),[],'Parameter')
   const input=element(label('Values · comma separated'),'input');input.maxLength=1200
   const size=element(row,'small')
   const remove=button(row,'×',()=>{row.remove();calculate()})
   remove.setAttribute('aria-label','Remove parameter')
   const taken=[...rows.children].slice(0,-1).map(r=>r.querySelectorAll('select')[1].value.split('|')[0])
   scope.value=Object.keys(groups).find(k=>k&&!taken.includes(k+'.stop'))||''
   function reset(){
    const f=groups[scope.value].fields[param.selectedIndex]
    input.value=f.action?'off, asap 1, reverse at cost 2':f.strike?'ATM, OTM1, ITM1':f.choices?f.choices.join(', '):f.unit&&scope.value?[0,1,2].map(i=>Number((+f.initial+i*f.step).toFixed(4))).join(', '):f.initial
    if(inline)input.value=f.action?'off':f.initial
    input.placeholder=f.time?'09:20, 09:30, 09:45':f.strike?'ATM, OTM1, closest 100':f.choices?.join(', ')||'10, 15, 20'
    calculate()
   }
   scope.onchange=()=>{
    param.replaceChildren()
    const fields=groups[scope.value].fields
    for(const f of fields)param.add(new Option(f.label,f.path+'|'+(f.unit||'')))
    param.selectedIndex=Math.max(0,fields.findIndex(f=>!taken.includes(f.path)))
    reset()
   }
   param.onchange=reset
   row.oninput=e=>{if(e.target.tagName==='INPUT'){size.textContent='';calculate()}}
   if(preset)scope.value=preset.scope
   scope.onchange()
   if(preset){param.selectedIndex=preset.index;reset()}
  }
  if(inline){
   const shortcuts=document.createElement('div')
   panel.prepend(shortcuts)
   for(const [scope,g] of Object.entries(groups)){
    const line=element(shortcuts,'div');line.className='baseLeg'
    element(line,'strong',g.label+' ')
    g.fields.forEach((f,index)=>{
     const key=f.path.slice(scope?scope.length+1:0)
     const leg=scope?[...getConfig().legs,...getConfig().lazy].find(x=>x.id===scope):getConfig()
     if(!['entry','exit','strike','lots','stop','target'].includes(key))return
     if(f.unit&&f.unit!==(leg[key]?.unit||'premium_pct'))return
     const current=leg[key]==null?'Off':f.initial
     button(line,f.label+' '+current,()=>{
      if(rows.children.length<8)insert({scope,index})
     })
    })
   }
   calculate()
  }else insert()
  return ()=>{groups=options(getConfig(),getConfig().settings);rows.replaceChildren();insert()}
 }
 function title(k){
  const parts=k.split('.'),id=/^(all|[LA]\d+)$/.test(parts[0])?parts.shift():''
  return (id?id+' · ':'')+(names[parts.join('.')]||names[parts.slice(0,-1).join('.')]||parts.join(' '))
 }
 function scalar(x){
  if(x?.mode)return (x.reverse?'reverse ':'')+x.mode+' × '+x.count+(x.wait_minutes?' wait '+x.wait_minutes:'')
  if(x?.method==='strike_offset')return !x.steps?'ATM':(x.steps<0?'ITM':'OTM')+Math.abs(x.steps)
  if(x?.method)return x.method.replaceAll('_',' ')+' '+(x.value??x.signed_factor??[x.low,x.high,x.pick].join(' '))
  return x&&typeof x==='object'?x.value??x.steps??x.mode??Object.values(x).join(' / '):x}
 function compare(a,b,direction){
  if(a==null||b==null)return a==null?(b==null?0:1):-1
  return direction*(typeof a==='number'&&typeof b==='number'?a-b:String(a).localeCompare(String(b),undefined,{numeric:true}))
 }
 function filterRows(rows,filters){
  return rows.filter(r=>Object.entries(filters).every(([key,v])=>{
   if(v===''||v==null)return true
   const x=r.metrics?.[key]
   return x!=null&&(key==='max_dd'?x<=Number(v):x>=Number(v))
  }))
 }
 const sorting=new Map()
 function table(parent,s,controls){
  const filters={},inputs=[]
  const box=element(parent,'div');box.className='comboFilters'
  const preset=select(box,[['','Sort results'],['return_dd','Highest R/MDD'],['net','Highest return'],['max_dd','Lowest drawdown'],['expectancy','Highest expectancy'],['win_rate','Highest win rate'],['profit_factor','Highest profit factor']],'Quick sort')
  const summary=element(parent,'div');summary.className='comboSummary'
  const scroll=element(parent,'div');scroll.className='comboScroll'
  const t=element(scroll,'table'),head=t.createTHead().insertRow(),body=t.createTBody()
  const paths=[...new Set(s.rows.flatMap(r=>Object.keys(r.changes)))]
  const cols=paths.map(k=>{
   const unit=s.rows[0]?.changes[k]?.unit
   return [k,title(k)+(unit?' · '+labels[unit]:''),r=>r.changes[k]===null?'Off':scalar(r.changes[k])]
  })
  cols.push(['state','Status',r=>r.error||r.status],['sessions','Sessions',r=>r.metrics?.sessions])
  for(const [k,label] of Object.entries(metrics))cols.push([k,label,r=>r.metrics?.[k],['net','max_dd','expectancy'].includes(k)?rupee:null])
  for(const [key,name] of Object.entries({wins:'Win days',losses:'Loss days',worst:'Worst day ₹',best:'Best day ₹',recovery_days:'Recovery days',underwater_days:'Days underwater',orders:'Orders',charges:'Charges ₹'}))
   if(s.rows.some(r=>r.metrics?.[key]!=null))cols.push([key,name,r=>r.metrics?.[key]])
  cols.push(['elapsed','Time (ms)',r=>r.elapsed_ms])
  let [sort,dir]=sorting.get(s.job_id)||[s.metric,s.metric==='max_dd'?1:-1]
  if(s.done){
   for(const k of ['net','max_dd','return_dd','expectancy','win_rate','profit_factor']){
    const label=element(box,'label',(k==='max_dd'?'Max drawdown ₹':'Min '+metrics[k]))
    const inp=element(label,'input');inp.type='number';inp.step='any';inp.placeholder='Any'
    inputs.push(inp)
    inp.oninput=()=>{filters[k]=inp.value;draw()}
   }
   element(box,'button','Clear filters').onclick=()=>{inputs.forEach(el=>el.value='');for(const k in filters)delete filters[k];draw()}
  }else box.hidden=true
  preset.onchange=()=>{if(preset.value){sort=preset.value;dir=sort==='max_dd'?1:-1;sorting.set(s.job_id,[sort,dir]);draw()}}
  function draw(){
   head.replaceChildren();body.replaceChildren()
   for(const [k,label] of cols){
    const th=element(head,'th'),btn=element(th,'button',label+(k===sort?(dir===1?' ↑':' ↓'):' ↕'))
    th.setAttribute('aria-sort',k===sort?(dir===1?'ascending':'descending'):'none')
    btn.onclick=()=>{preset.value='';dir=k===sort?-dir:1;sort=k;sorting.set(s.job_id,[sort,dir]);draw()}
   }
   element(head,'th','Actions')
   const get=cols.find(c=>c[0]===sort)[2]
   const rows=filterRows(s.rows,filters)
   const measured=rows.filter(r=>r.metrics?.sessions)
   summary.replaceChildren()
   element(summary,'strong',rows.length+' of '+s.rows.length+' shown')
   if(s.done&&measured.length){
    const best=(k,d)=>[...measured].sort((a,b)=>compare(a.metrics[k],b.metrics[k],d))[0]
    const high=best('net',-1),low=best('max_dd',1),ratio=best('return_dd',-1)
    const describe=r=>paths.map(k=>title(k)+' '+scalar(r.changes[k])).join(' · ')
    const profitable=measured.filter(r=>r.metrics.net>0).length
    element(summary,'p',profitable+' of '+measured.length+' measured runs were profitable. Highest net return '+rupee(high.metrics.net)+' at '+high.metrics.win_rate+'% win rate, with '+rupee(high.metrics.max_dd)+' max drawdown. '+describe(high))
    element(summary,'p','Lowest drawdown '+rupee(low.metrics.max_dd)+' · net '+rupee(low.metrics.net)+'. '+describe(low))
    if(ratio.metrics.return_dd!=null)element(summary,'p','Highest R/MDD '+ratio.metrics.return_dd+' · expectancy '+rupee(ratio.metrics.expectancy)+' per session. '+describe(ratio))
    else element(summary,'p','R/MDD is undefined when maximum drawdown is zero.')
    if(measured.some(r=>r.metrics.sessions<2))element(summary,'small','Single-session samples cannot establish consistency.')
   }else if(s.done)element(summary,'p','No measured runs match these filters.')
   for(const r of rows.sort((a,b)=>compare(get(a),get(b),dir))){
    const tr=body.insertRow()
    for(const [k,,read,format] of cols){
     const v=read(r),cell=tr.insertCell()
     cell.textContent=v==null?'—':format?format(v):v
     if(k==='net')cell.className=v<0?'negative':'positive'
    }
    controls(tr.insertCell(),r)
   }
  }
  draw()
 }
 return {mount,table,range,values,options,compare,title,filterRows}
})()
if(typeof module!=='undefined')module.exports=optimizer
