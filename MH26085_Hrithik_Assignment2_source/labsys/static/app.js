const $=id=>document.getElementById(id);
const TABS=[["equip","Equipment"],["book","Reservations"],["use","Usage records"],["rep","Repairs"],["ag","Agent"]];
let sess="s"+Date.now();
$("nav").innerHTML=TABS.map(([k,n])=>`<button data-k="${k}" onclick="show('${k}')">${n}</button>`).join("");
function show(k){document.querySelectorAll(".tab").forEach(t=>t.classList.toggle("on",t.id==="t-"+k));
 document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("on",b.dataset.k===k));location.hash=k;refresh();}
function toast(m,good=true){const e=$("msg");e.textContent=m;e.style.background=good?"#16a34a":"#dc2626";e.style.display="block";setTimeout(()=>e.style.display="none",3500);}
async function api(path,method="GET",body){const r=await fetch("/api/"+path,{method,headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});
 const j=await r.json();if(!j.ok){toast(j.error,false);throw new Error(j.error);}return j.data;}
const tag=s=>`<span class="tag ${s}">${s}</span>`;
let EQ=[];
async function refresh(){
 const st=await api("stats");$("stats").innerHTML=`<span>Equipment <b>${st.equipment}</b></span><span>Available <b>${st.available}</b></span><span>Active bookings <b>${st.active_reservations}</b></span><span>Open repairs <b>${st.open_repairs}</b></span>`;
 EQ=await api("equipment");
 const opt=EQ.map(e=>`<option value="${e.id}">${e.name} (${e.location})</option>`).join("");
 for(const id of ["b-eq","r-eq"]){const v=$(id).value;$(id).innerHTML=opt;if(v)$(id).value=v;}
 $("eq-t").innerHTML="<tr><th>ID</th><th>Name</th><th>Category</th><th>Location</th><th>Hours</th><th>Max/booking</th><th>Status</th><th></th></tr>"+EQ.map(e=>
  `<tr><td>${e.id}</td><td>${e.name}</td><td>${e.category}</td><td>${e.location}</td><td>${String(e.open_hour).padStart(2,"0")}:00-${String(e.close_hour).padStart(2,"0")}:00</td><td>${e.max_hours}h</td><td>${tag(e.status)} <small>${e.note||""}</small></td>
  <td>${e.status==="available"?`<button class="b g s" onclick="setSt(${e.id},'maintenance')">Maintenance</button>`:`<button class="b g s" onclick="setSt(${e.id},'available')">Set available</button>`}</td></tr>`).join("");
 loadRes();loadUse();loadRep();
}
async function setSt(id,s){await api(`equipment/${id}/status`,"POST",{status:s,note:s==="maintenance"?"Set by manager":""});toast("Status updated");refresh();}
async function addEq(){await api("equipment","POST",{name:$("e-name").value,category:$("e-cat").value,location:$("e-loc").value,max_hours:+$("e-max").value,open_hour:+$("e-open").value,close_hour:+$("e-close").value});
 toast("Equipment added");["e-name","e-cat","e-loc"].forEach(i=>$(i).value="");refresh();}
async function loadRes(){const d=$("f-date").value;const rs=await api("reservations"+(d?"?date="+d:""));
 $("res-t").innerHTML="<tr><th>#</th><th>Equipment</th><th>User</th><th>Time</th><th>Purpose</th><th>Status</th><th></th></tr>"+rs.map(r=>
 `<tr><td>${r.id}</td><td>${r.equipment_name}</td><td>${r.user_name}</td><td>${r.start_time} - ${r.end_time.slice(11)}</td><td>${r.purpose||""}</td><td>${tag(r.status)}</td><td>
 ${r.status==="booked"?`<button class="b s" onclick="act(${r.id},'checkin')">Check in</button> <button class="b g s" onclick="cancelR(${r.id})">Cancel</button>`:""}
 ${r.status==="in_use"?`<button class="b s" onclick="out(${r.id},'normal')">Return OK</button> <button class="b r s" onclick="out(${r.id},'abnormal')">Return faulty</button>`:""}</td></tr>`).join("");}
async function book(){const d=$("b-date").value;const out=$("b-out");
 try{const r=await api("reservations","POST",{equipment_id:+$("b-eq").value,user:$("who").value,start:`${d} ${$("b-s").value}`,end:`${d} ${$("b-e").value}`,purpose:$("b-p").value});
  out.innerHTML="";toast("Reserved #"+r.id);refresh();}
 catch(e){const a=await api(`alternatives?equipment_id=${$("b-eq").value}&start=${encodeURIComponent(d+" "+$("b-s").value)}&end=${encodeURIComponent(d+" "+$("b-e").value)}`);
  out.innerHTML=`<b>Suggested alternatives:</b> `+(a.length?a.map(o=>`<button class="b g s" onclick="takeAlt(${o.equipment_id},'${o.start}','${o.end}')">${o.equipment_name} ${o.start.slice(11)}-${o.end.slice(11)}</button>`).join(" "):"none that day");}}
