// Scenario margin, not a broker margin quote. CE and PE share paired lots.
function marginFor(trades,dte){
 const events=[]
 for(const t of trades){
  if(t.side!=='Sell') continue
  const side=t.contract.split(' ').at(-1)
  events.push([t.day+' '+t.entry,side,t.units],[t.day+' '+t.exit,side,-t.units])
 }
 // The simulator admits entries before processing that minute's exits.
 events.sort((a,b)=>a[0].localeCompare(b[0])||b[2]-a[2])
 const open={CE:0,PE:0}
 let peak=0
 for(const [,side,units] of events){
  open[side]+=units
  peak=Math.max(peak,open.CE,open.PE)
 }
 const rate=dte===0?220000:190000
 return {peak_short_lots:peak/65,per_lot:rate,margin:peak/65*rate}
}

function sortedTrades(trades,key,direction){
 const byDate=(a,b)=>a.day.localeCompare(b.day)||a.entry.localeCompare(b.entry)||a.exit.localeCompare(b.exit)
 const sign=direction==='asc'?1:-1
 return [...trades].sort((a,b)=>sign*(key==='pnl'?a.pnl-b.pnl:byDate(a,b))||byDate(a,b)||a.leg.localeCompare(b.leg))
}

function tradeCSV(rows){
 const keys=['day','entry','exit','leg','side','contract','units','entry_price','exit_price','reason','slippage','pnl']
 function cell(value){
  const safe=typeof value==='string'&&/^[=+@\-\t\r]/.test(value)?"'"+value:String(value)
  return '"'+safe.replaceAll('"','""')+'"'
 }
 return [keys.join(','),...rows.map(r=>keys.map(k=>cell(r[k])).join(','))].join('\r\n')
}

function bindTrades(result){
 const trades=result.results.flatMap(row=>row.trades)
 const key=$('tradeKey'),dir=$('tradeDir')
 function update(){
  const ordered=sortedTrades(trades,key.value,dir.value)
  $('tradeRows').innerHTML=table(ordered)
  $('exportTrades').disabled=!ordered.length
  $('exportTrades').onclick=()=>download('trades-'+key.value+'-'+dir.value+'.csv',tradeCSV(ordered))
  $('report').onclick=()=>download('backtest.json',JSON.stringify({
   portfolio,start:data.start,end:data.end,settings:result.settings,report:result.report,
   results:result.results.map(({trades,...rest})=>rest),trades:ordered
  },null,2))
 }
 key.onchange=dir.onchange=update
 update()
}
