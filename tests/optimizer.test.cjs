const assert=require('node:assert/strict')
const {range,options,compare}=require('../frontend/builder/optimizer.js')
const spec=options({entry:'09:30',exit:'15:15',basket:{},legs:[
 {id:'L1',side:'sell',option:'CE',strike:{steps:0},lots:1},
 {id:'L2',side:'sell',option:'PE',strike:{steps:0},lots:1,stop:{unit:'premium_points',value:15}}
],lazy:[]})
const get=(id,path)=>spec[id].fields.find(f=>f.path===path)
const ce=range(get('L1','L1.stop'),'10','30','5')
const pe=range(get('L2','L2.stop'),'0.1','0.3','0.1')
const entry=range(get('','entry'),'09:55','10:10','5')
assert.equal(ce.count*pe.count*entry.count,60)
assert.deepEqual(ce.value(4),{unit:'premium_pct',value:30})
assert.deepEqual(pe.value(2),{unit:'premium_points',value:.3})
assert.equal(entry.value(2),'10:05')
assert.equal(range(get('L1','L1.lots'),'1','6','2').count,3)
for(const a of [['1','10','0'],['1','3','0.5'],['5','1','1']])assert.throws(()=>range(get('L1','L1.lots'),...a))
assert.deepEqual([null,20,100,-1].sort((a,b)=>compare(a,b,-1)),[100,20,-1,null])
assert.deepEqual(['10:20','09:30'].sort((a,b)=>compare(a,b,1)),['09:30','10:20'])

const {values,filterRows}=require('../frontend/builder/optimizer.js')
assert.deepEqual(values(get('','entry'),'9:30,09:30, 10:05'),['09:30','10:05'])
assert.deepEqual(values(get('L1','L1.strike'),'ATM,OTM2,ITM1,closest 100').map(v=>v.steps??v.value),[0,2,-1,100])
assert.deepEqual(values(get('L1','L1.stop'),'20%, 30, 20').map(v=>v.value),[20,30])
assert.throws(()=>values(get('L1','L1.stop'),'20,'))
const rows=[{metrics:{net:100,max_dd:50,return_dd:2}},{metrics:{net:50,max_dd:0,return_dd:null}}]
assert.deepEqual(filterRows(rows,{max_dd:25}),[rows[1]])
assert.deepEqual(filterRows(rows,{return_dd:1,net:90}),[rows[0]])
