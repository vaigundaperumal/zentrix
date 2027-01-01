const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
const toDraft=require('../frontend/builder/strategy_adapter.js')
const form={}
const document={getElementById:id=>id==='form'?form:{},querySelectorAll:()=>[]}
const ctx=vm.createContext({document,localStorage:{getItem:()=>null},fetch:()=>new Promise(()=>{})})
vm.runInContext(fs.readFileSync('frontend/builder/builder.js','utf8'),ctx)
const leg={id:'L1',side:'sell',option:'CE',lots:1,strike:{method:'strike_offset',steps:-2},
 stop:{unit:'premium_pct',value:20},trail:{unit:'premium_points',every:5,move_stop:2},
 on_stop:{mode:'activate',leg_ids:['A2'],wait_minutes:2},
 target:{unit:'underlying_points',value:50},
 on_target:{mode:'repeat_entry',count:2,reverse:true,wait_minutes:1},
 momentum:{unit:'premium_pct',direction:'down',value:3}}
const lazy={id:'A2',side:'buy',option:'PE',lots:2,strike:{method:'premium_range',low:30,high:60,pick:'lowest'},
 breakout:{until:'10:30',source:'option',edge:'high'}}
const strategy={id:'S1',entry:'09:30',exit:'15:15',square_off:'partial',breakeven:'all',
 no_reentry_after:'14:00',stop_monitoring_after:'15:00',legs:[leg],lazy:[lazy],
 basket:{stop:{unit:'inr',value:2000},profit_lock:{trigger_inr:1500,lock_inr:500},
 trail:{every_inr:500,move_stop_inr:250}}}
const portfolio={version:'1.0',underlying:'NIFTY',dte:0,strategies:[strategy],items:[{strategy_id:'S1'}]}
for(const strike of [leg.strike,{method:'closest',value:45},{method:'atm_pct',signed_factor:-1},
 {method:'straddle_width',signed_factor:0.5},{method:'strike_offset',steps:0}]){
 leg.strike=strike
 ctx.draft=toDraft({portfolio,start:'2024-01-04',end:'2024-01-11',settings:{paths:500,brokerage:20,slippage_pct:.1}})
 const out=vm.runInContext('data=draft;render(false);JSON.stringify(portfolio)',ctx)
 assert.deepEqual(JSON.parse(out),portfolio)
 assert.equal(ctx.draft.next,3)
 assert.equal(ctx.draft.slippage,.1)
}
