"""One-screen summary of how a finished CapCut project is edited (read only).

Usage: python3 -I style_summary.py <capcut-project-dir>

Reads the project's timeline (template-2.tmp), follows compound clips, and
reports: final length; captions (count, words and seconds per caption,
caption templates, positions, style); titles (count, fonts, colours, scale);
images and B-roll; sound effects; zooms (keyframes, scaled footage); masks,
transitions and effects. Nothing in the project is written.
"""
import json,sys,os,re,collections,statistics as st
P=sys.argv[1]; doc=json.load(open(os.path.join(P,"template-2.tmp"),encoding="utf-8"))
def s(x): return round((x or 0)/1e6,2)
def walk(d,offset=0.0,depth=0,out=None):
    out=out if out is not None else []
    idx={}
    for kind,arr in d["materials"].items():
        if isinstance(arr,list):
            for x in arr:
                if isinstance(x,dict) and "id" in x: idx[x["id"]]=(kind,x)
    drafts={m["id"]:m for m in d["materials"].get("drafts",[])}
    for ti,t in enumerate(d["tracks"]):
        for sg in t["segments"]:
            k,m=idx.get(sg.get("material_id"),("?",{}))
            st_=offset+s(sg["target_timerange"]["start"])
            sub=[drafts[r] for r in sg.get("extra_material_refs",[]) if r in drafts]
            rec=dict(depth=depth,track=ti,ttype=t["type"],flag=t.get("flag"),kind=k,m=m,seg=sg,start=st_,dur=s(sg["target_timerange"]["duration"]),idx=idx,sub=bool(sub))
            out.append(rec)
            if sub and depth<3 and isinstance(sub[0].get("draft"),dict):
                src=s(sg["source_timerange"]["start"]) if sg.get("source_timerange") else 0
                walk(sub[0]["draft"],st_-src,depth+1,out)
    return out
recs=walk(doc)
def text_of(r):
    m=r["m"]
    if r["kind"]=="texts":
        try: return json.loads(m["content"])["text"]
        except Exception: return m.get("name","")
    if r["kind"]=="text_templates":
        parts=[]
        for ref in m.get("text_info_resources",[]):
            x=r["idx"].get(ref.get("text_material_id"),(None,{}))[1]
            try: parts.append(json.loads(x["content"])["text"])
            except Exception: pass
        return " ".join(parts)
    return ""
def style(r):
    m=r["m"]
    if r["kind"]=="text_templates":
        refs=[r["idx"].get(x.get("text_material_id"),(None,{}))[1] for x in m.get("text_info_resources",[])]
        m=refs[0] if refs else {}
    try: c=json.loads(m.get("content","{}")); stl=(c.get("styles") or [{}])[0]
    except Exception: stl={}
    font=(stl.get("font") or {}).get("path","").split("/")[-1]
    col=stl.get("fill",{}).get("content",{}).get("solid",{}).get("color")
    strokes=[(tuple(round(v,2) for v in x.get("content",{}).get("solid",{}).get("color",[])),round(x.get("width",0),2)) for x in stl.get("strokes",[])]
    return font, stl.get("size"), tuple(round(v,2) for v in col) if col else None, tuple(strokes), bool(m.get("shadows") or stl.get("shadows")), m.get("text_color")
