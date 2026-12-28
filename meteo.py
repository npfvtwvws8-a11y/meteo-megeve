"""Météo Megève — version Web 13. Auteur du projet : Théophile Paget.

Génère les données d'un site statique. Python 3.10+ ; aucune dépendance.
Les modèles sont fusionnés par disponibilité et échéance, sans remplissage
artificiel des valeurs manquantes. Les coefficients sont expérimentaux.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo
import argparse
import json
import math
import shutil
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
    ("ICON CH1", "meteoswiss_icon_ch1", "CH", 25, 2),
    ("ICON CH2", "meteoswiss_icon_ch2", "CH", 25, 5),
    ("AROME HD", "meteofrance_arome_france_hd", "FR", 30, 2),
    ("ARPEGE", "meteofrance_arpege_europe", "FR", 12, 4),
    ("ECMWF IFS 9 km", "ecmwf_ifs", "ECMWF", 22, 11),
    ("ICON EU", "icon_eu", "DWD", 12, 7),
    ("GFS", "ncep_gfs_global", "NOAA", 9, 11),
    ("GEM", "cmc_gem_gdps", "CMC", 7, 11),
    ("UKMO", "ukmo_global_deterministic_10km", "UKMO", 10, 7),
]
VARS = ["temperature_2m", "relative_humidity_2m", "precipitation", "snowfall",
        "wind_speed_10m", "wind_gusts_10m", "wind_direction_10m", "cloud_cover",
        "freezing_level_height", "is_day", "precipitation_probability"]
FIELDS = ["temperature_2m", "precipitation", "neige", "wind_speed_10m",
          "wind_gusts_10m", "wind_direction_10m", "cloud_cover",
          "freezing_level_height", "temperature_humide", "is_day"]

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
    name, _, group, w, _ = model
    if name in ("AROME HD", "ICON CH1"):
        w *= 1.7 if hour < 24 else 1.2 if hour < 36 else .75
    if name == "ICON CH2" and hour < 48:
        w *= 1.3
    if group == "ECMWF" and hour >= 48:
        w *= 1.6
    if variable in ("neige", "precipitation") and name in ("AROME HD", "ICON CH1", "ICON CH2") and hour < 36:
        w *= 1.2
    return w

def combine(samples, variable):
    # Chaque famille contribue au plus avec son plus grand poids :
    # CH1/CH2 et AROME/ARPEGE ne comptent pas comme deux sources indépendantes.
    groups = {}
    for value, w, group in samples:
        groups.setdefault(group, []).append((value, w))
    weighted = []
    for items in groups.values():
        scale = max(w for _, w in items)/sum(w for _, w in items)
        weighted.extend((value, w*scale) for value, w in items)
    if not weighted:
        return None
    den = sum(w for _, w in weighted)
    if variable == "wind_direction_10m":
        x = sum(w*math.cos(math.radians(v)) for v,w in weighted)
        y = sum(w*math.sin(math.radians(v)) for v,w in weighted)
        return math.degrees(math.atan2(y,x)) % 360 if math.hypot(x,y) > .1*den else None
    return sum(v*w for v,w in weighted)/den

def quantile(values, q):
    a = sorted(values)
    pos = (len(a)-1)*q
    i = int(pos)
    return a[i] + (a[min(i+1,len(a)-1)]-a[i])*(pos-i)

def snow_range(data, dates, site_index, start, end):
    # Dispersion des totaux par modèle sur une fenêtre commune et complète.
    # Ce n'est pas un intervalle probabiliste calibré.
    window = dates[start:end]
    totals = []
    groups = {}
    if not window:
        return None
    for model in MODELS:
        name, _, group, _, _ = model
        if name not in data:
            continue
        a = [data[name][site_index].get(t, {}).get("neige") for t in window]
        if all(valid(v) for v in a):
            groups.setdefault(group, []).append(sum(a))
    totals = [median(v) for v in groups.values()]
    if len(totals) < 3:
        return None
    lo, hi = quantile(totals, .15), quantile(totals, .85)
    # Bornes arrondies vers l'extérieur, à cinq centimètres pour les gros épisodes.
    step = 5 if hi >= 10 else 1
    return [int(math.floor(lo/step)*step), int(math.ceil(hi/step)*step), len(totals)]

def calculate():
    now = datetime.now(UTC)
    first = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    # Dix jours calendaires français : aujourd'hui (partiel) et les neuf suivants.
    end_local = datetime.combine(now.astimezone(PARIS).date()+timedelta(days=10),
                                 datetime.min.time(), tzinfo=PARIS)
    dates = []
    t = first
    while t < end_local.astimezone(UTC):
        dates.append(t)
        t += timedelta(hours=1)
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
        count, probs = [], []
        for i,dt in enumerate(dates):
            count.append(len({m[2] for m in MODELS if m[0] in data and valid(
                        data[m[0]][j].get(dt,{}).get("temperature_2m"))}))
            p = best[j].get(dt, {}).get("precipitation_probability")
            # Les probabilités suisses sont natives des ensembles ICON-CH :
            # en priorité à court terme, la CH1 puis la CH2 si disponible.
            for swiss in ("ICON CH1","ICON CH2"):
                q = data.get(swiss, [{},{}])[j].get(dt, {}).get("precipitation_probability")
                if valid(q):
                    p = q
                    break
            probs.append(p if valid(p) else None)
            for k in FIELDS:
                samples = []
                for m in MODELS:
                    if m[0] not in data:
                        continue
                    v = data[m[0]][j].get(dt,{}).get(k)
                    if valid(v):
                        samples.append((v, weight(m, i, k), m[2]))
                x = combine(samples, k)
                values[k].append(round(x, 2) if valid(x) else None)
        if sum(valid(v) for v in values["temperature_2m"])/len(dates) < .85:
            raise RuntimeError("Couverture insuffisante à " + site["name"])
        # Ajouter la dispersion par station : fenêtres 12 h, puis 120 h.
        windows = {str(i): snow_range(data,dates,j,i,min(i+12,len(dates)))
                   for i in range(min(55,len(dates)))}
        five = {str(i): snow_range(data,dates,j,i,min(i+120,len(dates)))
                for i in range(min(8,len(dates)))}
        output["sites"].append(dict(site, values=values, families=count, ranges=windows,
                                     range5=five, _probs=probs))
    # LPN : interpolation de la température humide entre les deux altitudes.
    # Si le gradient est peu fiable, repli vers l'isotherme 0°C - 200 m.
    a,b = output["sites"]
    for s in (a,b):
        limits=[]
        for i,p in enumerate(s["_probs"]):
            l = None
            if valid(p) and p > 90:
                t1,t2=a["values"]["temperature_humide"][i],b["values"]["temperature_humide"][i]
                if valid(t1) and valid(t2) and .003 <= (t1-t2)/900 <= .012:
                    l = 1100 + (t1-.5)*900/(t1-t2)
                if not valid(l) or not 700 <= l <= 3500:
                    f=s["values"]["freezing_level_height"][i]
                    l=f-200 if valid(f) else None
                if valid(l) and not 700 <= l <= 3500:
                    l = None
            limits.append(round(l/100)*100 if valid(l) else None)
        s["limit"] = limits
        del s["_probs"] # jamais affichées ni exportées
    print("Modèles utilisés :", ", ".join(data))
    print("Indisponibilités :", errors)
    return output

def main():
    parser = argparse.ArgumentParser(description="Génère Météo Megève pour une publication web.")
    parser.add_argument("--out", default="public", help="Dossier de sortie")
    args = parser.parse_args()
    data = calculate()
    dest = ROOT / args.out
    shutil.copytree(ROOT/"site", dest, dirs_exist_ok=True)
    (dest/"forecast.json").write_text(json.dumps(data, ensure_ascii=False, allow_nan=False),
                                       encoding="utf-8")
    print(f"Site généré dans {dest}. Lancer python3 -m http.server 8000 --directory {dest}")

if __name__ == "__main__":
    main()
