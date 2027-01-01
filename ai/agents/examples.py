"""Low-memory TF-IDF nearest example model. Retrieval only, no draft execution."""
from collections import Counter
from functools import lru_cache
from math import log, sqrt
from pathlib import Path
import json
import re

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"evaluation/datasets/builder-supervised.jsonl"
MODEL=ROOT/"agents/prompt-neighbors.json"


def terms(text):
    text=text.lower().replace("range breakout","rbo").replace("stop loss","sl")
    text=re.sub(r"\bre[- ]?asap\b","asap",text)
    text=re.sub(r"\b(?:activate|lazy)\b","lazy",text)
    text=text.replace("trailing","trail").replace("reentry","re-entry")
    tokens=re.findall(r"[a-z]+|%",text)
    words=[t for t in tokens if t not in {"leg","legs","a","the","with","one","lot","please","at","on","and","to","for"}]
    return Counter(words+[a+" "+b for a,b in zip(words,words[1:])])


def vector(bag,idf):
    v={t:cnt*idf[t] for t,cnt in bag.items() if t in idf}
    length=sqrt(sum(x*x for x in v.values())) or 1
    return {k:round(x/length,7) for k,x in v.items()}


def fit():
    prompts=[json.loads(line)["messages"][1]["content"] for line in SOURCE.read_text(encoding="utf8").splitlines()]
    bags=[terms(p) for p in prompts]
    freq=Counter(t for bag in bags for t in bag)
    idf={t:round(1+log((len(bags)+1)/(n+1)),7) for t,n in freq.items()}
    data=dict(idf=idf,examples=[(p,vector(b,idf)) for p,b in zip(prompts,bags)])
    MODEL.write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
    load.cache_clear()
    return len(prompts)


@lru_cache(maxsize=1)
def load():
    return json.loads(MODEL.read_text(encoding="utf8"))


def suggest(text):
    if not MODEL.exists():
        return None
    data=load()
    q=vector(terms(text),data["idf"])
    score,example=max((sum(v.get(t,0)*x for t,x in q.items()),p) for p,v in data["examples"])
    return example if score>=.32 else None


if __name__=="__main__":
    print(f"Indexed {fit()} labelled prompts")
