#!/usr/bin/env python3
"""Per-apiary console UI (single-page, no build step, served at /ui)."""

UI_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>SwarmSense Cloud</title>
<style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2em auto;padding:0 1em}
.card{border:1px solid #ccc;border-radius:8px;padding:1em;margin:1em 0}code{background:#eee;padding:.1em .3em}
button{cursor:pointer} .muted{color:#666} li{margin:.3em 0}</style></head>
<body>
<h1>SwarmSense — per-apiary console</h1>
<p id="botstatus" class="muted">Checking Telegram bot…</p>
<div class="card"><label>API token (if configured): <input id="token" type="password"></label>
<button id="savetoken">save</button> <span id="tokenstate" class="muted"></span></div>
<div class="card"><h2>Create apiary</h2>
<input id="newname" placeholder="Apiary name (e.g. Apiary Nord)"> <button id="create">Create</button>
<p id="created"></p></div>
<div class="card"><h2>Apiaries</h2><ul id="list"></ul><div id="detail"></div></div>
<script>
const tok=()=>localStorage.getItem('swarm_token')||'';
const H=()=>({'Content-Type':'application/json','X-API-Key':tok()});
const $=id=>document.getElementById(id);
$('savetoken').onclick=()=>{localStorage.setItem('swarm_token',$('token').value);$('tokenstate').textContent='saved';refresh();};
async function refresh(){
  const st=await (await fetch('/api/telegram/status')).json();
  $('botstatus').textContent = st.configured ? ('Telegram bot: @'+st.bot_username+' — send it /link <CODE> after creating an apiary') : 'Telegram bot not configured on this Cloud (set TELEGRAM_BOT_TOKEN).';
  const r=await fetch('/api/apiaries',{headers:H()}); const ul=$('list'); ul.innerHTML='';
  if(!r.ok){ul.textContent='API error '+r.status+' (check token)';return;}
  const d=await r.json();
  for(const a of d.apiaries){const li=document.createElement('li');
    const b=document.createElement('button'); b.textContent=a.name+' ('+a.hive_count+' hives, '+a.telegram_link_count+' telegram links)';
    b.onclick=()=>detail(a.id); li.appendChild(b); ul.appendChild(li);}
}
async function detail(id){
  const r=await fetch('/api/apiaries/'+id,{headers:H()}); const a=await r.json(); const box=$('detail'); box.innerHTML='';
  const h=document.createElement('h3'); h.textContent=a.name+' — link code: '; const c=document.createElement('code'); c.textContent=a.link_code; h.appendChild(c); box.appendChild(h);
  const p=document.createElement('p'); p.textContent='In Telegram, message the bot:  /link '+a.link_code; box.appendChild(p);
  const inp=document.createElement('input'); inp.placeholder='hive_id e.g. hive-001';
  const add=document.createElement('button'); add.textContent='Add hive';
  add.onclick=async()=>{await fetch('/api/apiaries/'+id+'/hives',{method:'POST',headers:H(),body:JSON.stringify({hive_key:inp.value})});detail(id);};
  box.append(inp,add);
  const hl=document.createElement('p'); hl.textContent='Hives: '+(a.hives.map(x=>x.hive_key).join(', ')||'(none)'); box.appendChild(hl);
  const tl=document.createElement('p'); tl.textContent='Telegram chats: '+(a.telegram_links.map(l=>(l.username?('@'+l.username+' '):'')+l.chat_id).join(', ')||'(none linked)'); box.appendChild(tl);
  const rm=document.createElement('p'); rm.textContent='Recent measurements: '+a.recent_measurements.length; box.appendChild(rm);
}
$('create').onclick=async()=>{
  const r=await fetch('/api/apiaries',{method:'POST',headers:H(),body:JSON.stringify({name:$('newname').value})});
  const d=await r.json();
  $('created').textContent = r.ok ? ('Created "'+d.name+'" — Telegram link code: '+d.link_code) : ('Error '+r.status);
  refresh();};
$('token').value=tok(); refresh();
</script></body></html>"""
