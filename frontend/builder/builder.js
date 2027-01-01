const $=id=>document.getElementById(id)
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
let days=[], data=JSON.parse(localStorage.getItem('nifty.draft.v1.'+window.workspaceId)||'null')||{legs:['L1','L2'],lazy:[],next:3,'L2.option':'PE'}
const units={premium_points:'Premium points',premium_pct:'Premium %',underlying_points:'Spot points',underlying_pct:'Spot %'}
const methods={strike_offset:'Strike offset',closest:'Closest premium',at_least:'Premium ≥',at_most:'Premium ≤',premium_range:'Premium range',straddle_width:'Straddle width',atm_pct:'ATM %'}
function field(k,label,initial,type='number',min=0,max=''){
 const v=data[k]??=initial
 const attrs='data-key="'+esc(k)+'"'
 const control=typeof type==='object'?'<select '+attrs+'>'+Object.entries(type).map(([id,text])=>'<option value="'+esc(id)+'" '+(String(v)===id?'selected':'')+'>'+esc(text)+'</option>').join('')+'</select>':
 '<input '+attrs+' type="'+type+'" value="'+esc(v)+'" '+(type==='number'?'step="any" min="'+min+'" max="'+max+'"':'')+'>'
 return '<label>'+label+control+'</label>'
}
const grid=html=>'<div class="grid">'+html+'</div>'
function leg(id,lazy){
 const f=(k,...args)=>field(id+'.'+k,...args),get=k=>data[id+'.'+k]
 let base=f('side','Position','sell',{sell:'Sell',buy:'Buy'})+f('option','Option','CE',{CE:'Call · CE',PE:'Put · PE'})+f('lots','Lots','1','number',1)+f('method','Strike selection','strike_offset',methods)
 let strike={method:get('method')}
 switch(strike.method){
 case 'strike_offset':
  base+=f('kind','Strike type','ATM',{ATM:'ATM',ITM:'ITM',OTM:'OTM'})
  if(get('kind')!=='ATM')base+=f('steps','Steps',1,'number',1)
  strike.steps=get('kind')==='ATM'?0:Number(get('steps'))*(get('kind')==='ITM'?-1:1);break
 case 'premium_range':
  base+=f('low','Min ₹',80)+f('high','Max ₹',120)+f('pick','Pick','lowest',{lowest:'Lowest',highest:'Highest'})
  Object.assign(strike,{low:+get('low'),high:+get('high'),pick:get('pick')});break
 case 'atm_pct':case 'straddle_width':
  base+=f('factor',strike.method==='atm_pct'?'Signed %':'Signed factor',0.5,'number',-100)
  strike.signed_factor=+get('factor');break
 default:base+=f('value','Premium ₹',100);strike.value=+get('value')
 }
 let obj={id,side:get('side'),option:get('option'),lots:+get('lots'),strike}
 let risk='',advanced=''
 for(const key of ['stop','target']){
  const title=key==='stop'?'Stop loss':'Target'
  risk+=f(key,title,'off',{off:'Off',...units})
  if(get(key)==='off')continue
  risk+=f(key+'Val',title+' value',20)
  obj[key]={unit:get(key),value:+get(key+'Val')}
  if(key==='stop'&&get(key).startsWith('premium')){
   risk+=f('trail','Trail stop','off',{off:'Off',premium_points:'Points',premium_pct:'Premium %'})
   if(get('trail')!=='off'){
    risk+=f('every','Every move',10)+f('move','Move stop',5)
    obj.trail={unit:get('trail'),every:+get('every'),move_stop:+get('move')}
   }
  }
  let act=f(key+'Mode','After '+title.toLowerCase(),'off',{off:'No action',at_cost:'At cost',asap:'ASAP',repeat_entry:'Repeat entry rules',activate:'Activate lazy leg'})
  const mode=get(key+'Mode')
  if(mode!=='off'){
   act+=f(key+'Wait','Wait (min)',0)
   const a={mode,wait_minutes:+get(key+'Wait')}
   if(mode==='activate'){
    const ids=data.lazy.filter(x=>x!==id)
    act+=f(key+'Ref','Lazy leg','',{'':'Choose leg',...Object.fromEntries(ids.map(x=>[x,x]))})
    a.leg_ids=[get(key+'Ref')]
   }else{
    act+=f(key+'Count','Re-entries',1,'number',1,10)+f(key+'Reverse','Direction','same',{same:'Same',reverse:'Reverse'})
    Object.assign(a,{count:+get(key+'Count'),reverse:get(key+'Reverse')==='reverse'})
   }
   obj['on_'+key]=a
  }
  advanced+=grid(act)
 }
 let trigger=f('trigger','Entry condition','time',{time:'Scheduled',momentum:'Momentum',breakout:'Range breakout'})
 if(get('trigger')==='momentum'){
  trigger+=f('unit','Movement','premium_pct',units)+f('dir','Direction','up',{up:'Up',down:'Down'})+f('amount','Amount',5)
  obj.momentum={unit:get('unit'),direction:get('dir'),value:+get('amount')}
 }else if(get('trigger')==='breakout'){
  trigger+=f('until','Range ends','09:45','time')+f('source','Range source','option',{option:'Option',underlying:'Spot'})+f('edge','Break','high',{high:'High',low:'Low'})
  obj.breakout={until:get('until'),source:get('source'),edge:get('edge')}
 }
 const html='<article><div class="row leghead"><strong>'+(lazy?'Lazy leg ':'Leg ')+id+'</strong><b class="'+obj.side+'">'+obj.side+' '+obj.option+'</b><span class="tag">'+obj.lots*65+' units</span><button class="right" data-copy="'+id+'">Duplicate</button><button class="remove" data-remove="'+id+'">Remove</button></div>'+grid(base)+'<div style="height:12px"></div>'+grid(risk)+'<details id="rules'+id+'"><summary>Entry conditions & re-entry · '+esc(get('trigger'))+'</summary>'+grid(trigger)+advanced+'</details></article>'
 return {html,obj}
}
let portfolio
function render(refresh=true){
 const expanded=[...document.querySelectorAll('#form details[open]')].map(x=>x.id)
 const options=Object.fromEntries(days.map(d=>[d,d]))
 const session=field('start','First expiry',days[0],options)+field('end','Last expiry',days[0],options)+field('entry','Entry · IST','09:35','time')+field('exit','Exit · IST','15:14','time')+field('square','Square off','partial',{partial:'Partial',complete:'Complete'})
 let settings=field('be','Break-even on SL','off',{off:'Off',all:'All legs',stop_legs:'Legs with SL'})+field('cut','Re-entry cutoff','','time')+field('monitor','Stop monitoring','','time')+field('loss','Max loss ₹',0)+field('profit','Max profit ₹',0)
 const costs=field('slippage','Slippage per fill %',0)+field('brokerage','Brokerage / order ₹',0)+field('paths','Monte Carlo paths',1000,{500:'500',1000:'1,000',5000:'5,000',10000:'10,000'})
 let trailing=field('mtmMode','Strategy trailing','off',{off:'Off',lock:'Lock profit',trail:'Trail stop',both:'Lock & trail'})
 const lock=['lock','both'].includes(data.mtmMode),trail=['trail','both'].includes(data.mtmMode)
 if(lock)trailing+=field('trigger','Activate at ₹',3000)+field('locked','Lock profit ₹',1500)
 if(trail)trailing+=field('every','Each gain ₹',1000)+field('raise','Raise stop ₹',500)
 const main=data.legs.map(i=>leg(i,false)),lazy=data.lazy.map(i=>leg(i,true))
 const strategy={id:'S1',entry:data.entry,exit:data.exit,square_off:data.square,breakeven:data.be,legs:main.map(x=>x.obj),lazy:lazy.map(x=>x.obj),basket:{}}
 if(data.cut)strategy.no_reentry_after=data.cut
 if(data.monitor)strategy.stop_monitoring_after=data.monitor
 if(+data.loss)strategy.basket.stop={unit:'inr',value:+data.loss}
 if(+data.profit)strategy.basket.target={unit:'inr',value:+data.profit}
 if(lock)strategy.basket.profit_lock={trigger_inr:+data.trigger,lock_inr:+data.locked}
 if(trail)strategy.basket.trail={every_inr:+data.every,move_stop_inr:+data.raise}
 portfolio={version:'1.0',underlying:'NIFTY',dte:0,items:[{strategy_id:'S1'}],strategies:[strategy]}
 if(refresh)$('form').innerHTML=
 '<div class="workspace"><section><div class="row"><h2>Trading session</h2><span class="tag">NIFTY · Weekly</span></div>'+grid(session)+'</section>'+
 '<div class="row group"><h2>Strategy legs</h2><span class="muted">'+main.length+' / 10</span><button data-add="lazy" class="right">+ Lazy leg</button><button data-add="legs" class="light">+ Main leg</button></div>'+
 [...main,...lazy].map(x=>x.html).join('')+
 '<p class="hint">Link lazy legs to a stop or target under Entry conditions. Re-entry starts at the next minute or after your chosen delay.</p></div>'+
 '<aside><section><h2>Strategy risk</h2>'+grid(settings)+grid(trailing)+'<p class="hint">Set either limit to zero to disable it. Limits apply to combined P&L before fees. Trailing requires a stop or a profit lock.</p></section>'+
 '<section><h2>Execution & analysis</h2>'+grid(costs)+'<details id="assumptions"><summary>Costs & margin</summary><p class="hint">Current NSE charges apply across all dates. Each fill counts as an order. Paired short calls and puts share margin of ₹2,20,000 per lot on expiry days and ₹1,90,000 otherwise.</p></details></section></aside>'+
 '<div class="strip"><p>Observed minute opens · Net results after slippage and fees</p><button id="run2" class="primary right">Run backtest →</button></div>'
 expanded.forEach(id=>{if($(id))$(id).open=true})
 $('json').textContent=JSON.stringify(portfolio,null,2)
 if(typeof document.dispatchEvent==='function')document.dispatchEvent(new Event('builder-change'))
 $('resultsLink').hidden=true; $('results').innerHTML='';$('message').textContent=''
}
$('form').oninput=e=>{
 const el=e.target,k=el.dataset.key
 if(!k)return
 data[k]=el.type==='number'?Number(el.value):el.value
 if(k==='start'&&data.end<data.start)data.end=data.start
 if(k.endsWith('.lots'))el.closest('article').querySelector('.tag').textContent=data[k]*65+' units'
 render(el.tagName==='SELECT')
}
$('form').onclick=e=>{
 const {remove,copy}=e.target.dataset
 const add=copy?(data.lazy.includes(copy)?'lazy':'legs'):e.target.dataset.add
 if(add){
  if(data[add].length>=(add==='legs'?10:20))return
  const prefix=add==='legs'?'L':'A'
  const num=Math.max(0,...Object.keys(data).map(k=>k.match(new RegExp('^'+prefix+'([0-9]+)[.]'))?.[1]||0),...data[add].map(x=>Number(x.slice(1))))+1
  const id=prefix+num
  if(copy)for(const key of Object.keys(data))if(key.startsWith(copy+'.'))data[id+key.slice(copy.length)]=structuredClone(data[key])
  data.next=Math.max(data.next||1,num+1)
  data[add].push(id)
 }else if(remove){
  if(data.legs.length===1&&data.legs.includes(remove))return
  for(const key of ['legs','lazy'])data[key]=data[key].filter(x=>x!==remove)
 }else if(e.target.id==='run2')return run()
 else return
 render()
}
window.versionNamePrompt=initial=>new Promise(resolve=>{
 const dialog=$('saveVersion')
 dialog.returnValue='cancel'
 $('versionName').value=initial
 dialog.onclose=()=>resolve(dialog.returnValue==='save'?$('versionName').value.trim():'')
 dialog.showModal()
 $('versionName').select()
})
window.goAlgo=id=>{sessionStorage.setItem('algo.version',id);location.hash='algo'}
$('save').onclick=async()=>{
 const name=await window.versionNamePrompt('NIFTY · '+data.entry)
 if(!name?.trim())return
 try{
  const response=await fetch('/api/ai/save_strategy',{method:'POST',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId},body:JSON.stringify({name:name.trim(),request:{start:data.start,end:data.end,portfolio,settings:{slippage_pct:+data.slippage,brokerage:+data.brokerage,paths:+data.paths}}})})
  const result=await response.json()
  if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Check the draft before saving.')
  localStorage.setItem('nifty.draft.v1.'+window.workspaceId,JSON.stringify(data))
  $('message').textContent='Saved to My strategies. '
  const deploy=document.createElement('button')
  deploy.textContent='Open Forward Test'
  deploy.onclick=()=>window.goAlgo(result)
  $('message').append(deploy)
 }catch(e){$('message').textContent=e.message}
}
function download(name,text){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text]));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500)
}
$('download').onclick=()=>download('strategy.json',$('json').textContent)
const money=x=>'₹'+x.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})
function table(rows){
 if(!rows.length)return '<p>No records</p>'
 return '<div class="scroll"><table><tr>'+Object.keys(rows[0]).map(k=>'<th>'+esc(k.replaceAll('_',' '))+'</th>').join('')+'</tr>'+rows.map(r=>'<tr>'+Object.entries(r).map(([k,v])=>k==='pnl'?'<td class="'+(v<0?'negative':'positive')+'">'+money(v)+'</td>':'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</table></div>'
}
async function run(){
 $('run').disabled=true;$('run2').disabled=true;$('form').inert=true
 $('resultsLink').hidden=true; $('results').innerHTML='';$('message').textContent='Running historical sessions…'
 try{
  const frozen=structuredClone({portfolio,start:data.start,end:data.end,settings:{slippage_pct:+data.slippage,brokerage:+data.brokerage,paths:+data.paths}})
  const response=await fetch('/api/backtest',{method:'POST',headers:{'Content-Type':'application/json','X-Zentrix-Owner':window.workspaceId},body:JSON.stringify({start:data.start,end:data.end,portfolio,settings:{slippage_pct:+data.slippage,brokerage:+data.brokerage,paths:+data.paths}})})
  const result=await response.json()
  if(!response.ok)throw Error(Array.isArray(result.detail)?result.detail.map(x=>x.loc.join(' › ')+' — '+x.msg).join('\n'):result.detail)
  delete result.settings.capital
  showReport(result,frozen)
  window.reportGrid(frozen)
  $('resultsLink').hidden=false
  $('results').scrollIntoView()
 }catch(e){$('message').textContent=e.message;$('message').scrollIntoView()}
 finally{$('run').disabled=false;$('run2').disabled=false;$('form').inert=false}
}
$('run').onclick=run
fetch('/api/days').then(r=>r.json()).then(x=>{
 days=x
 if(!days.length)throw Error('No historical dates')
 const example=new URLSearchParams(location.search).get('example')==='straddle'
 if(example)data={legs:['L1','L2'],lazy:[],next:3,'L2.option':'PE',start:days[0],end:days.at(-1),slippage:0.1,brokerage:20}
 render()
 $('run').disabled=false
 window.dispatchEvent(new Event('builder-ready'))
 if(example)run()
}).catch(e=>$('message').textContent=e.message)


