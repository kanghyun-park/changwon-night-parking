# -*- coding: utf-8 -*-
"""창원시 야간 주차 미스매치 인터랙티브 지도 v3

기능
  · 50m 격자 야간 주차부족 히트맵
  · 지역(법정동) 선택 → 해당 구역으로 이동
  · 격자 클릭 → 확대 + 도보 300m 반경 + 주변 개방가능 주차장 목록/수급 계산
  · 후보 건물 클릭 → 도보권 표시 + 상세
  · 기존 공영주차장 표시
"""
import csv, json, math, os, io, collections

BASE = os.environ.get("PARKING_BASE", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GRID = os.path.join(BASE, "output", "grid50_gap.csv")
CAND = os.path.join(BASE, "output", "candidate_buildings.csv")
PUB = os.path.join(BASE, "data_raw", "경상남도_창원시_주차장정보_20260421.csv")
XY = os.path.join(BASE, "data_clean", "buildings_xy.csv")
OUT = os.path.join(BASE, "output", "map_nparking.html")
CELL = 50.0


def utmk_to_wgs84(x, y):
    a = 6378137.0; f = 1 / 298.257222101
    e2 = f * (2 - f); k0 = 0.9996
    lon0 = math.radians(127.5); lat0 = math.radians(38.0)
    FE, FN = 1000000.0, 2000000.0
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))

    def M(p):
        return a * ((1 - e2/4 - 3*e2**2/64 - 5*e2**3/256) * p
                    - (3*e2/8 + 3*e2**2/32 + 45*e2**3/1024) * math.sin(2*p)
                    + (15*e2**2/256 + 45*e2**3/1024) * math.sin(4*p)
                    - (35*e2**3/3072) * math.sin(6*p))
    Mv = M(lat0) + (y - FN) / k0
    mu = Mv / (a * (1 - e2/4 - 3*e2**2/64 - 5*e2**3/256))
    p1 = (mu + (3*e1/2 - 27*e1**3/32) * math.sin(2*mu)
          + (21*e1**2/16 - 55*e1**4/32) * math.sin(4*mu)
          + (151*e1**3/96) * math.sin(6*mu) + (1097*e1**4/512) * math.sin(8*mu))
    ep2 = e2 / (1 - e2)
    C1 = ep2 * math.cos(p1)**2; T1 = math.tan(p1)**2
    N1 = a / math.sqrt(1 - e2 * math.sin(p1)**2)
    R1 = a * (1 - e2) / (1 - e2 * math.sin(p1)**2)**1.5
    D = (x - FE) / (N1 * k0)
    lat = p1 - (N1 * math.tan(p1) / R1) * (D**2/2
          - (5 + 3*T1 + 10*C1 - 4*C1**2 - 9*ep2) * D**4/24
          + (61 + 90*T1 + 298*C1 + 45*T1**2 - 252*ep2 - 3*C1**2) * D**6/720)
    lon = lon0 + (D - (1 + 2*T1 + C1) * D**3/6
          + (5 - 2*C1 + 28*T1 - 3*C1**2 + 8*ep2 + 24*T1**2) * D**5/120) / math.cos(p1)
    return math.degrees(lon), math.degrees(lat)


def rd(p):
    raw = open(p, "rb").read()
    for e in ("utf-8-sig", "cp949", "utf-8"):
        try:
            return raw.decode(e)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


cells = list(csv.DictReader(io.StringIO(rd(GRID))))
cands = list(csv.DictReader(io.StringIO(rd(CAND))))
pubs = list(csv.DictReader(io.StringIO(rd(PUB))))

# 건물좌표에서 격자 → 법정동 라벨 매핑
dong_of = {}
for b in csv.DictReader(io.StringIO(rd(XY))):
    if not (b.get("x") or "").strip():
        continue
    gx = math.floor((float(b["x"]) - 33.99) / CELL + 0.5)
    gy = math.floor((float(b["y"]) - 29.15) / CELL + 0.5)
    p = b["addr"].split()
    if len(p) >= 4:
        dong_of.setdefault((gx, gy), p[2] + " " + p[3])

