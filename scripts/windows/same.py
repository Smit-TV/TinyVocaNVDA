"""What the models are given for many texts, and how long each voice's sentence is: same.py <stage> <part> <parts> <out.json> <translations folder>"""
import sys, json, re, time, zlib, traceback
from pathlib import Path
stage,part,parts,out,tr=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4],Path(sys.argv[5])
sys.path.insert(0,stage+"/synthDrivers")
from _tinyVocaFast import engine as E
import numpy as np
src=(tr.parent.parent/"scripts/test_voices.py").read_text(encoding="utf-8"); TEXT=eval(src[src.index("TEXT = ")+7:src.index("engine = E.Engine")])
SENT=json.loads((tr.parent/"data/sentences.json").read_text(encoding="utf-8"))
def corpus(l):
    f=tr/("values.xml" if l=="en" else f"values-{l}.xml"); more=[]
    if f.is_file(): more=[re.sub(r"%\d*\$?[sd]","7",x).replace("\\'","'").replace("\\n"," ") for x in re.findall(r'<string name="[^"]*"[^>]*>([^<]+)</string>',f.read_text(encoding="utf-8"))][:120]
    return [TEXT[l],SENT.get(l,""),"25.12.2026, 14:35","1234567","3,5 %","C++ C#","a@b.com","A","hello world"]+more
e=E.Engine(); first={}; packs={}
def plain(x):
    if isinstance(x,np.ndarray): return [str(x.dtype).replace("int32","int").replace("int64","int"),x.tolist() if x.dtype.kind in "iu" else np.round(x,3).tolist()]
    if isinstance(x,(list,tuple)): return [plain(i) for i in x]
    if isinstance(x,np.generic): return x.item()
    return x if isinstance(x,(int,float,str,bool,type(None))) else repr(x)
for v in E.availableVoices():
    first.setdefault(f"{v.language}/{E.MODELS[v.model].frontend}",v); packs.setdefault(v.model,v)
result={"front":{},"packs":{}}
for key in sorted(first)[part::parts]:
    v=first[key]; rows=[]; t=time.time()
    for text in corpus(v.language):
        if not text: continue
        try: rows.append([text,zlib.crc32(json.dumps(plain(list(e._encode(text,v,False,len(text)==1))),ensure_ascii=False).encode()),json.dumps(plain(list(e._encode(text,v,False,len(text)==1))),ensure_ascii=False)[:600]])
        except Exception as x: rows.append([text,-1,f"{type(x).__name__}: {x}"]); print("ERR",key,text[:40],traceback.format_exc()[-500:],flush=True)
    result["front"][key]=rows; print(key,len(rows),round(time.time()-t,1),flush=True)
    e.forget()
for name in sorted(packs)[part::parts]:
    v=packs[name]
    try:
        t=time.time(); pcm=b"".join(e.synthesize(TEXT[v.language],v)); x=np.frombuffer(pcm,"<i2")/32768
        result["packs"][name]=[x.size,float(np.sqrt((x*x).mean())),round(time.time()-t,2)]
    except Exception as x: result["packs"][name]=[-1,repr(x)]; print("FAIL",name,repr(x),flush=True)
    e.forget()
Path(out).write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8"); print("done",len(result["front"]),len(result["packs"]),flush=True)
