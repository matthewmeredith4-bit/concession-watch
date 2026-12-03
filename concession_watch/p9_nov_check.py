"""Phase 9: score the frozen November 2026 watchlists against CPE's November list.

    uv run python -m concession_watch.p9_nov_check            # final list (245 lines, read 3 Dec 2026)
    uv run python -m concession_watch.p9_nov_check partial    # the 1 Dec part-month check (157 lines)
"""
import json, polars as pl, re, sys
FINAL = len(sys.argv) < 2 or sys.argv[1] != 'partial'
LINES = 'data/audit/p9_cpe_nov_2026_final_lines.txt' if FINAL else 'data/audit/p9_cpe_nov_2026_lines.txt'
OUT = 'data/audit/p9_nov_complete_check.json' if FINAL else 'data/audit/p9_nov_final_check.json'
SOURCE = ("CPE price concessions page, full November 2026 list (245 lines, all updates to 2 Dec), read 3 Dec 2026" if FINAL else
          "CPE rolled-over list (4 Nov) and November updates 1-3 (17, 19, 25 Nov); 4th update (27 Nov) not read")
CHECKED = '2026-12-03' if FINAL else '2026-12-01'
norm=lambda s: re.sub(r'\s+',' ',s.lower().replace(' / ','/')).strip()
pd=pl.read_parquet('data/stage/pack_dim.parquet'); print(pd.columns)
nov={}
for l in open(LINES):
    if not l.strip(): continue
    d,p=[x.strip() for x in l.split('|')]; nov[(norm(d),float(p))]=d
pk={(norm(r['name']),r['pack_size']):str(r['vmpp']) for r in pd.iter_rows(named=True)}
tk={str(r['vmpp']) for r in pd.filter(pl.col('takeda_family')).iter_rows(named=True)}
c=pl.read_parquet('data/stage/concessions.parquet')
octv={str(v) for v in c.filter(pl.col('month')==pl.date(2026,10,1))['vmpp'].to_list() if v}
nv={}; unm=[]
for k,d in nov.items():
    v=pk.get(k)
    if v is None: unm.append(d)
    else: nv[v]=d
print('matched',len(nv),'unmatched',unm)
new={v:d for v,d in nv.items() if v not in octv and v not in tk}
roll=[v for v in nv if v in octv]
print('rolled/re-granted',len(roll),'new',len(new),'takeda-excl',[d for v,d in nv.items() if v in tk])
print(sorted(new.values()))
A='data/audit/'
res={}
for nm,f in [('v1','p5_watchlist_2026-11_v1_frozen.json'),('upgraded','p5_watchlist.json')]:
    w=json.load(open(A+f)); t=w['top50_new']
    ranks={str(r['vmpp']):i+1 for i,r in enumerate(t)}
    hits=[(ranks[v],d) for v,d in new.items() if v in ranks]
    res[nm]={'top20':sum(r<=20 for r,_ in hits),'top50':len(hits),'hits':sorted(hits),'exp20':w.get('expected_hits_top20'),'exp_new':w.get('expected_new')}
    print(nm,res[nm])
# full ranking of new among all scored? watchlist only top50 stored
not_on=len(set(pk.values())-octv)
json.dump({'checked':CHECKED,'source':SOURCE,'nov_lines':len(nov),'matched':len(nv),'unmatched':unm,'oct_packs_back_on':len(roll),'oct_packs':len(octv),'new':len(new),'new_labels':sorted(new.values()),'lists':res},open(OUT,'w'),indent=1)