async function takeAlt(eid,s,e){const r=await api("reservations","POST",{equipment_id:eid,user:$("who").value,start:s,end:e,purpose:$("b-p").value});$("b-out").innerHTML="";toast("Reserved #"+r.id);refresh();}
async function showWin(){const d=$("b-date").value;if(!d)return toast("Pick a date",false);const eq=EQ.find(e=>e.id==$("b-eq").value);
 const w=await api(`equipment/${eq.id}/windows?date=${d}`);const span=(eq.close_hour-eq.open_hour)*60;
 const bars=w.map(([a,b])=>{const m=t=>(+t.slice(11,13))*60+(+t.slice(14,16))-eq.open_hour*60;return `<i style="left:${m(a)/span*100}%;width:${(m(b)-m(a))/span*100}%"></i>`}).join("");
 $("b-out").innerHTML=`<b>Free time on ${d}</b> (${eq.open_hour}:00-${eq.close_hour}:00)<div class="tl" style="margin:6px 0">${bars}</div>`+(w.length?w.map(([a,b])=>`${a.slice(11)}-${b.slice(11)}`).join(", "):"fully booked or unavailable");}
async function act(id,a){await api(`reservations/${id}/${a}`,"POST",{});toast("Done");refresh();}
async function cancelR(id){await api(`reservations/${id}/cancel`,"POST",{user:$("who").value});toast("Cancelled");refresh();}
async function out(id,c){const remark=c==="abnormal"?prompt("Describe the fault"):"";if(c==="abnormal"&&!remark)return;await api(`reservations/${id}/checkout`,"POST",{condition:c,remark});toast("Returned");refresh();}
async function loadUse(){const u=await api("usage");$("use-t").innerHTML="<tr><th>#</th><th>Equipment</th><th>User</th><th>Check-in</th><th>Check-out</th><th>Condition</th><th>Remark</th></tr>"+u.map(r=>`<tr><td>${r.id}</td><td>${r.equipment_name}</td><td>${r.user_name}</td><td>${r.check_in||""}</td><td>${r.check_out||"in use"}</td><td>${tag(r.condition)}</td><td>${r.remark||""}</td></tr>`).join("");}
async function loadRep(){const u=await api("repairs");$("rep-t").innerHTML="<tr><th>#</th><th>Equipment</th><th>Reporter</th><th>Description</th><th>Severity</th><th>Status</th><th></th></tr>"+u.map(r=>`<tr><td>${r.id}</td><td>${r.equipment_name}</td><td>${r.reporter}</td><td>${r.description}</td><td>${tag(r.severity)}</td><td>${tag(r.status)}</td><td>
 ${r.status==="open"?`<button class="b g s" onclick="rs(${r.id},'in_progress')">Start</button>`:""}${r.status!=="resolved"?` <button class="b s" onclick="rs(${r.id},'resolved')">Resolve</button>`:""}</td></tr>`).join("");}
async function rs(id,s){await api(`repairs/${id}/status`,"POST",{status:s});toast("Updated");refresh();}
async function report(){await api("repairs","POST",{equipment_id:+$("r-eq").value,reporter:$("who").value,description:$("r-d").value,severity:$("r-sev").value});$("r-d").value="";toast("Report filed");refresh();}
function bubble(t,c){const d=document.createElement("div");d.className="m "+c;d.textContent=t;$("log").appendChild(d);$("log").scrollTop=1e9;}
async function ask(txt){const m=txt||$("ag-in").value.trim();if(!m)return;$("ag-in").value="";bubble(m,"u");
 const r=await api("agent","POST",{message:m,session:sess,user:$("who").value});bubble(r.reply,"a");
 $("trace").innerHTML=r.trace.length?r.trace.map(t=>`<div class="${t.error?"e":""}">#${t.step} <b>${t.tool}</b>(${Object.entries(t.args).map(([k,v])=>k+"="+JSON.stringify(v)).join(", ")})<br>&rarr; ${t.result}</div>`).join(""):"(no tool calls)";
 document.querySelector(".sug").innerHTML=(r.awaiting==="choice"?r.options.map((o,i)=>`<button class="b g s" onclick="ask('${i+1}')">Option ${i+1}</button>`).join("")+`<button class="b g s" onclick="ask('no')">None</button>`:"");refresh();}
function newSess(){sess="s"+Date.now();$("log").innerHTML="";$("trace").textContent="(no calls yet)";document.querySelector(".sug").innerHTML="";}
const tom=new Date(Date.now()+864e5);$("b-date").value=tom.toISOString().slice(0,10);
show((location.hash||"#equip").slice(1));
