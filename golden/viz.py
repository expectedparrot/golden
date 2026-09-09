from __future__ import annotations

import json
from pathlib import Path

from .core import atomic_json, digest, now


def build_explorer(state: dict, analysis: dict, output_dir: Path) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    criteria = {
        k: v for k, v in state["criteria"].items() if v.get("role") != "price" and k != "price"
    }
    price_id = next(
        (k for k, v in state["criteria"].items() if v.get("role") == "price" or k == "price"), None
    )
    products = []
    for option_id, option in state["options"].items():
        scores = {}
        for key, criterion in criteria.items():
            value = option.get("values", {}).get(key)
            if value is not None:
                low, high = float(criterion["low"]), float(criterion["high"])
                score = (min(high, max(low, float(value))) - low) / (high - low) * 100
                scores[key] = score if criterion["direction"] == "max" else 100 - score
        if len(scores) == len(criteria):
            products.append(
                {
                    "id": option_id,
                    "name": option["name"],
                    "price": option.get("values", {}).get(price_id, 0),
                    "scores": scores,
                }
            )
    payload = {
        "title": state["project"]["title"],
        "criteria": criteria,
        "products": products,
        "weights": analysis["weights"],
        "rate": analysis["price_utility_rate"],
        "as_of": now(),
    }
    html = TEMPLATE.replace("__DATA__", json.dumps(payload).replace("</", "<\\/"))
    path = output_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "kind": "utility_price_explorer",
        "created_at": now(),
        "analysis_input_hash": analysis["input_hash"],
        "payload_hash": digest(payload),
        "path": str(path),
    }
    atomic_json(output_dir / "manifest.json", manifest)
    atomic_json(output_dir / "data.json", payload)
    return manifest


TEMPLATE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Golden explorer</title><style>
body{font:15px/1.45 system-ui;margin:0;background:#f3f5f2;color:#17211b}main{max-width:1100px;margin:auto;padding:28px}.layout{display:grid;grid-template-columns:290px 1fr;gap:18px}@media(max-width:780px){.layout{grid-template-columns:1fr}}section{background:white;border:1px solid #dce4df;border-radius:12px;padding:18px;margin-bottom:16px}label{display:block;font-weight:650;margin-top:14px}output{float:right}input{width:100%}.winner{font-size:1.35rem;font-weight:750;color:#176b45}svg{width:100%}.grid{stroke:#e5ebe7}.axis{stroke:#718078}.iso{stroke:#bdc6c0;stroke-dasharray:6 5;fill:none}.best{stroke:#d99b18;stroke-width:2.5;stroke-dasharray:none}.pt{fill:#3679a8;stroke:white;stroke-width:3}.win{fill:#d99b18;stroke:#17211b}.lbl{font-size:12px;font-weight:650;paint-order:stroke;stroke:white;stroke-width:4px}.tick{font-size:11px;fill:#607067}table{width:100%;border-collapse:collapse}th,td{padding:8px;border-bottom:1px solid #dce4df;text-align:left}.lead{background:#fff8e8}.num{text-align:right}.note{color:#607067}
</style></head><body><main><h1 id="title"></h1><p class="note">Weights change horizontal utility; price stays fixed. Exploration does not alter recorded preferences.</p><div class="layout"><aside><section><div class="winner" id="winner"></div><p id="why"></p></section><section><h2>Preferences</h2><div id="controls"></div><label>Utility required per currency unit <output id="rateOut"></output></label><input id="rate" type="range" min="1" max="150"></section></aside><section><h2>Utility versus price</h2><svg id="plot" viewBox="0 0 740 470" role="img"></svg><p class="note">Right is better; lower is cheaper. The gold line passes through the best attainable product.</p><table><thead><tr><th>Option</th><th class="num">Price</th><th class="num">Utility</th><th class="num">Net</th></tr></thead><tbody id="rows"></tbody></table></section></div></main><script>
const D=__DATA__,keys=Object.keys(D.criteria),controls={};document.getElementById('title').textContent=D.title;const box=document.getElementById('controls');keys.forEach(k=>{const label=document.createElement('label');label.textContent=D.criteria[k].name;const out=document.createElement('output');out.id=k+'Out';label.append(out);const input=document.createElement('input');input.type='range';input.min=0;input.max=100;input.value=Math.round((D.weights[k]||0)*100);controls[k]=input;box.append(label,input)});const rate=document.getElementById('rate');rate.value=Math.round(D.rate*100);
const sx=x=>65+x*6.1,prices=D.products.map(p=>+p.price),pmin=Math.floor((Math.min(...prices)-20)/20)*20,pmax=Math.ceil((Math.max(...prices)+20)/20)*20,sy=p=>405-(p-pmin)/(pmax-pmin)*330;
function render(){const raw=keys.map(k=>+controls[k].value),total=raw.reduce((a,b)=>a+b,0)||1,w=Object.fromEntries(keys.map((k,i)=>[k,raw[i]/total])),r=+rate.value/100;keys.forEach(k=>document.getElementById(k+'Out').value=Math.round(w[k]*100)+'%');document.getElementById('rateOut').value=r.toFixed(2);const ranked=D.products.map(p=>{const utility=keys.reduce((s,k)=>s+w[k]*p.scores[k],0);return{...p,utility,net:utility-r*p.price}}).sort((a,b)=>b.net-a.net),win=ranked[0];document.getElementById('winner').textContent=win.name+' leads';document.getElementById('why').textContent=`Utility ${win.utility.toFixed(1)} at ${win.price}; highest net utility in this scenario.`;let s='<title>Products by weighted attribute utility and price</title>';for(let i=0;i<=5;i++){let x=65+i*122;s+=`<line class="grid" x1="${x}" y1="75" x2="${x}" y2="405"/><text class="tick" x="${x-5}" y="428">${i*20}</text>`;let p=pmin+i*(pmax-pmin)/5,y=sy(p);s+=`<line class="grid" x1="65" y1="${y}" x2="675" y2="${y}"/><text class="tick" x="20" y="${y+4}">${p.toFixed(0)}</text>`}s+='<line class="axis" x1="65" y1="75" x2="65" y2="405"/><line class="axis" x1="65" y1="405" x2="675" y2="405"/><text class="tick" x="280" y="458">Weighted attribute utility →</text>';
[win.net-15,win.net-7.5,win.net].forEach((n,i)=>{let pts=[];for(let u=0;u<=100;u++){let p=(u-n)/r;if(p>=pmin&&p<=pmax)pts.push(`${sx(u)},${sy(p)}`)}if(pts.length>1)s+=`<polyline class="iso ${i===2?'best':''}" points="${pts.join(' ')}"/>`});ranked.forEach((p,i)=>{s+=`<circle class="pt ${i===0?'win':''}" cx="${sx(p.utility)}" cy="${sy(p.price)}" r="${i===0?10:8}"/><text class="lbl" x="${sx(p.utility)+11}" y="${sy(p.price)-9}">${p.name}</text>`});document.getElementById('plot').innerHTML=s;document.getElementById('rows').innerHTML=ranked.map((p,i)=>`<tr class="${i===0?'lead':''}"><td>${p.name}</td><td class="num">${p.price}</td><td class="num">${p.utility.toFixed(1)}</td><td class="num">${p.net.toFixed(1)}</td></tr>`).join('')}
[...Object.values(controls),rate].forEach(x=>x.addEventListener('input',render));render();</script></body></html>"""
