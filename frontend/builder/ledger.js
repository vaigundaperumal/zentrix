function ledger(r,settings,results){
 let html=""
 html+='<section><h2>Execution ledger</h2>'+stats([['Gross before costs',rupee(r.gross)],['Slippage',rupee(r.slippage),settings.slippage_pct+'% per fill'],['Fees & taxes',rupee(r.charges)],['Net P&L',rupee(r.net),'',tone(r.net)]])
 html+=stats([['Premium sold',rupee(r.sell)],['Premium bought',rupee(r.buy)],['Brokerage',rupee(r.fees.brokerage),r.orders+' × '+rupee(settings.brokerage)],['STT',rupee(r.fees.stt),'0.15% sold'],['Stamp duty',rupee(r.fees.stamp),'0.003% bought'],['Exchange',rupee(r.fees.exchange),'0.03553% turnover'],['SEBI + IPFT',rupee(r.fees.sebi+r.fees.ipft),'₹10 + ₹0.01 per crore'],['GST',rupee(r.fees.gst),'18% on taxable fees']])
 html+='<p class="hint">Estimated current rates across all dates. Daily fee components rounded to paise. Buy fills increase and sell fills decrease by the slippage rate. Excludes exercise and income tax.</p></section>'
 const mc=r.monte_carlo
 html+='<section><h2>Monte Carlo · net P&L</h2>'
 if(mc){
  const [low,mid,high]=mc.bands
  html+=stats([['5th percentile',rupee(low.at(-1))],['Median',rupee(mid.at(-1))],['95th percentile',rupee(high.at(-1))],['Loss frequency',mc.loss_pct+'%']])
  html+=graph('Median path and central 90% band',[0,...mid],['Start',...results.map((_,i)=>'Day '+(i+1))],'#475c97',mc.bands.map(a=>[0,...a]))
  html+='<p>'+mc.paths.toLocaleString()+' paths · 95th percentile maximum drawdown '+rupee(mc.drawdown_p95)+'</p><p class="hint">Resamples '+results.length+' daily net results with replacement, seed 42. Assumes independent days and fixed size. The band describes simulated paths, not a forecast.</p>'
 }else html+='<p>Select at least two usable sessions for simulation.</p>'
 return html+'</section>'
}
