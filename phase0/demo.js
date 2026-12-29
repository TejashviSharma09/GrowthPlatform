"use strict";
const $ = id => document.getElementById(id);
let packs = [], retry = null;
function el(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}
async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type":"application/json"}, body:JSON.stringify(body)
  });
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Invalid request");
  return data;
}
function selected() { return packs.find(p => p.key === $("pack").value); }
function fields() {
  $("fields").replaceChildren();
  for (const f of selected().fields) {
    const label = el("label", f.label), select = el("select");
    select.id = "field-" + f.key; label.htmlFor = select.id;
    for (const value of f.options) select.add(new Option(value,value));
    $("fields").append(label,select);
  }
}
async function refresh() {
  const [leads, summary] = await Promise.all([api("/api/leads"),api("/api/summary")]);
  $("summary").replaceChildren();
  for (const label of ["total","pending","won","lost"]) {
    const card = el("div", label + ": " + summary[label]); card.className="metric"; $("summary").append(card);
  }
  $("queue").replaceChildren();
  if (!leads.length) $("queue").append(el("p","No sample enquiries yet."));
  for (const l of leads) {
    const card=el("article");
    card.append(el("h3", "#" + l.id + " · " + packs.find(p=>p.key===l.pack).label),
                el("p",l.intake.map(([k,v])=>k+": "+v).join(" · ")),
                el("small",l.state + (l.staff ? " · "+l.staff+" · "+l.callback : "")));
    const preview=el("p");
    function action(label, target, staff) {
      const btn=el("button",label);
      btn.onclick=async()=>{btn.disabled=true;try {
        await api("/api/leads/"+l.id+"/transition",{target,...(staff?{staff}:{})}); await refresh();
      } catch(e){$("status").textContent=e.message;btn.disabled=false;}};
      card.append(btn);
    }
    if(l.state==="new") {
      action("Assign staff A","assigned","Demo staff A"); action("Assign staff B","assigned","Demo staff B");
    }
    if(l.pending && l.staff) {
      const btn=el("button","Preview follow-up");
      btn.onclick=async()=>{try{
        const r=await api("/api/leads/"+l.id+"/preview");preview.textContent=r.preview+" Not sent.";
      }catch(e){preview.textContent=e.message;}};
      card.append(btn);
    }
    if(l.state==="assigned") action("Mark contacted","contacted");
    if(l.state==="contacted") action("Simulate "+l.outcome,"won");
    if(l.state==="assigned"||l.state==="contacted") action("Mark lost","lost");
    card.append(preview); $("queue").append(card);
  }
}
$("pack").addEventListener("change",fields);
$("intake").addEventListener("submit",async event=>{
  event.preventDefault();
  const body={pack:selected().key,intake:Object.fromEntries(selected().fields.map(f=>[f.key,$("field-"+f.key).value]))};
  const signature=JSON.stringify(body);
  if(!retry||retry.signature!==signature) retry={signature,key:crypto.randomUUID()};
  $("submit").disabled=true;
  try { await api("/api/leads",{...body,key:retry.key}); retry=null; $("status").textContent="Sample enquiry captured."; await refresh(); }
  catch(e){$("status").textContent=e.message+" — retry the same options if needed.";}
  finally{$("submit").disabled=false;}
});
(async()=>{try{
  packs=await api("/api/packs");
  for(const p of packs) $("pack").add(new Option(p.label,p.key));
  fields();await refresh();
}catch(e){$("status").textContent=e.message;$("submit").disabled=true;}})();
