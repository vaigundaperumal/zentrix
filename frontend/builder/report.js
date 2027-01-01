const rupee=v=>v==null?'—':new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2,minimumFractionDigits:0}).format(v||0)
const tone=v=>v<0?'negative':v>0?'positive':''
const months='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')
function stats(items){
 return '<dl>'+items.map(([k,v,detail='',cls=''])=>'<div><dt>'+k+'</dt><dd class="'+cls+'">'+v+'</dd><small>'+detail+'</small></div>').join('')+'</dl>'
}
const plots=[]
function graph(title,values,dates,color,band=null){
 const left=100,right=978,top=16,bottom=222
 const all=band?[...band[0],...band[2]]:values
 let lo=Math.min(...all),hi=Math.max(...all)
 if(lo===hi){hi+=1;lo-=1}
 const x=i=>left+(right-left)*i/(values.length-1)
 const y=v=>top+(hi-v)*(bottom-top)/(hi-lo)
 const points=arr=>arr.map((v,i)=>x(i)+','+y(v))
 let svg='<svg viewBox="0 0 1000 258" role="img" aria-label="'+title+'">'
 for(let i=0;i<=5;i++){
  const n=hi-(hi-lo)*i/5
  svg+='<line x1="100" x2="978" y1="'+y(n)+'" y2="'+y(n)+'"/><text text-anchor="end" x="89" y="'+(y(n)+4)+'">'+rupee(Math.round(n))+'</text>'
 }
 const intervals=Math.min(7,values.length-1)
 for(let j=0;j<=intervals;j++){
  const i=Math.round(j*(values.length-1)/intervals)
  svg+='<line x1="'+x(i)+'" x2="'+x(i)+'" y1="16" y2="222"/><text text-anchor="'+(j===intervals?'end':j?'middle':'start')+'" x="'+x(i)+'" y="245">'+dates[i]+'</text>'
 }
 if(band)svg+='<polygon opacity=".12" fill="'+color+'" points="'+[...points(band[0]),...points(band[2]).reverse()].join(' ')+'"/>'
 else{
  const id='curve-fill-'+plots.length
  const dd=title==='Drawdown', baseline=dd?y(0):bottom
  svg+='<defs><linearGradient id="'+id+'" x1="0" x2="0" y1="'+(dd?'100%':'0%')+'" y2="'+(dd?'0%':'100%')+'"><stop stop-color="'+color+'" stop-opacity=".42"/><stop offset="100%" stop-color="'+color+'" stop-opacity=".035"/></linearGradient></defs>'
  svg+='<polygon fill="url(#'+id+')" points="'+[...points(values),right+','+baseline,left+','+baseline].join(' ')+'"/>'
 }
 svg+='<polyline points="'+points(values).join(' ')+'" fill="none" stroke="'+color+'" stroke-width="2.3" stroke-linejoin="round"/>'
 svg+='<g visibility="hidden"><line y1="16" y2="222" style="stroke:#364661;stroke-dasharray:4 3"/><circle r="4" fill="'+color+'" stroke="white"/></g></svg>'
 plots.push({values,dates,x,y,left,right})
 return '<div class="chart"><h2>'+title+'</h2><div class="plot"><div class="canvas">'+svg+'<output hidden></output></div></div></div>'
}
function bindPlots(){
 document.querySelectorAll('#results .canvas').forEach((el,j)=>{
  const {values,dates,x,y,left,right}=plots[j]
  const svg=el.querySelector('svg'),marker=el.querySelector('g'),tip=el.querySelector('output')
  el.onpointermove=e=>{
   const rect=svg.getBoundingClientRect(),u=(e.clientX-rect.left)*1000/rect.width
   const i=Math.round(Math.max(0,Math.min(1,(u-left)/(right-left)))*(values.length-1))
   marker.setAttribute('visibility','visible')
   marker.setAttribute('transform','translate('+x(i)+' 0)')
   marker.querySelector('circle').setAttribute('cy',y(values[i]))
   tip.textContent=dates[i]+'   '+rupee(values[i])
   tip.hidden=false
   const px=x(i)*rect.width/1000,py=y(values[i])*rect.height/258
   tip.style.left=(px+tip.offsetWidth+14<rect.width?px+10:px-tip.offsetWidth-10)+'px'
   tip.style.top=Math.max(0,Math.min(rect.height-tip.offsetHeight,py-18))+'px'
  }
  el.onpointerleave=()=>{marker.setAttribute('visibility','hidden');tip.hidden=true}
 })
}
function calendar(r){
 let all=[],body=''
 const cell=v=>'<td title="'+rupee(v)+'" class="heat '+tone(v)+'">'+(Math.round(v)||0).toLocaleString('en-IN')+'</td>'
 for(const [year,a] of Object.entries(r.annual)){
  body+='<tr><th>'+year+'</th>'
  months.forEach((m,i)=>{
   const v=a.months[i+1]
   if(v!=null)all.push([m+' '+year,v])
   body+=v==null?'<td>—</td>':cell(v)
  })
  body+=cell(a.total)+cell(-a.max_dd)+'<td>'+a.decline_days+'<small>'+(a.trough?a.peak+' – '+a.trough:'')+'</small></td><td>'+(a.max_dd?(a.total/a.max_dd).toFixed(2):'—')+'</td></tr>'
 }
 all.sort((a,b)=>b[1]-a[1])
 const metric=(k,[month,v])=>[k,rupee(v),month,tone(v)]
 return '<section><h2>Year-wise returns</h2>'+stats([metric('Best month',all[0]),metric('Worst month',all.at(-1)),['Average monthly result',rupee(r.net/all.length),'',tone(r.net)]])+
 '<div class="scroll"><table class="months"><thead><tr>'+['Year',...months,'Total','Max drawdown','Days for MDD','R / MDD'].map(m=>'<th>'+m+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div><p class="hint">Net ₹, rounded to the nearest rupee. Hover for exact amounts. Annual drawdown resets in January. A dash means no data.</p></section>'
}
function aggregate(r,n){
 const rows=[
 ['Overall profit',rupee(r.net),tone(r.net)],['Trades (sessions)',r.orders/2+' ('+n+')'],['Average profit per session',rupee(r.expectancy)],
 ['Winning sessions',r.wins+' · '+r.win_rate+'%'],['Losing sessions',r.losses+' · '+(100*r.losses/n).toFixed(2)+'%'],['Flat sessions',r.flat],
 ['Average win',rupee(r.avg_win),'positive'],['Average loss',rupee(r.avg_loss),'negative'],
 ['Maximum daily profit',rupee(Math.max(0,r.best)),'positive'],['Maximum daily loss',rupee(Math.min(0,r.worst)),'negative'],
 ['Max drawdown',rupee(-r.max_dd),'negative'],['Peak to low',r.decline_days+' days'],
 ['Recovery from low',r.recovered?r.recovery_days+' days':r.max_dd?'Unrecovered':'—'],
 ['Return / max drawdown',r.max_dd?(r.net/r.max_dd).toFixed(2):'—'],
 ['Reward / risk',r.reward_risk??'—'],['Daily expectancy',rupee(r.expectancy)],['Peak short margin',rupee(r.margin)]]
 return '<table class="summary"><thead><tr><th>Statistic</th><th>Aggregate</th></tr></thead><tbody>'+rows.map(([key,v,c])=>'<tr><td>'+key+'</td><td class="'+(c||'')+'">'+v+'</td></tr>').join('')+'</tbody></table>'
}
function showReport(result,windowDates=data){
 const {report:r,settings,results}=result
 $('message').textContent=''
 plots.length=0
 const trades=results.flatMap(row=>row.trades)
 let html='<div class="row reportHead"><h2>Backtest</h2><span>'+esc(windowDates.start)+' – '+esc(windowDates.end)+' · '+results.length+' sessions</span><button class="right" id="report">Download report</button></div>'
 if(!r){
  $('results').innerHTML='<section>No complete sessions for this strategy. Check dates and required quotes.</section>'
  return
 }
 Object.assign(r,marginFor(trades,portfolio.dte))
 const dates=['Start',...r.curve.map(x=>x.day)]
 html+='<section class="charts">'+
 graph('Equity curve · cumulative net P&L',[0,...r.curve.map(p=>p.cumulative)],dates,'#009866')+
 graph('Drawdown',[0,...r.curve.map(p=>p.drawdown)],dates,'#db5456')+
 '<p class="hint">End-of-session values in ₹. '+(r.trough?'Peak '+r.peak+' → low '+r.trough+'. '+(r.recovered?'Recovered '+r.recovered+' ('+r.underwater_days+' calendar days from peak).':'Prior peak not regained.'):'')+'</p>'+
 '<p class="hint">Peak short margin · '+r.peak_short_lots+(r.peak_short_lots===1?' lot × ':' lots × ')+rupee(r.per_lot)+'. Paired short calls and puts share margin.</p></section>'
 html+='<section><h2>Statistics</h2>'+aggregate(r,results.length)+'</section>'
 html+='<section><div class="row"><h2>Trades</h2><select id="tradeKey" aria-label="Sort trades by"><option value="date">Date</option><option value="pnl">P&L</option></select><select id="tradeDir" aria-label="Sort direction"><option value="asc">Ascending</option><option value="desc">Descending</option></select><button id="exportTrades">Export all trades · CSV</button></div><p class="hint">All '+trades.length+' round trips · P&L after slippage, before daily fees. Date order uses entry time.</p><div id="tradeRows"></div>'+
 '<details><summary>Daily net P&L</summary>'+table(results.map(({day,orders,gross,slippage,charges,net})=>({day,orders,gross,slippage,charges,pnl:net})))+'</details></section>'
 $('results').innerHTML=html+calendar(r)+ledger(r,settings,results)
 bindPlots()
 bindTrades(result)
}


