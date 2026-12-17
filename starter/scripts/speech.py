import wave,array,math,sys,json
w=wave.open(sys.argv[1]); sr=w.getframerate(); n=w.getnframes()
a=array.array("h",w.readframes(n))
hop=int(sr*0.02)
db=[]
for i in range(0,len(a)-hop,hop):
    seg=a[i:i+hop]; rms=math.sqrt(sum(x*x for x in seg)/hop)+1e-9
    db.append(20*math.log10(rms/32768))
srt=sorted(db); floor=srt[int(len(srt)*0.10)]; loud=srt[int(len(srt)*0.95)]
thr=floor+0.35*(loud-floor)
print(f"noise floor {floor:.1f} dB, speech peak {loud:.1f} dB, threshold {thr:.1f} dB", file=sys.stderr)
on=[d>thr for d in db]
# close gaps shorter than 0.12s (inside words), drop blips shorter than 0.06s
chunks=[];i=0
while i<len(on):
    if on[i]:
        j=i
        while j<len(on) and on[j]: j+=1
        chunks.append([i*0.02,j*0.02]); i=j
    else: i+=1
merged=[]
for c in chunks:
    if merged and c[0]-merged[-1][1]<0.12: merged[-1][1]=c[1]
    else: merged.append(c)
merged=[c for c in merged if c[1]-c[0]>=0.06]
json.dump(merged,open(sys.argv[2],"w"))
print(len(merged),"speech chunks")
print(" ".join(f"{a:.2f}-{b:.2f}" for a,b in merged[:60]))