dur=s(doc["duration"]); print(f"FINAL LENGTH {dur}s")
caps=[r for r in recs if r["kind"]=="text_templates" or (r["ttype"]=="text" and r["flag"]==1)]
titles=[r for r in recs if r["kind"]=="texts" and r not in caps]
imgs=[r for r in recs if r["kind"]=="videos" and r["m"].get("type")=="photo"]
broll=[r for r in recs if r["kind"]=="videos" and r["m"].get("type")=="video" and not re.search(r"IMG_\d{4}|combination",r["m"].get("path","")) and r["m"].get("path")]
aud=[r for r in recs if r["kind"]=="audios"]
if caps:
    wc=[len(text_of(r).split()) for r in caps]; ds=[r["dur"] for r in caps]
    names=collections.Counter(r["m"].get("name") for r in caps if r["kind"]=="text_templates")
    ys=collections.Counter(round((r["seg"].get("clip") or {}).get("transform",{}).get("y",0),2) for r in caps)
    print(f"CAPTIONS {len(caps)} | words/caption median {st.median(wc)} range {min(wc)}-{max(wc)} | secs median {st.median(ds)} | templates {dict(names)} | y positions {dict(ys)}")
    print("   style:",collections.Counter(style(r) for r in caps).most_common(2))
    print("   samples:",[text_of(r)[:50] for r in caps[:6]])
if titles:
    early=[r for r in titles if r["start"]<8]; late=[r for r in titles if r["start"]>=8]
    print(f"TITLES {len(titles)} ({len(early)} in first 8s) | fonts {collections.Counter(style(r)[0] for r in titles).most_common(3)} | colors {collections.Counter(style(r)[2] for r in titles).most_common(3)}")
    print("   1-word titles:",sum(1 for r in titles if len(text_of(r).split())==1),"| scale range",min(round((r['seg'].get('clip') or {}).get('scale',{}).get('x',1),2) for r in titles),"-",max(round((r['seg'].get('clip') or {}).get('scale',{}).get('x',1),2) for r in titles),"| secs median",st.median(r['dur'] for r in titles))
    print("   later titles:",[(round(r['start'],1),text_of(r)[:40]) for r in late][:12])
if imgs:
    print(f"IMAGES {len(imgs)} | secs median {st.median(r['dur'] for r in imgs)} | scale median {st.median(round((r['seg'].get('clip') or {}).get('scale',{}).get('x',1),2) for r in imgs)} | in first 8s: {sum(1 for r in imgs if r['start']<8)} | anims {collections.Counter(a.get('name') for r in imgs for ref in r['seg'].get('extra_material_refs',[]) for a in (r['idx'].get(ref,(None,{}))[1].get('animations',[]) if r['idx'].get(ref,(None,{}))[0]=='material_animations' else []))}")
    print("   names:",[os.path.basename(r['m'].get('path',''))[:28] for r in imgs if r['start']>=8][:14])
if broll: print(f"B-ROLL VIDEO {len(broll)}:",[(round(r['start'],1),r['dur'],os.path.basename(r['m']['path'])[:30]) for r in broll][:8])
if aud: print(f"AUDIO {len(aud)}:",collections.Counter((r['m'].get('name'),r['m'].get('type')) for r in aud).most_common(8))
kf=[r for r in recs if r["seg"].get("common_keyframes")]
zs=[r for r in recs if r["kind"]=="videos" and re.search(r"IMG_\d{4}|combination",r["m"].get("path","")) and abs((r["seg"].get("clip") or {}).get("scale",{}).get("x",1)-1)>0.01]
print(f"ZOOM: keyframed segments {len(kf)} {[ (round(r['start'],1), r['kind'], [g.get('property_type') for g in r['seg']['common_keyframes']]) for r in kf][:8]} | main-footage pieces scaled !=1: {len(zs)} {collections.Counter(round(r['seg']['clip']['scale']['x'],2) for r in zs).most_common(4)}")
masks=[r for r in recs for ref in r['seg'].get('extra_material_refs',[]) if r['idx'].get(ref,(None,{}))[0]=='common_mask']
trans=[r['idx'][ref][1].get('name') for r in recs for ref in r['seg'].get('extra_material_refs',[]) if r['idx'].get(ref,(None,{}))[0]=='transitions']
fx=[r for r in recs if r['kind'] in ('video_effects','effects')]
print(f"MASKS {len(masks)} | TRANSITIONS {collections.Counter(trans)} | EFFECTS {collections.Counter(r['m'].get('name') for r in fx)}")