# ── 격자 ──
gf = []
dong_agg = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])   # 부족,공급,lat합,cnt
for c in cells:
    dfc = float(c["부족"] or 0)
    sup = float(c["개방가능면수"] or 0)
    gx, gy = int(c["gx"]), int(c["gy"])
    x, y = float(c["X"]), float(c["Y"])
    lo, la = utmk_to_wgs84(x, y)
    d = dong_of.get((gx, gy))
    if d:
        a = dong_agg[d]
        a[0] += dfc; a[1] += sup; a[2] += la; a[3] += 1
        dong_agg[d].append(lo) if False else None
    if dfc <= 0 and sup <= 0:
        continue
    lo0, la0 = utmk_to_wgs84(x - CELL / 2, y - CELL / 2)
    lo1, la1 = utmk_to_wgs84(x + CELL / 2, y + CELL / 2)
    gf.append([round(la0, 6), round(lo0, 6), round(la1, 6), round(lo1, 6),
               round(dfc, 1), round(float(c["가구수"] or 0)), round(sup, 1),
               round(la, 6), round(lo, 6)])

vals = sorted(v[4] for v in gf if v[4] > 0)
q = lambda p: vals[min(len(vals) - 1, int(len(vals) * p))] if vals else 0
BREAKS = [round(q(0.5), 1), round(q(0.75), 1), round(q(0.9), 1), round(q(0.97), 1)]

# 법정동 중심 좌표
dl = []
lonsum = collections.defaultdict(float)
for c in cells:
    gx, gy = int(c["gx"]), int(c["gy"])
    d = dong_of.get((gx, gy))
    if d:
        lo, la = utmk_to_wgs84(float(c["X"]), float(c["Y"]))
        lonsum[d] += lo
for d, a in dong_agg.items():
    if a[3] >= 3:
        dl.append({"n": d, "la": round(a[2] / a[3], 6), "lo": round(lonsum[d] / a[3], 6),
                   "d": round(a[0]), "s": round(a[1])})
dl.sort(key=lambda z: -(z["d"] - z["s"]))

USE_COLOR = {"교육연구시설": "#1f78b4", "교육연구및복지시설": "#1f78b4",
             "업무시설": "#33a02c", "일반업무시설": "#33a02c", "공공용시설": "#33a02c",
             "종교시설": "#6a3d9a", "제1종근린생활시설": "#ff7f00",
             "제2종근린생활시설": "#fdbf6f", "근린생활시설": "#fdbf6f",
             "창고시설": "#b15928", "기타창고시설": "#b15928",
             "문화및집회시설": "#e31a1c", "운동시설": "#a6cee3",
             "노유자시설": "#fb9a99", "수련시설": "#cab2d6", "방송통신시설": "#999999"}

cf = []
for b in cands:
    prov = float(b["제공가능"] or 0)
    if prov < 3:
        continue
    cf.append({"la": round(float(b["lat"]), 6), "lo": round(float(b["lon"]), 6),
               "n": (b["bname"] or "").strip()[:28], "u": b["use"],
               "p": int(float(b["park"])), "s": int(prov),
               "a": (b["road"] or b["addr"])[:46]})
cf.sort(key=lambda z: -z["s"])

pf = []
for p in pubs:
    try:
        lo = float(p.get("경도") or 0); la = float(p.get("위도") or 0)
    except ValueError:
        continue
    if lo and la:
        pf.append({"la": la, "lo": lo, "n": (p.get("주차장명") or "")[:34],
                   "c": int(float(p.get("주차구획수") or 0)),
                   "t": (p.get("평일운영시작시각") or "") + "~" + (p.get("평일운영종료시각") or ""),
                   "y": p.get("주차장유형", "")})

tot_def = sum(v[4] for v in gf)
tot_sup = sum(v[6] for v in gf)
stats = {"cells": len(gf), "cand": len(cf), "pub": len(pf),
         "deficit": round(tot_def), "supply": round(tot_sup),
         "rate": round(tot_sup / max(1, tot_def) * 100), "dong": len(dl)}

