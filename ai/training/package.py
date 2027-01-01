from ai.agents.direct import SYSTEM,Draft
import json,random,pathlib,zipfile
root=pathlib.Path(__file__).parent
rng=random.Random(42)
for name,n in [('train',160),('test',20)]:
    rows=[]
    for i in range(n):
        side=rng.choice(['buy','sell'])
        strike=rng.choice(['ATM','OTM1','OTM2'])
        lots=rng.randint(1,3)
        sl=str(rng.choice([15,20,30,35]))+'%'
        entry=f"{rng.randint(9,12):02}:{rng.randint(20,59):02}"
        end=rng.choice(['15:05','15:10','15:20'])
        desc=f"{side} {lots} lot(s) each of {strike} CE and PE"
        prompt=(f"NIFTY expiry day {desc} at {entry}, SL {sl} per leg, exit {end}" if name=='train' else
                f"Exit by {end}. At {entry} on NIFTY expiry days {desc}. Each stop loss is {sl}.")
        legs=[dict(side=side,option=o,lots=lots,strike=strike,sl=sl,target=None) for o in ['CE','PE']]
        draft=Draft(sets=[dict(entry=entry,exit=end,legs=legs)])
        rows.append(json.dumps([SYSTEM,prompt,draft.model_dump_json(exclude_unset=True)]))
    assert len(set(rows))==n
    (root/(name+'.jsonl')).write_text('\n'.join(rows),encoding='utf8')
with zipfile.ZipFile('Zentrix-Training.zip','w',zipfile.ZIP_DEFLATED) as z:
    for f in ['train.jsonl','test.jsonl','train.py','Start.bat','Try-8B.bat']:
        z.write(root/f,f)
