import json
W={"front":{},"packs":{}};L={"front":{},"packs":{}}
for i in range(8):
    for n,d in(("win",W),("lin",L)):
        j=json.load(open(f"build/win/same-{n}-{i}.json")); [d[k].update(j[k]) for k in d]
print(len(W["front"]),len(L["front"]),len(W["packs"]),len(L["packs"])); total=bad=0
for k in L["front"]:
    a,b=W["front"][k],L["front"][k]; diff=[(x,y) for x,y in zip(a,b) if x[1]!=y[1]]; total+=len(b); bad+=len(diff)
    if diff or len(a)!=len(b): print(k,len(diff),"of",len(b),*[f"\n   {x[0][:60]!r}\n     W {x[2][:260]}\n     L {y[2][:260]}" for x,y in diff[:2]])
print("texts",total,"different",bad)
for k,(n,*r) in L["packs"].items():
    w=W["packs"][k]
    if abs(w[0]-n)>0.02*n or abs(w[1]-r[0])>0.1*r[0]: print("SOUND",k,w,[n]+r)