HTML = r"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>창원시 야간 주차 미스매치 지도 — N-Park</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
html,body{margin:0;height:100%;font-family:'Malgun Gothic',AppleGothic,sans-serif;overflow:hidden}
#map{height:100%;background:#eaeef2}
.pnl{position:absolute;z-index:1000;background:rgba(255,255,255,.97);
 border-radius:10px;box-shadow:0 3px 16px rgba(0,0,0,.3);font-size:12.5px}
#info{top:10px;right:10px;padding:12px 14px;width:300px;max-height:94vh;overflow:auto}
h2{margin:0 0 2px;font-size:16px}
.sub{color:#667;font-size:11.5px;margin-bottom:9px;line-height:1.45}
.kpi{display:flex;gap:6px;margin:9px 0}
.kpi div{flex:1;background:#f3f6f9;border-radius:6px;padding:6px 4px;text-align:center;font-size:10.5px;color:#556}
.kpi b{display:block;font-size:15px;color:#b2182b;margin-bottom:1px}
h4{margin:11px 0 5px;font-size:12.5px;border-top:1px solid #e6e6e6;padding-top:8px;color:#333}
.lg{display:flex;align-items:center;gap:6px;margin:2px 0}
.sw{width:15px;height:11px;border:1px solid #bbb;border-radius:2px}
.dot{width:11px;height:11px;border-radius:50%;border:1px solid #fff;box-shadow:0 0 0 1px #bbb}
select,input{width:100%;padding:5px;font-size:12px;border:1px solid #ccd;border-radius:5px;box-sizing:border-box}
.row{cursor:pointer;padding:4px 5px;border-radius:5px;display:flex;justify-content:space-between;gap:6px;align-items:center}
.row:hover{background:#eaf3ff}
.row .v{color:#b2182b;font-weight:600;white-space:nowrap;font-size:11.5px}
.note{color:#889;font-size:10.5px;line-height:1.5;margin-top:6px}
#detail{background:#fffdf5;border:1px solid #f0e3b8;border-radius:7px;padding:9px;margin-top:8px;display:none}
#detail h5{margin:0 0 5px;font-size:13px}
.bar{height:7px;background:#e8e8e8;border-radius:4px;overflow:hidden;margin:5px 0}
.bar i{display:block;height:100%;background:#1a9850}
table{width:100%;border-collapse:collapse;font-size:11px;margin-top:4px}
td{padding:2px 3px;border-bottom:1px solid #f0f0f0}
td:last-child{text-align:right;color:#1a7a34;font-weight:600;white-space:nowrap}
.hint{position:absolute;bottom:10px;left:10px;z-index:1000;background:rgba(0,0,0,.72);color:#fff;
 padding:7px 11px;border-radius:7px;font-size:12px}
</style></head><body>
<div id="map"></div>
<div class="hint">격자를 클릭하면 확대되며 주변 300m 주차 자원이 표시됩니다</div>
<div class="pnl" id="info">
 <h2>창원시 야간 주차 미스매치</h2>
 <div class="sub">야간 <b>22:00~08:00</b> · 50m 격자<br>수요계수 1.325(실측 승용차 54.2만대 기준)</div>
 <div class="kpi">
  <div><b id="k1"></b>야간 부족(대)</div>
  <div><b id="k2"></b>개방가능(면)</div>
  <div><b id="k3"></b>흡수율</div>
 </div>

 <h4>지역으로 이동</h4>
 <select id="dsel"><option value="">— 법정동 선택 (Gap 큰 순) —</option></select>

 <div id="detail"></div>

 <h4>야간 주차부족 밀도 (50m)</h4>
 <div id="legend"></div>
 <h4>개방 후보 건물 (용도별)</h4>
 <div id="uleg"></div>
 <div class="note">원 크기 = 야간 제공가능 면수<br>
  ※ 실시간 잔여면수가 아니라, 야간에 개방 시 <b>제공 가능한 면수</b> 추정치입니다.</div>
 <h4>기존 공영주차장</h4>
 <div class="lg"><span class="dot" style="background:#2166ac"></span>공영 90개소</div>
 <h4>개방 우선순위 TOP 20</h4>
 <div id="toplist"></div>
 <div class="note">격자정렬 X≡33.99 / Y≡29.15 (mod 50) = KT 50cell 동일 체계</div>
</div>
<script>
const G=__G__, C=__C__, P=__P__, S=__S__, BR=__BR__, UC=__UC__, DL=__DL__;
k1.textContent=S.deficit.toLocaleString(); k2.textContent=S.supply.toLocaleString(); k3.textContent=S.rate+'%';

const map=L.map('map',{preferCanvas:true}).setView([35.22,128.62],12);
L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',
 {maxZoom:19,attribution:'&copy; OpenStreetMap &copy; CARTO'}).addTo(map);

const COLS=['#fee5d9','#fcae91','#fb6a4a','#de2d26','#a50f15'];
const col=v=>{for(let i=0;i<BR.length;i++) if(v<=BR[i]) return COLS[i]; return COLS[4];};
let lg='',lo=[0].concat(BR);
for(let i=0;i<COLS.length;i++)
 lg+=`<div class="lg"><span class="sw" style="background:${COLS[i]}"></span>`+
  (BR[i]===undefined?`${lo[i]}대 초과`:`${lo[i]}~${BR[i]}대`)+`</div>`;
legend.innerHTML=lg;
let ul='',seen={};
for(const k in UC){ if(seen[UC[k]])continue; seen[UC[k]]=1;
 ul+=`<div class="lg"><span class="dot" style="background:${UC[k]}"></span>${k}</div>`;}
uleg.innerHTML=ul;

// 후보 공간해시 (약 0.005도 ≈ 500m)
const HS=0.005, idx={};
C.forEach((c,i)=>{const k=Math.floor(c.la/HS)+'_'+Math.floor(c.lo/HS);(idx[k]=idx[k]||[]).push(i);});
const PI2=Math.PI/180;
function dist(a1,o1,a2,o2){const dy=(a2-a1)*110540,dx=(o2-o1)*88800;return Math.hypot(dx,dy);}
function near(la,lo,R){
 const out=[],r=Math.ceil(R/500);
 const bi=Math.floor(la/HS),bj=Math.floor(lo/HS);
 for(let i=-r;i<=r;i++)for(let j=-r;j<=r;j++){
  const arr=idx[(bi+i)+'_'+(bj+j)]; if(!arr)continue;
  arr.forEach(k=>{const d=dist(la,lo,C[k].la,C[k].lo); if(d<=R) out.push([k,d]);});
 }
 return out.sort((a,b)=>a[1]-b[1]);
}

const gl=L.layerGroup(), cl=L.layerGroup(), pl=L.layerGroup();
let ring=null, hi=[];
function clearHi(){ hi.forEach(m=>map.removeLayer(m)); hi=[]; if(ring){map.removeLayer(ring);ring=null;} }

function showArea(la,lo,label,deficit){
 clearHi();
 map.setView([la,lo],17);
 ring=L.circle([la,lo],{radius:300,color:'#1a9850',weight:2,dashArray:'6,4',
   fillColor:'#1a9850',fillOpacity:.06}).addTo(map);
 const ns=near(la,lo,300);
 let sup=0,rowsH='';
 ns.slice(0,14).forEach(([k,d])=>{const c=C[k];sup+=c.s;
  rowsH+=`<tr><td>${(c.n||c.u).slice(0,14)}<br><span style="color:#899;font-size:10px">${c.u} · ${Math.round(d)}m</span></td><td>${c.s}면</td></tr>`;});
 ns.forEach(([k])=>{const c=C[k];
  hi.push(L.circleMarker([c.la,c.lo],{radius:9,color:'#1a9850',weight:2,fill:false}).addTo(map));});
 const pct=deficit>0?Math.min(100,Math.round(sup/deficit*100)):100;
 detail.style.display='block';
 detail.innerHTML=`<h5>${label}</h5>`+
  `<div style="font-size:11.5px;color:#556">도보 300m 반경 분석</div>`+
  `<div style="margin:6px 0;font-size:12.5px">야간 주차부족 <b style="color:#b2182b">${Math.round(deficit)}대</b>`+
  ` · 개방가능 <b style="color:#1a7a34">${Math.round(sup)}면</b></div>`+
  `<div class="bar"><i style="width:${pct}%"></i></div>`+
  `<div style="font-size:11.5px">충족률 <b>${pct}%</b> · 주변 개방후보 <b>${ns.length}곳</b></div>`+
  (rowsH?`<table>${rowsH}</table>`:`<div class="note">반경 내 개방 가능한 건물이 없습니다 → 공영주차장 신설 검토 구간</div>`);
 detail.scrollIntoView({behavior:'smooth',block:'nearest'});
}

G.forEach(g=>{
 if(g[4]<=0) return;
 L.rectangle([[g[0],g[1]],[g[2],g[3]]],{color:col(g[4]),weight:0,
   fillColor:col(g[4]),fillOpacity:.72})
  .on('click',()=>showArea(g[7],g[8],`선택 지점 (가구 ${g[5]})`,g[4]))
  .bindTooltip(`가구 ${g[5]} · 부족 <b>${g[4]}대</b>`,{sticky:true})
  .addTo(gl);
});
gl.addTo(map);

const marks=[];
C.forEach((c,i)=>{
 const m=L.circleMarker([c.la,c.lo],{radius:Math.max(3.5,Math.min(16,Math.sqrt(c.s)*1.25)),
  color:'#fff',weight:1,fillColor:UC[c.u]||'#888',fillOpacity:.92});
 m.bindPopup(`<b>${c.n||'(건물명 없음)'}</b><br><span style="color:#666">${c.u}</span><br>`+
  `<span style="font-size:11px;color:#888">${c.a}</span><hr style="margin:5px 0">`+
  `총 주차 ${c.p}면<br><b style="color:#1a7a34;font-size:14px">야간 제공가능 ${c.s}면</b>`);
 m.on('click',()=>showArea(c.la,c.lo,c.n||c.u,0));
 m.addTo(cl); marks.push(m);
});
cl.addTo(map);

P.forEach(p=>L.circleMarker([p.la,p.lo],{radius:5.5,color:'#fff',weight:1.2,
 fillColor:'#2166ac',fillOpacity:.95})
 .bindPopup(`<b>${p.n}</b><br>${p.y} 공영 · <b>${p.c}면</b><br>평일 ${p.t}`).addTo(pl));
pl.addTo(map);

L.control.layers(null,{'① 야간 주차부족 (50m 격자)':gl,'② 개방 후보 건물':cl,'③ 기존 공영주차장':pl},
 {collapsed:false,position:'topleft'}).addTo(map);

DL.forEach((d,i)=>dsel.add(new Option(`${d.n} — 부족 ${d.d}대 / 가능 ${d.s}면`,i)));
dsel.onchange=e=>{const v=e.target.value; if(v==='')return;
 const d=DL[v]; showArea(d.la,d.lo,d.n,d.d);};

let tl='';
C.slice(0,20).forEach((c,i)=>{
 tl+=`<div class="row" data-i="${i}"><span>${i+1}. ${(c.n||c.a).slice(0,16)}</span><span class="v">${c.s}면</span></div>`;});
toplist.innerHTML=tl;
document.querySelectorAll('#toplist .row').forEach(el=>{
 el.onclick=()=>{const i=+el.dataset.i,c=C[i];map.setView([c.la,c.lo],17);marks[i].openPopup();showArea(c.la,c.lo,c.n||c.u,0);};});

if(G.length) map.fitBounds(L.latLngBounds(G.map(g=>[[g[0],g[1]],[g[2],g[3]]]).flat()));
</script></body></html>"""

html = (HTML.replace("__G__", json.dumps(gf))
            .replace("__C__", json.dumps(cf, ensure_ascii=False))
            .replace("__P__", json.dumps(pf, ensure_ascii=False))
            .replace("__S__", json.dumps(stats))
            .replace("__BR__", json.dumps(BREAKS))
            .replace("__UC__", json.dumps(USE_COLOR, ensure_ascii=False))
            .replace("__DL__", json.dumps(dl, ensure_ascii=False)))
open(OUT, "w", encoding="utf-8").write(html)
print("ok grid=%d cand=%d pub=%d dong=%d breaks=%s -> %.2f MB"
      % (len(gf), len(cf), len(pf), len(dl), BREAKS, os.path.getsize(OUT) / 1024**2))
