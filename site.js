"use strict";
const $=id=>document.getElementById(id);
let forecast=null, station=0;
const valid=x=>typeof x==="number"&&Number.isFinite(x);
const fmt=(x,n=0)=>valid(x)?x.toFixed(n).replace(".",","):"—";
const sum=a=>a.length&&a.every(valid)?a.reduce((s,x)=>s+x,0):null;
const avg=a=>a.length&&a.every(valid)?sum(a)/a.length:null;
const min=a=>a.length&&a.every(valid)?Math.min(...a):null;
const max=a=>a.length&&a.every(valid)?Math.max(...a):null;
const fmtDate=(date,opts)=>new Intl.DateTimeFormat("fr-FR",{timeZone:"Europe/Paris",...opts}).format(new Date(date));
const day=date=>fmtDate(date,{weekday:"short",day:"numeric",month:"short"});
const hour=date=>fmtDate(date,{hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
const dayKey=date=>fmtDate(date,{year:"numeric",month:"2-digit",day:"2-digit"});
const tempClass=x=>!valid(x)?"":x<=0?"cold":x>=10?"warm":"";
function weather(p,s,c,light) {
  if(valid(p)&&p>=.2){
    if(valid(s)&&s>=.15) return {icon:"❄️",text:"Neige"};
    return {icon:"🌧️",text:"Pluie"};
  }
  if(!valid(p)||!valid(c))return {icon:"—",text:"Indéterminé"};
  if(c>=80)return {icon:"☁️",text:"Couvert"};
  if(c>=35)return {icon:light>=.5?"⛅":"☁️",text:"Éclaircies"};
  return {icon:light>=.5?"☀️":"🌙",text:"Dégagé"};
}
function meanDirection(a){
  const b=a.filter(valid); if(b.length!==a.length||!b.length)return null;
  let x=b.reduce((s,d)=>s+Math.cos(d*Math.PI/180),0),y=b.reduce((s,d)=>s+Math.sin(d*Math.PI/180),0);
  return Math.hypot(x,y)<.1*b.length?null:(Math.atan2(y,x)*180/Math.PI+360)%360;
}
function direction(x){return valid(x)?["N","NE","E","SE","S","SO","O","NO"][Math.round(x/45)%8]:"—"}
function snowText(x){
  if(!valid(x))return "quantités indéterminées";
  if(x<.5)return "pas de chute notable";
  if(x<3)return "quelques flocons à quelques centimètres";
  if(x<10)return "quelques centimètres";
  if(x<25)return "une dizaine à une vingtaine de centimètres";
  if(x<50)return "plusieurs dizaines de centimètres";
  if(x<100)return "un épisode neigeux marqué, de plusieurs dizaines de centimètres";
  return "un épisode neigeux potentiellement très important";
}
function rangeText(r){return r?((r[0]===r[1]?fmt(r[0]):fmt(r[0])+" à "+fmt(r[1]))+" cm"):"—"}
function get(s,k,i,j){return s.values[k].slice(i,j)}
function stats(s,i,j) {
  let n=j-i, t=get(s,"temperature_2m",i,j), p=sum(get(s,"precipitation",i,j)),
      snow=sum(get(s,"neige",i,j)), cloud=avg(get(s,"cloud_cover",i,j));
  return {i,j,n,t:avg(t),low:min(t),high:max(t),p,snow,cloud,
          wind:avg(get(s,"wind_speed_10m",i,j)),gust:max(get(s,"wind_gusts_10m",i,j)),
          dir:meanDirection(get(s,"wind_direction_10m",i,j)),
          limit: s.limit.slice(i,j).filter(valid),
          families:min(s.families.slice(i,j)),
          weather:weather(valid(p)?p/n:null,valid(snow)?snow/n:null,cloud,avg(get(s,"is_day",i,j)))};
}
function dayGroups(s,start=0){
  let list=[],i=start;
  while(i<forecast.dates.length){
    let j=i+1;
    while(j<forecast.dates.length&&dayKey(forecast.dates[j])===dayKey(forecast.dates[i]))j++;
    list.push(stats(s,i,j));i=j;
  }
  return list;
}
function labelRange(a){return !a.length?"—":Math.min(...a)===Math.max(...a)?fmt(a[0]):fmt(Math.min(...a))+"–"+fmt(Math.max(...a))}
function cell(text,cls=""){return '<td class="'+cls+'">'+text+'</td>'}
function render(){
  const s=forecast.sites[station];
  const now=new Date(), gen=new Date(forecast.generated);
  // Masquer les heures déjà passées, sans fabriquer de prévisions au-delà du fichier.
  const start=forecast.dates.findIndex(d=>new Date(d)>now);
  const old=now-gen>6*3600000;
  $("status").textContent="Dernier calcul : "+fmtDate(gen,{day:"numeric",month:"long",year:"numeric",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
  if(start<0){$("forecast").innerHTML='<p class="warning">Les prévisions ont expiré. Un nouveau calcul est nécessaire.</p>';return;}
  const dates=forecast.dates, rest=dates.length-start, short=stats(s,start,Math.min(start+48,dates.length));
  const mid=stats(s,start,Math.min(start+120,dates.length));
  const late=stats(s,Math.min(start+120,dates.length),dates.length);
  const daily=dayGroups(s,start);
  let result=old?'<div class="warning">Prévisions anciennes : le dernier calcul date de plus de six heures. Un nouveau calcul est attendu.</div>':"";
  let wet=valid(short.p)?(short.p<1?"Le temps devrait rester essentiellement sec.":short.p<8?"Quelques passages précipitants sont possibles.":"Des précipitations plus marquées sont envisagées."):"Les précipitations restent difficiles à estimer.";
  let trend=valid(late.t)&&valid(mid.t)?(late.t-mid.t>2?"Un redoux est envisageable.":late.t-mid.t<-2?"Une tendance au refroidissement se dessine.":"Les températures pourraient rester globalement du même ordre."):"La tendance thermique reste indéterminée.";
  const r=s.range5[String(start)];
  result += '<section class="summary"><h3>Bulletin de montagne – '+s.name+' ('+s.altitude.toLocaleString("fr-FR")+' m)</h3>';
  result += '<p><strong>Prochaines 48 heures.</strong> '+short.weather.text+' en moyenne sur la période. '+wet+' Températures prévues de '+fmt(short.low)+' à '+fmt(short.high)+' °C.</p>';
  result += '<p><strong>Neige.</strong> À court terme : '+snowText(short.snow)+'. Sur les cinq prochains jours, '+snowText(mid.snow)+'. '+(r?'Dispersion arrondie des scénarios complets autour de '+rangeText(r)+'. ':'')+' Il s’agit de neige fraîche tombante, hors tassement et fonte.</p>';
  result += '<p><strong>Tendance à dix jours.</strong> '+trend+' '+(valid(late.p)&&late.p>=3?'De nouveaux passages perturbés sont possibles.':valid(late.p)?'Une période plutôt sèche est envisagée.':'Les précipitations sont encore incertaines.')+' Les quantités de neige après le cinquième jour ne sont pas chiffrées, les échéances lointaines étant moins fiables.</p></section>';
  result += '<h2>Prévisions – 10 jours</h2><div class="scroll"><table class="daily"><thead><tr><th>Jour</th><th>Temps</th><th>Min. / max.</th><th>Précip.</th><th>Neige fraîche</th><th>Rafales</th><th>Modèles*</th></tr></thead><tbody>';
  daily.forEach((d,i)=>{
    const text=valid(d.snow)?(i<5?fmt(d.snow,1)+" cm":d.snow>=.5?"Possible":"Faible / nulle"):"—";
    const daylight=weather(valid(d.p)?d.p/d.n:null,valid(d.snow)?d.snow/d.n:null,d.cloud,1);
    result += '<tr>'+cell(day(dates[d.i])+(d.n<20?' (partiel)':''))+cell('<span style="font-size:22px" aria-label="'+daylight.text+'">'+daylight.icon+'</span> '+daylight.text)+cell('<span class="'+tempClass(d.low)+'">'+fmt(d.low)+'</span> / <span class="'+tempClass(d.high)+'">'+fmt(d.high)+'</span> °C',"temp")+cell(fmt(d.p,1)+" mm",d.p>=1?"wet":"")+cell(text,d.snow>=.5?"snow":"")+cell(fmt(d.gust)+" km/h")+cell(d.families??"—")+'</tr>';
  });
  result += '</tbody></table></div><p class="note">* Nombre minimal de familles de modèles disponibles sur la journée. Les quantités quotidiennes ne constituent pas une hauteur de neige au sol.</p>';
  result += '<h2>Détail des prochaines 48 h</h2><div class="scroll"><table class="detail"><thead><tr><th>Heure locale</th><th>Temps</th><th>Temp.</th><th>Précip. / créneau</th><th>Vent</th><th>Rafales</th><th>Limite pluie-neige</th></tr></thead><tbody>';
  for(let i=start;i<Math.min(start+48,dates.length);i+=3){
    const j=Math.min(i+3,start+48,dates.length),d=stats(s,i,j),begin=new Date(new Date(dates[i])-3600000);
    result+='<tr>'+cell(day(begin)+" · "+hour(begin)+"–"+hour(dates[j-1]))+cell(d.weather.icon+" "+d.weather.text)+cell(fmt(d.t,1)+" °C","temp "+tempClass(d.t))+cell(fmt(d.p,1)+" mm",d.p>=.4?"wet":"")+cell(direction(d.dir)+" "+fmt(d.wind)+" km/h")+cell(fmt(d.gust)+" km/h")+cell(d.limit.length===d.n?labelRange(d.limit)+" m":"—")+'</tr>';
  }
  result+='</tbody></table></div><p class="note">Pas de 3 h, températures moyennes, précipitations sur le créneau. Limite pluie-neige affichée seulement lorsque le seuil de confiance demandé est dépassé sur tout le créneau ; valeur indicative.</p>';
  result+='<h2>Neige fraîche à court terme – créneaux indépendants</h2><div class="scroll"><table><thead><tr><th>Créneau</th><th>Estimation</th><th>Dispersion des scénarios</th></tr></thead><tbody>';
  for(let i=start;i<Math.min(start+48,dates.length);i+=12){
    const j=Math.min(i+12,start+48,dates.length),d=stats(s,i,j),begin=new Date(new Date(dates[i])-3600000),label=day(begin)+" "+hour(begin)+" – "+day(dates[j-1])+" "+hour(dates[j-1]);
    result+='<tr>'+cell(label)+cell(fmt(d.snow,1)+" cm",d.snow>=.5?"snow":"")+cell(rangeText(s.ranges[String(i)]))+'</tr>';
  }
  result+='</tbody></table></div><p class="note">Neige attendue pendant chaque période, sans cumul progressif ni estimation de hauteur au sol. Dispersion calculée uniquement si au moins trois familles couvrent tout le créneau.</p>';
  result+='<h2>Évolution des températures aux deux altitudes</h2>'+chart(forecast.sites.map((a,i)=>({name:a.name,values:a.values.temperature_2m.slice(start),color:i===0?"#a94435":"#345f95"})),start,"°C");
  if(s.limit.slice(start).some(valid)){
    result+='<h2>Limite pluie-neige estimée</h2>'+chart([{name:s.name,values:s.limit.slice(start),color:"#4f7463"}],start,"m");
  }
  result+='<h2>Sources et méthode</h2><p class="models">Modèles reçus : '+forecast.models.join(" · ")+'. '+(forecast.unavailable.length?"Indisponibles : "+forecast.unavailable.join(" · ")+". ":"")+'Fusion horaire pondérée selon l’échéance et la disponibilité ; priorité aux modèles régionaux à court terme. L’enveloppe de neige représente une dispersion de scénarios, pas une probabilité validée. Altitudes imposées ; points géographiques approximatifs.</p>';
  $("forecast").innerHTML=result;
}
function chart(series,start,unit){
  const all=series.flatMap(s=>s.values.filter(valid));if(!all.length)return '<p class="note">Données indisponibles.</p>';
  let lo=Math.floor(Math.min(...all)/(unit==="m"?200:2))*(unit==="m"?200:2),hi=Math.ceil(Math.max(...all)/(unit==="m"?200:2))*(unit==="m"?200:2);
  if(hi===lo)hi+=unit==="m"?200:2;
  const w=940,h=235,L=54,R=17,T=12,B=35,n=series[0].values.length;const x=j=>L+j/(Math.max(1,n-1))*(w-L-R),y=v=>T+(hi-v)/(hi-lo)*(h-T-B);
  let svg='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Courbes de prévision, unité '+unit+'">';
  for(let k=0;k<=4;k++){let v=lo+(hi-lo)*k/4;svg+='<path d="M'+L+' '+y(v)+' H'+(w-R)+'" stroke="#d6ddd6" fill="none"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" text-anchor="end" font-size="12" fill="#404640">'+fmt(v)+'</text>';}
  for(let j=0;j<n;j++){if(j===0||dayKey(forecast.dates[start+j])!==dayKey(forecast.dates[start+j-1])){svg+='<path d="M'+x(j)+' '+T+' V'+(h-B)+'" stroke="#cfd6cf" stroke-dasharray="3 4"/><text x="'+x(j)+'" y="'+(h-10)+'" font-size="11" text-anchor="middle" fill="#404640">'+fmtDate(forecast.dates[start+j],{day:"numeric",month:"numeric"})+'</text>';}}
  for(const s of series){let path="",active=false;for(let j=0;j<n;j++){const v=s.values[j];if(!valid(v)){active=false;continue;}path+=(active?"L":"M")+x(j).toFixed(2)+" "+y(v).toFixed(2)+" ";active=true;if(!valid(s.values[j-1])&&!valid(s.values[j+1]))svg+='<circle cx="'+x(j)+'" cy="'+y(v)+'" r="3" fill="'+s.color+'"/>';}svg+='<path d="'+path+'" stroke="'+s.color+'" stroke-width="2.3" stroke-linejoin="round" fill="none"/>';}
  return '<div class="chart">'+svg+'</svg></div><div class="legend">'+series.map(s=>'<span><i style="border-color:'+s.color+'"></i>'+s.name+' ('+unit+')</span>').join("")+'</div>';
}
async function load(){
  try{
    const r=await fetch("forecast.json",{cache:"no-cache"});if(!r.ok)throw Error(r.status);
    forecast=await r.json();render();
  }catch(e){if(!forecast){$("status").textContent="Prévisions indisponibles";$("forecast").innerHTML='<p class="warning">Le fichier de prévisions n’est pas encore disponible. Attendez la prochaine exécution du moteur Python.</p>';}}
}
for(let i=0;i<2;i++)$("tab"+i).addEventListener("click",()=>{station=i;for(let j=0;j<2;j++){$("tab"+j).classList.toggle("selected",j===i);$("tab"+j).setAttribute("aria-pressed",j===i?"true":"false");}if(forecast)render();});
load();setInterval(load,15*60*1000);
