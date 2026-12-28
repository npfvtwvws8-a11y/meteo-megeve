"""Météo Megève — V12.0 — réconstitution Web. Auteur du projet : Théophile Paget.

Génère les données d'un site statique. Python 3.10+ ; aucune dépendance.
Les modèles sont fusionnés par disponibilité et échéance, sans remplissage
artificiel des valeurs manquantes. Les coefficients sont expérimentaux.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import argparse
import json
import math
import urllib.parse
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
PARIS = ZoneInfo("Europe/Paris")
UTC = timezone.utc
SITES = [
    dict(name="Megève", altitude=1100, lat=45.85675, lon=6.61810),
    dict(name="Côte 2000", altitude=2000, lat=45.81000, lon=6.64500),
]
# nom, identifiant Open-Meteo, groupe, poids, nombre de jours demandés
MODELS = [
    ("ICON CH1", "meteoswiss_icon_ch1", "CH", 30, 2),
    ("ICON CH2", "meteoswiss_icon_ch2", "CH", 30, 5),
    ("AROME HD", "meteofrance_arome_france_hd", "FR", 35, 2),
    ("ARPEGE", "meteofrance_arpege_europe", "FR", 15, 4),
    ("ECMWF", "ecmwf_ifs025", "ECMWF", 30, 11),
    ("ICON EU", "icon_eu", "DWD", 15, 5),
    ("GFS", "ncep_gfs_global", "NOAA", 15, 11),
    ("GEM", "cmc_gem_gdps", "CMC", 10, 10),
    ("UKMO", "ukmo_global_deterministic_10km", "UKMO", 15, 7),
]
VARS = ["temperature_2m", "relative_humidity_2m", "precipitation", "snowfall",
        "wind_speed_10m", "wind_gusts_10m", "wind_direction_10m", "cloud_cover",
        "freezing_level_height", "is_day", "pressure_msl"]
FIELDS = ["temperature_2m", "precipitation", "neige", "wind_speed_10m",
          "wind_gusts_10m", "wind_direction_10m", "cloud_cover",
          "freezing_level_height", "temperature_humide", "is_day",
          "relative_humidity_2m", "pressure_msl"]

def valid(x):
    return isinstance(x, (int, float)) and math.isfinite(x)

def clamp(x, low, high):
    return max(low, min(high, x))

def wet_bulb(t, rh):
    # Approximation de Stull : ne pas extrapoler hors de son domaine.
    if not valid(t) or not valid(rh) or not -20 <= t <= 50 or not 5 <= rh <= 100:
        return None
    rh = min(rh, 99)
    return (t*math.atan(.151977*math.sqrt(rh+8.313659)) + math.atan(t+rh)
            - math.atan(rh-1.676331) + .00391838*rh**1.5*math.atan(.023101*rh)
            - 4.686035)

def snowfall(row):
    # cm de neige fraîche tombante estimée ; ni hauteur au sol ni tassement.
    t, rh, p, s, w = (row.get(k) for k in ("temperature_2m", "relative_humidity_2m",
                                            "precipitation", "snowfall", "wind_speed_10m"))
    tw = wet_bulb(t, rh)
    row["temperature_humide"] = tw
    physical = None
    if valid(p) and valid(tw) and valid(t) and valid(w):
        density = clamp(70 + 4*max(t+10, 0) + .5*w, 50, 220)
        fraction = 1/(1+math.exp(clamp(3.5*(tw-.5), -60, 60)))
        physical = 100*max(p, 0)*fraction/density
    if valid(s):
        return max(0, .65*s+.35*physical) if valid(physical) else max(0, s)
    return physical

def request(model, days, variables):
    params = dict(latitude=",".join(str(s["lat"]) for s in SITES),
                  longitude=",".join(str(s["lon"]) for s in SITES),
                  elevation=",".join(str(s["altitude"]) for s in SITES),
                  models=model, forecast_days=days, timezone="GMT", wind_speed_unit="kmh",
                  hourly=",".join(variables))
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=35) as response:
        payload = json.load(response)
    if not isinstance(payload, list) or len(payload) != len(SITES):
        raise ValueError("Nombre de sites inattendu")
    results = []
    for entry in payload:
        h = entry["hourly"]
        rows = {}
        for i, t in enumerate(h["time"]):
            dt = datetime.fromisoformat(t).replace(tzinfo=UTC)
            r = {k: (h[k][i] if k in h and i < len(h[k]) and valid(h[k][i]) else None)
                 for k in variables}
            r["neige"] = snowfall(r)
            rows[dt] = r
        results.append(rows)
    return results

def acquire(model):
    name, ident, _, _, days = model
    try:
        try:
            data = request(ident, days, VARS)
        except urllib.error.HTTPError as error:
            if error.code != 400:
                raise
            data = request(ident, days, [v for v in VARS if v not in
                           ("freezing_level_height", "precipitation_probability", "is_day")])
        return name, data, None
    except Exception as e:
        return name, None, str(e)

def weight(model, hour, variable):
    # Pondérations retrouvées de la V12 : renforcement régional à court terme,
    # global et ECMWF aux échéances lointaines.
    name, _, group, w, _ = model
    if name in ("AROME HD", "ICON CH1"):
        w *= 2 if hour < 12 else 1.7 if hour < 24 else 1.3 if hour < 36 else .8
    if name == "ICON CH2" and hour < 48:
        w *= 1.5
    if group == "ECMWF":
        if hour >= 48:
            w *= 1.5
        if hour >= 120:
            w *= 1.3
    if name in ("GFS", "GEM", "UKMO"):
        if hour >= 72:
            w *= 1.3
        if hour >= 120:
            w *= 1.2
    if variable in ("neige", "precipitation") and name in ("AROME HD", "ICON CH1", "ICON CH2") and hour < 36:
        w *= 1.3
    return w

def combine(samples, variable):
    # Moyenne pondérée directe de la V12, pas de rééquilibrage par famille.
    if not samples:
        return None
    den = sum(w for _, w, _ in samples)
    if variable == "wind_direction_10m":
        x = sum(w*math.cos(math.radians(v)) for v,w,_ in samples)
        y = sum(w*math.sin(math.radians(v)) for v,w,_ in samples)
        return math.degrees(math.atan2(y,x)) % 360 if math.hypot(x,y) > .1*den else None
    return sum(v*w for v,w,_ in samples)/den

def quantile(values, q):
    a = sorted(values)
    pos = (len(a)-1)*q
    i = int(pos)
    return a[i] + (a[min(i+1,len(a)-1)]-a[i])*(pos-i)

def snow_range(data, dates, site_index, start, end):
    # Dispersion inter-modèles, non pas intervalle probabiliste.
    window = dates[start:end]
    totals = []
    if not window:
        return None
    for model in MODELS:
        name = model[0]
        if name not in data:
            continue
        a = [data[name][site_index].get(t, {}).get("neige") for t in window]
        if all(valid(v) for v in a):
            totals.append(sum(a))
    if len(totals) < 3:
        return None
    lo, hi = quantile(totals, .10), quantile(totals, .90)
    return dict(lo=round(lo,1), hi=round(hi,1), n=len(totals),
                accord=round(100*sum(v >= 1 for v in totals)/len(totals)))

def calculate():
    now = datetime.now(UTC)
    first = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    dates = [first + timedelta(hours=i) for i in range(240)]
    data, errors = {}, {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(acquire, m):m[0] for m in MODELS}
        prob_job = pool.submit(request, "best_match", 11, ["precipitation_probability","is_day"])
        for task in as_completed(jobs):
            name, result, error = task.result()
            if error:
                errors[name] = error
            elif any(valid(r.get("temperature_2m")) for sr in result for dt,r in sr.items() if dt in dates):
                data[name] = result
            else:
                errors[name] = "Aucune donnée future exploitable"
        try:
            best = prob_job.result()
        except Exception as e:
            best = [{}, {}]
            errors["Probabilité / jour-nuit"] = str(e)
    if not data:
        raise RuntimeError("Aucun modèle météo disponible : publication annulée.")
    output = {"generated": now.isoformat(), "dates": [t.isoformat() for t in dates],
              "sites": [], "models": list(data), "unavailable": list(errors)}
    for j,site in enumerate(SITES):
        values = {k:[] for k in FIELDS}
        count, probs, low, high = [], [], [], []
        for i,dt in enumerate(dates):
            count.append(sum(1 for m in MODELS if m[0] in data and valid(
                         data[m[0]][j].get(dt,{}).get("temperature_2m"))))
            p = best[j].get(dt, {}).get("precipitation_probability")
            probs.append(p if valid(p) else None)
            for k in FIELDS:
                samples = []
                for m in MODELS:
                    if m[0] not in data:
                        continue
                    v = data[m[0]][j].get(dt,{}).get(k)
                    if valid(v):
                        samples.append((v, weight(m, i, k), m[2]))
                if k == "temperature_2m":
                    vals = [v for v,_,_ in samples]
                    low.append(round(quantile(vals,.1),2) if len(vals)>=3 else None)
                    high.append(round(quantile(vals,.9),2) if len(vals)>=3 else None)
                x = combine(samples, k)
                values[k].append(round(x, 2) if valid(x) else None)
        if sum(valid(v) for v in values["temperature_2m"])/len(dates) < .85:
            raise RuntimeError("Couverture insuffisante à " + site["name"])
        windows = {str(i): snow_range(data,dates,j,i,min(i+12,len(dates)))
                   for i in range(55)}
        five = {str(i): snow_range(data,dates,j,i,i+120) for i in range(8)}
        output["sites"].append(dict(site, values=values, counts=count, ranges=windows,
                                     range5=five, low=low, high=high, _probs=probs))
    # V12 : gradient de température humide entre village et sommet.
    # Aucune extrapolation alternative lorsque le gradient est insuffisant.
    a,b = output["sites"]
    for s in (a,b):
        limits=[]
        for i,p in enumerate(s["_probs"]):
            l = None
            if valid(p) and p > 90:
                t1,t2=a["values"]["temperature_humide"][i],b["values"]["temperature_humide"][i]
                if valid(t1) and valid(t2) and (t1-t2)/900 > .003:
                    l = 1100 + (t1-.5)*900/(t1-t2)
                if valid(l) and not 800 <= l <= 2300:
                    l = None
            limits.append(round(l,0) if valid(l) else None)
        s["limit"] = limits
        del s["_probs"]
    print("Modèles utilisés :", ", ".join(data))
    print("Indisponibilités :", errors)
    return output


# Interface HTML, feuille de style, pictogrammes et logo embarqués.
HTML = r'''<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Météo Megève</title><style>__STYLE__</style></head>
<body><main>
<header><div><h1>Météo Megève</h1><p>Prévisions locales multi-modèles – Massif du Mont-Blanc</p><p id="status" class="date">Chargement…</p></div><img src="data:image/png;base64,__LOGO__" alt="Météo Megève"></header>
<nav class="navigation" aria-label="Altitude"><button id="s0" class="active" aria-pressed="true">Megève – 1 100 m</button><button id="s1" aria-pressed="false">Côte 2000 – 2 000 m</button></nav>
<div id="content"></div>
<footer><strong>Météo Megève – Théophile Paget</strong><br>Prévision expérimentale indépendante • V12 Web (reconstitution)<br>Données <a href="https://open-meteo.com/">Open-Meteo</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>) – MétéoSuisse, Météo-France, ECMWF, DWD, NOAA, CMC, UK Met Office. Traitements Météo Megève.<br>Ne pas utiliser ces prévisions pour des décisions de sécurité en montagne. Consulter les bulletins officiels.</footer>
</main><script id="forecast-data" type="application/json">__DATA__</script><script>__SCRIPT__</script></body></html>
'''

STYLE = r'''*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#d9f1f0;color:#171717;font:13px Arial,Helvetica,sans-serif}
main{max-width:1120px;margin:0 auto;background:#f7fcfc;min-height:100vh;border-left:1px solid #aebcbc;border-right:1px solid #aebcbc;padding:0 12px 12px}
header{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:12px 15px 10px;background:#d9f1f0;border:1px solid #a8b8b8;border-top:none;min-height:104px}
header h1{font-size:28px;line-height:1.1;margin:0 0 7px;letter-spacing:-.4px}header p{margin:4px 0}header .date{font-size:11px;color:#444}header img{width:128px;max-width:32%;height:auto;object-fit:contain;mix-blend-mode:multiply}
.navigation{display:flex;position:sticky;top:0;z-index:5;border:1px solid #8e9da0;margin:9px 0 12px;background:#d9f1f0}
.navigation button{font:700 14px Arial;flex:1;background:#e6eeef;color:#202020;border:0;padding:10px;cursor:pointer}
.navigation button+button{border-left:1px solid #8e9da0}.navigation button.active{background:#b1d6d4;box-shadow:inset 0 -3px #4f7372}
h2{font-size:15px;margin:18px 0 6px;padding:6px 9px;border:1px solid #a3aeb1;background:#dfdfeb;color:#171717}
h3{margin:0 0 8px;font-size:15px}.bulletin{background:#f9fbfb;border:1px solid #a9b8b8;padding:11px 12px;line-height:1.48}
.bulletin p{margin:0 0 5px}.bulletin p:last-child{margin:0}.scroll{overflow-x:auto;margin:0 0 7px}
table{width:100%;border-collapse:collapse;font:13px Arial;text-align:center;white-space:nowrap;table-layout:auto;font-variant-numeric:tabular-nums}
th,td{border:1px solid #9faeb0;padding:5px 5px;line-height:1.2}th{background:#d9d9e7;font-weight:normal}.resume th{font-weight:bold}.resume td{background:#e2f5f3}.resume .rowhead,.neige .rowhead{background:#dcdfea;text-align:left}.resume td,.resume th{min-width:60px}.resume .jour{font-size:11px}
.picto{width:42px;height:36px;display:inline-block;vertical-align:middle}.meteo .picto{width:30px;height:27px}.meteo tbody tr{background:#d9f1f0}.meteo tbody tr.alt{background:#dce7f1}.meteo tr.long{background:#e6e9e9}.meteo tr.first td,.meteo tr.first th{border-top:2px solid #8d999a}
.meteo .datecell{font-weight:bold;background:#c9e6e2;min-width:80px;text-align:left}.meteo tr.alt .datecell{background:#cedde8}.meteo tr.long .datecell{background:#dadfdf}
.meteo td.p{background:#c9e8ef}.temp{font-weight:bold}.cold{color:#235fa8}.warm{color:#a63631}.neige td{background:#e1f1f3}.neige .snowy{background:#cbddee;font-weight:bold}
.graphique{border:1px solid #a9b8b8;background:#fff;margin:3px 0 5px;padding:6px}.graphique svg{display:block;width:100%;height:auto}
.legend{display:flex;justify-content:center;gap:16px;flex-wrap:wrap;font-size:11px;padding:5px}.legend i{display:inline-block;width:20px;height:8px;vertical-align:middle;margin-right:4px}.note{font-size:11px;color:#454545;line-height:1.45;margin:4px 1px 9px}
.warning{padding:9px;border:1px solid #bca475;background:#fff4db;color:#584421;margin-bottom:8px}
footer{border-top:1px solid #9aabad;margin-top:18px;text-align:center;font-size:11px;color:#444;padding:10px;line-height:1.5}footer a{color:inherit}
@media(max-width:700px){main{padding:0 5px 10px}header{padding:8px;min-height:86px}header h1{font-size:24px}header img{width:105px}header p{font-size:11px}.navigation button{font-size:12px}.resume{min-width:730px}.meteo{min-width:715px}.neige{min-width:460px}table{font-size:12px}.bulletin{padding:9px}.graphique{overflow-x:auto}.graphique svg{min-width:500px}}
'''

SCRIPT = r'''"use strict";
const $=id=>document.getElementById(id);
const F=JSON.parse($("forecast-data").textContent);
let station=0;
const valid=x=>typeof x==="number"&&Number.isFinite(x);
const fmt=(x,n=0)=>valid(x)?x.toFixed(n).replace(".",","):"—";
const sum=a=>a.length&&a.every(valid)?a.reduce((s,x)=>s+x,0):null;
const avg=a=>a.length&&a.every(valid)?sum(a)/a.length:null;
const min=a=>a.length&&a.every(valid)?Math.min(...a):null;
const max=a=>a.length&&a.every(valid)?Math.max(...a):null;
const dt=(d,opts)=>new Intl.DateTimeFormat("fr-FR",{timeZone:"Europe/Paris",...opts}).format(new Date(d));
const date=d=>dt(d,{weekday:"short",day:"numeric",month:"short"});
const hh=d=>dt(d,{hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
const dayKey=d=>dt(d,{year:"numeric",month:"2-digit",day:"2-digit"});
const tempClass=x=>!valid(x)?"":x<=0?"cold":x>=10?"warm":"";
function picto(kind,label,small=false){
  let sun='<g stroke="#c49120" stroke-width="1.7" stroke-linecap="round"><circle cx="23" cy="21" r="8" fill="#ffdb58"/><path d="M23 7v4m0 20v4M9 21h4m20 0h4M13 11l3 3m14 14 3 3m0-20-3 3M16 28l-3 3"/></g>';
  let moon='<path d="M29 9A14 14 0 1 0 37 31 16 16 0 0 1 29 9Z" fill="#f3dc8a" stroke="#ad9a5c" stroke-width="1.5"/>';
  let cloud='<path d="M13 32a7 7 0 1 1 1-14 10 10 0 0 1 19-4 9 9 0 1 1 5 18Z" fill="#d9e3eb" stroke="#73899a" stroke-width="1.5"/>';
  let rain='<g stroke="#376caa" stroke-width="2" stroke-linecap="round"><path d="m18 35-2 5m10-5-2 5m10-5-2 5"/></g>';
  let flakes='<g stroke="#3678a4" stroke-width="1.2"><path d="M16 34v9m-4-7 8 5m-8 0 8-5M31 34v9m-4-7 8 5m-8 0 8-5"/></g>';
  let colors={sun,moon,part:'<g transform="translate(-8 -4) scale(.8)">'+sun+'</g>'+cloud,cloud,rain:cloud+rain,snow:cloud+flakes,mix:cloud+rain+flakes};
  return '<svg class="picto" viewBox="0 0 48 46" role="img" aria-label="'+label+'"><title>'+label+'</title>'+(colors[kind]||'<text x="24" y="25" text-anchor="middle" fill="#666">—</text>')+'</svg>';
}
function condition(p,s,c,light,n=1){
  if(valid(p)&&p>=.12*n){
    if(valid(s)&&s>=.14*n)return {kind:"snow",label:"Neige"};
    if(valid(s)&&s>=.04*n)return {kind:"mix",label:"Pluie et neige"};
    return {kind:"rain",label:"Pluie"};
  }
  if(!valid(p)||!valid(c))return {kind:"unknown",label:"Indéterminé"};
  if(c>=80)return {kind:"cloud",label:"Couvert"};
  if(c>=35)return {kind:light>=.5?"part":"cloud",label:"Nuageux / éclaircies"};
  return {kind:light>=.5?"sun":"moon",label:"Dégagé"};
}
function circular(a){
  if(!a.length||!a.every(valid))return null;
  let x=a.reduce((s,v)=>s+Math.cos(v*Math.PI/180),0),y=a.reduce((s,v)=>s+Math.sin(v*Math.PI/180),0);
  return Math.hypot(x,y)>.1*a.length?(Math.atan2(y,x)*180/Math.PI+360)%360:null;
}
function dir(v){return valid(v)?["N","NE","E","SE","S","SO","O","NO"][Math.round(v/45)%8]:"—"}
function snowText(x){
  if(!valid(x))return "quantités encore incertaines";
  if(x<.5)return "pas de chute notable";
  if(x<3)return "de simples flocons ou quelques centimètres";
  if(x<10)return "quelques centimètres";
  if(x<25)return "une dizaine à une vingtaine de centimètres";
  if(x<50)return "plusieurs dizaines de centimètres";
  if(x<100)return "un épisode neigeux marqué, avec plusieurs dizaines de centimètres";
  return "un épisode neigeux potentiellement très important";
}
function spreadText(r){
  if(!r)return "—";
  if(r.hi<.5)return "moins de 1 cm";
  let step=r.hi>=10?5:1,lo=Math.floor(r.lo/step)*step,hi=Math.ceil(r.hi/step)*step;
  return lo===hi?fmt(lo)+" cm":fmt(lo)+" à "+fmt(hi)+" cm";
}
function get(s,k,i,j){return s.values[k].slice(i,j)}
function stats(s,i,j,forceDay=false){
  let n=j-i,t=get(s,"temperature_2m",i,j),p=sum(get(s,"precipitation",i,j)),
      sn=sum(get(s,"neige",i,j)),cloud=avg(get(s,"cloud_cover",i,j)),
      light=forceDay?1:avg(get(s,"is_day",i,j));
  return {i,j,n,t:avg(t),low:min(t),high:max(t),p,sn,cloud,
          rh:avg(get(s,"relative_humidity_2m",i,j)),pres:avg(get(s,"pressure_msl",i,j)),
          wind:avg(get(s,"wind_speed_10m",i,j)),gust:max(get(s,"wind_gusts_10m",i,j)),
          direction:circular(get(s,"wind_direction_10m",i,j)),
          models:min(s.counts.slice(i,j)),weather:condition(p,sn,cloud,light,n)};
}
function daily(s,start,end=F.dates.length){
  let groups=[];
  for(let i=start;i<end;){
    let j=i+1;while(j<end&&dayKey(F.dates[i])===dayKey(F.dates[j]))j++;
    groups.push(stats(s,i,j,true));i=j;
  }
  return groups;
}
const td=(s,cls="")=>'<td class="'+cls+'">'+s+'</td>';
const temp=(v,n=1)=>'<span class="temp '+tempClass(v)+'">'+fmt(v,n)+'</span>';
function section(t,content){return '<h2>'+t+'</h2>'+content;}
function description(x){
  if(!valid(x.p))return "Évolution des précipitations incertaine.";
  if(x.p<1)return "Le temps devrait rester essentiellement sec.";
  if(x.p<6)return "Quelques passages précipitants sont possibles.";
  if(x.p<20)return "Des passages perturbés sont envisageables.";
  return "Une période perturbée avec des précipitations parfois marquées se dessine.";
}
function tendance(a,b){
  if(!valid(a.t)||!valid(b.t))return "Évolution thermique encore incertaine.";
  if(b.t-a.t>2)return "Un redoux se dessine.";
  if(b.t-a.t<-2)return "Un refroidissement se dessine.";
  return "Les températures pourraient rester du même ordre.";
}
function chart(lines,start,n,unit,band=null){
  const validLines=lines.flatMap(l=>l.a.filter(valid));
  if(band)validLines.push(...band.lo.filter(valid),...band.hi.filter(valid));
  if(!validLines.length)return '<p class="note">Données indisponibles.</p>';
  const mod=unit==="°C"?2:200;
  let lo=Math.floor(Math.min(...validLines, ...(unit==="°C"?[0]:[]))/mod)*mod;
  let hi=Math.ceil(Math.max(...validLines, ...(unit==="°C"?[0]:[]))/mod)*mod;
  if(hi===lo)hi+=mod;
  const w=1000,h=255,L=54,R=24,T=14,B=35,x=i=>L+i/Math.max(1,n-1)*(w-L-R),y=v=>T+(hi-v)/(hi-lo)*(h-T-B);
  let s='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Graphique '+unit+'">';
  if(unit==="°C"&&n>120)s+='<rect x="'+x(120)+'" y="'+T+'" width="'+(w-R-x(120))+'" height="'+(h-T-B)+'" fill="#eee"/>';
  for(let q=0;q<5;q++){let v=lo+(hi-lo)*q/4;s+='<path d="M'+L+' '+y(v)+' H'+(w-R)+'" stroke="#dedede"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" text-anchor="end" font-size="12" fill="#333">'+fmt(v)+'</text>';}
  if(unit==="°C"&&lo<=0&&hi>=0)s+='<path d="M'+L+' '+y(0)+' H'+(w-R)+'" stroke="#777" stroke-dasharray="6 4"/>';
  if(band){
    let i=0;
    while(i<n){
      if(!valid(band.lo[i])||!valid(band.hi[i])){i++;continue;}
      let j=i+1;while(j<n&&valid(band.lo[j])&&valid(band.hi[j]))j++;
      let a=[];for(let k=i;k<j;k++)a.push(x(k)+","+y(band.hi[k]));for(let k=j-1;k>=i;k--)a.push(x(k)+","+y(band.lo[k]));
      if(j-i>1)s+='<polygon points="'+a.join(" ")+'" fill="#acc6dc" fill-opacity=".52"/>';i=j;
    }
  }
  for(let i=0;i<n;i++){
    let label=null;
    if(unit==="m"){if(i%12===0)label=dt(F.dates[start+i],{day:"numeric",month:"numeric"})+" "+hh(F.dates[start+i]);}
    else if(i===0||dayKey(F.dates[start+i])!==dayKey(F.dates[start+i-1]))label=dt(F.dates[start+i],{day:"numeric",month:"numeric"});
    if(label){s+='<path d="M'+x(i)+' '+T+' V'+(h-B)+'" stroke="#c9c9c9" stroke-dasharray="3 4"/><text x="'+x(i)+'" y="'+(h-10)+'" font-size="11" fill="#333" text-anchor="'+(i===0?"start":"middle")+'">'+label+'</text>';}
  }
  for(const l of lines){
    let path="",active=false;
    for(let i=0;i<n;i++){
      let v=l.a[i];if(!valid(v)){active=false;continue;}
      path+=(active?" L":" M")+x(i).toFixed(2)+" "+y(v).toFixed(2);
      if(!valid(l.a[i-1])&&!valid(l.a[i+1]))s+='<circle cx="'+x(i)+'" cy="'+y(v)+'" r="2.5" fill="'+l.color+'"/>';
      active=true;
    }
    s+='<path d="'+path+'" stroke="'+l.color+'" stroke-width="'+(l.dash?1.5:2)+'" '+(l.dash?'stroke-dasharray="5 4"':'')+' fill="none" stroke-linejoin="round"/>';
  }
  s+='</svg>';
  return '<div class="graphique">'+s+'<div class="legend">'+(band?'<span><i style="background:#b4cadf"></i>Dispersion inter-modèles P10–P90</span>':'')+lines.map(l=>'<span><i style="border-top:2px '+(l.dash?"dashed":"solid")+' '+l.color+'"></i>'+l.name+'</span>').join("")+'</div></div>';
}
function render(){
  const s=F.sites[station], now=new Date(), gen=new Date(F.generated);
  let start=F.dates.findIndex(d=>new Date(d)>now);
  $("status").textContent="Dernier calcul : "+dt(gen,{weekday:"long",day:"numeric",month:"long",year:"numeric",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
  if(start<0){$("content").innerHTML='<div class="warning">Ces prévisions sont expirées. Le prochain calcul automatique est nécessaire.</div>';return;}
  const end=F.dates.length,shortEnd=Math.min(start+48,end),midEnd=Math.min(start+120,end);
  const a=stats(s,start,shortEnd),b=stats(s,shortEnd,midEnd),c=stats(s,midEnd,end),five=stats(s,start,midEnd);
  const spread=s.range5[String(start)];
  let html=now-gen>6*3600000?'<div class="warning">Dernier calcul ancien de plus de six heures. Attention à la fraîcheur des prévisions.</div>':"";
  html+='<h2>Bulletin météorologique – '+s.name+'</h2><section class="bulletin">';
  html+='<p><b>Situation générale :</b> '+description(a)+' La température varie entre '+fmt(a.low)+' et '+fmt(a.high)+' °C au cours des 48 premières heures.</p>';
  html+='<p><b>Court terme (48 heures) :</b> '+a.weather.label+'. '+description(a)+' Pour la neige, '+snowText(a.sn)+'.</p>';
  html+='<p><b>De J+2 à J+5 :</b> '+description(b)+' '+tendance(a,b)+' Pour la neige, '+snowText(b.sn)+'.</p>';
  html+='<p><b>De J+5 à J+10 :</b> '+tendance(b,c)+' '+description(c)+' Les détails restent susceptibles d’évoluer sensiblement.</p>';
  html+='<p><b>Épisode neigeux :</b> sur les cinq premiers jours, '+snowText(five.sn)+'. '+(spread?'Fourchette indicative selon les modèles : '+spreadText(spread)+'. ':'')+'La limite pluie-neige et l’intensité des passages perturbés restent déterminantes.</p>';
  html+='<p><b>Accord des modèles :</b> '+(spread?fmt(spread.accord)+' % des '+spread.n+' modèles couvrant toute la période envisagent au moins 1 cm sur cinq jours. Il s’agit d’un accord entre scénarios, non d’une probabilité calibrée.':'Scénarios complets trop peu nombreux pour chiffrer l’accord à cinq jours.')+'</p></section>';
  const dayList=daily(s,start).slice(0,10);
  let summary='<div class="scroll"><table class="resume"><thead><tr><th>Jour</th>'+dayList.map((d,i)=>'<th>J+'+i+'<br><span class="jour">'+date(F.dates[d.i])+'</span></th>').join("")+'</tr></thead><tbody>';
  summary+='<tr>'+td("Temps","rowhead")+dayList.map(d=>td(picto(d.weather.kind,d.weather.label))).join("")+'</tr>';
  summary+='<tr>'+td("Min. (°C)","rowhead")+dayList.map(d=>td(temp(d.low,0))).join("")+'</tr>';
  summary+='<tr>'+td("Max. (°C)","rowhead")+dayList.map(d=>td(temp(d.high,0))).join("")+'</tr></tbody></table></div>';
  html+=section("Résumé des 10 prochains jours",summary);
  let table='<div class="scroll"><table class="meteo"><thead><tr><th rowspan="2">Jour</th><th rowspan="2">Heure</th><th rowspan="2">Temp.<br>°C</th><th colspan="3">Vent (km/h)</th><th rowspan="2">Précip.<br>mm</th><th rowspan="2">Humidité<br>%</th><th rowspan="2">Pression<br>hPa</th><th rowspan="2">Temps</th></tr><tr><th>Dir.</th><th>Moy.</th><th>Raf.</th></tr></thead><tbody>';
  let previous="",dayN=-1;
  for(let i=start;i<end;){
    const step=i<shortEnd?3:6,begin=new Date(new Date(F.dates[i])-3600000);
    let j=Math.min(i+step,end,i<shortEnd?shortEnd:end);
    // Garder les créneaux dans un même jour local, sans chevauchement.
    for(let k=i+1;k<j;k++){if(dayKey(new Date(new Date(F.dates[k])-3600000))!==dayKey(begin)){j=k;break;}}
    const key=dayKey(begin),first=key!==previous;if(first){dayN++;previous=key;}
    const d=stats(s,i,j);
    let row=(dayN%2?"alt ":"")+(i>=midEnd?"long ":"")+(first?"first":"");
    table+='<tr class="'+row+'">'+td(first?date(begin):"","datecell")+td(hh(begin)+"–"+hh(F.dates[j-1]))+td(temp(d.t))+td(dir(d.direction))+td(fmt(d.wind))+td(fmt(d.gust))+td(fmt(d.p,1),d.p>=.2?"p":"")+td(fmt(d.rh))+td(fmt(d.pres))+td(i<shortEnd?picto(d.weather.kind,d.weather.label):d.weather.label)+'</tr>';
    i=j;
  }
  table+='</tbody></table></div><p class="note">Heures locales · pas de trois heures sur 48 h, puis de six heures. Précipitations sur le créneau. Au-delà de J+5, les échéances sont grisées.</p>';
  html+=section("Prévisions détaillées",table);
  let sn='<div class="scroll"><table class="neige"><thead><tr><th>Créneau</th><th>Neige fraîche prévue</th><th>Scénarios des modèles</th></tr></thead><tbody>';
  for(let i=start;i<shortEnd;i+=12){
    const j=Math.min(i+12,shortEnd),d=stats(s,i,j),begin=new Date(new Date(F.dates[i])-3600000);
    sn+='<tr>'+td(date(begin)+" "+hh(begin)+" – "+date(F.dates[j-1])+" "+hh(F.dates[j-1]),"rowhead")+td(valid(d.sn)?(d.sn<.5?"moins de 1 cm":fmt(d.sn,0)+" cm"):"—",d.sn>=.5?"snowy":"")+td(spreadText(s.ranges[String(i)]))+'</tr>';
  }
  sn+='</tbody></table></div><p class="note">Quantité de neige fraîche attendue pendant chaque créneau, sans cumul progressif ni hauteur de neige au sol. Fourchettes issues de la dispersion des modèles.</p>';
  html+=section("Neige prévue – prochaines 48 heures",sn);
  const n=end-start;
  html+=section("Évolution des températures – 10 jours",chart([{name:"Température "+s.name+" (°C)",a:s.values.temperature_2m.slice(start),color:"#c13b34"}],start,n,"°C",{lo:s.low.slice(start),hi:s.high.slice(start)}));
  const lpn=s.limit.slice(start,shortEnd),zero=s.values.freezing_level_height.slice(start,shortEnd);
  html+=section("Limite pluie-neige – prochaines 48 heures",chart([{name:"Limite pluie-neige",a:lpn,color:"#235a9b"},{name:"Isotherme 0 °C",a:zero,color:"#8e9398"},{name:"Altitude "+s.name,a:Array(lpn.length).fill(s.altitude),color:"#555",dash:true}],start,lpn.length,"m")+'<p class="note">La limite pluie-neige n’est tracée que lorsque le critère de précipitations et de gradient thermique est satisfait. Les valeurs absentes ne sont pas interpolées.</p>');
  html+='<p class="note"><b>Modèles reçus :</b> '+F.models.join(" · ")+'. '+(F.unavailable.length?"Indisponibles : "+F.unavailable.join(" · ")+". ":"")+'Pondérations V12 expérimentales, sans validation statistique locale. Coordonnées des points approximatives.</p>';
  $("content").innerHTML=html;
}
for(let i=0;i<2;i++)$("s"+i).addEventListener("click",()=>{station=i;for(let j=0;j<2;j++){$("s"+j).classList.toggle("active",i===j);$("s"+j).setAttribute("aria-pressed",i===j?"true":"false");}render();});
render();
setInterval(()=>location.reload(),15*60*1000);
'''

LOGO = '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'


def main():
    parser = argparse.ArgumentParser(description="Météo Megève V12 Web — génère le site statique.")
    parser.add_argument("--out", default="public", help="Dossier de publication")
    args = parser.parse_args()
    data = calculate()
    dest = ROOT / args.out
    dest.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = HTML.replace("__STYLE__", STYLE).replace("__LOGO__", LOGO).replace("__SCRIPT__", SCRIPT).replace("__DATA__", payload)
    (dest/"index.html").write_text(page, encoding="utf-8")
    print("Site généré :", dest/"index.html")

if __name__ == "__main__":
    main()
