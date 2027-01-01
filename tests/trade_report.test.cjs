const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const ctx={}
vm.runInNewContext(fs.readFileSync('frontend/builder/trades.js','utf8'),ctx)
const ce={side:'Sell',units:65,contract:'21500 CE',day:'2024-01-04',entry:'09:20',exit:'12:00',leg:'L1',pnl:2}
const pe={...ce,contract:'21500 PE',leg:'L2',pnl:-31}
const later={...ce,entry:'12:01',exit:'13:10',leg:'L3',pnl:110}
const next={...ce,day:'2024-01-11',leg:'L4',pnl:-1}
assert.equal(ctx.marginFor([ce],0).margin,220000)
assert.equal(ctx.marginFor([ce,pe,later,next],0).margin,220000)
assert.equal(ctx.marginFor([ce,pe],1).margin,190000)
assert.equal(ctx.marginFor([ce,pe,ce],0).margin,440000)
assert.equal(ctx.marginFor([{...ce,side:'Buy'}],0).margin,0)
for(const [key,dir,order] of [['date','asc','1234'],['date','desc','4312'],['pnl','asc','2413'],['pnl','desc','3142']]){
 const rows=ctx.sortedTrades([later,pe,next,ce],key,dir)
 const csv=ctx.tradeCSV(rows).split('\r\n')
 assert.equal(csv.length,5)
 assert.equal(csv.slice(1).map(row=>row.split(',')[3][2]).join(''),order)
}
console.log('Margin cases and four CSV orders passed')
