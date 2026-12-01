APP_HTML = r"""<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="theme-color" content="#0f172a">
  <link rel="manifest" href="/manifest.json">
  <title>Immobot München App</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
  <style>
    :root { --bg:#0f172a; --card:#1e293b; --border:#334155; --text:#f8fafc; --muted:#94a3b8; --blue:#3b82f6; --green:#22c55e; --red:#ef4444; }
    * { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
    body { margin:0; font-family:-apple-system,BlinkMacSystemFont,sans-serif; background:var(--bg); color:var(--text); padding-bottom:84px; }
    header { position:sticky; top:0; z-index:20; background:rgba(15,23,42,.92); backdrop-filter:blur(10px); border-bottom:1px solid var(--border); padding:14px 16px; display:flex; justify-content:space-between; align-items:center; }
    header h1 { margin:0; font-size:18px; }
    .pill { font-size:12px; padding:4px 10px; border-radius:999px; background:var(--card); border:1px solid var(--border); }
    main { max-width:920px; margin:0 auto; padding:14px; }
    .tab { display:none; }
    .tab.active { display:block; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:15px; margin-bottom:12px; }
    .btn { display:inline-block; border:none; border-radius:10px; padding:9px 12px; font-size:13px; font-weight:600; color:white; background:var(--blue); cursor:pointer; text-decoration:none; margin:4px 4px 0 0; }
    .btn.green { background:var(--green); color:#052e16; }
    .btn.red { background:var(--red); }
    .btn.sec { background:#334155; }
    .row { display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; }
    .meta { color:var(--muted); font-size:13px; margin:4px 0; }
    #mapBox { height:68vh; width:100%; border-radius:14px; border:1px solid var(--border); }
    .filters { display:flex; flex-wrap:wrap; gap:6px; margin-bottom:10px; }
    .fbtn { background:var(--card); color:var(--text); border:1px solid var(--border); border-radius:999px; padding:6px 12px; font-size:12px; cursor:pointer; }
    .fbtn.on { background:var(--blue); border-color:var(--blue); }
    nav.bottom { position:fixed; bottom:0; left:0; right:0; height:68px; background:rgba(15,23,42,.96); backdrop-filter:blur(12px); border-top:1px solid var(--border); display:grid; grid-template-columns:repeat(4,1fr); z-index:30; padding-bottom:env(safe-area-inset-bottom); }
    nav.bottom button { background:none; border:none; color:var(--muted); font-size:11px; font-weight:600; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:3px; cursor:pointer; }
    nav.bottom button.active { color:#60a5fa; }
    nav.bottom span.ico { font-size:20px; }
    input { background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:8px; padding:8px 10px; font-size:14px; }
  </style>
</head>
<body>
  <header><h1>🏠 Immobot München</h1><span class="pill" id="topStatus">Lädt...</span></header>
  <main>
    <section id="tab-feed" class="tab active"><div id="feedList"></div></section>
    <section id="tab-map" class="tab">
      <div class="filters">
        <button class="fbtn on" onclick="toggleFilter('all', this)">Alle Treffer</button>
        <button class="fbtn" onclick="toggleFilter('invite', this)">🎉 Eingeladen</button>
        <button class="fbtn" onclick="toggleFilter('phone', this)">📞 Mit Telefon</button>
        <button class="fbtn on" id="btnAgencies" onclick="toggleAgencies(this)">🏢 Hausverwaltungen</button>
      </div>
      <div id="mapBox"></div>
    </section>
    <section id="tab-vip" class="tab">
      <h3>🚨 VIP-Radar (Vermieter-Antworten)</h3><div id="vipList"></div>
      <h3>📬 Gesendete Besichtigungsanfragen</h3><div id="inqList"></div>
    </section>
    <section id="tab-ctrl" class="tab">
      <div class="card">
        <h3>⚙️ System & Autopilot</h3>
        <div class="row">
          <button class="btn" onclick="ctrl({autopilot_mode:'auto'})">⚡ Auto-Mail AN</button>
          <button class="btn sec" onclick="ctrl({autopilot_mode:'countdown'})">⏱ 2-Min Countdown</button>
          <button class="btn sec" onclick="ctrl({autopilot_mode:'off'})">✋ Nur manuell</button>
        </div>
        <div class="row" style="margin-top:12px">
          <button class="btn sec" id="btnPause" onclick="togglePause()">⏸ Pause</button>
          <button class="btn sec" id="btnTg" onclick="toggleTg()">📱 Telegram: AN</button>
        </div>
        <div class="row" style="margin-top:12px; align-items:center">
          <label>Max. Miete (€):</label><input id="inBudget" type="number" style="width:95px">
          <button class="btn" onclick="ctrl({budget: document.getElementById('inBudget').value})">Speichern</button>
        </div>
        <div class="row" style="margin-top:12px; align-items:center">
          <label>ntfy Topic (Push ohne Telegram):</label><input id="inNtfy" type="text" placeholder="z.B. lukas_immo_99" style="width:170px">
          <button class="btn sec" onclick="ctrl({ntfy_topic: document.getElementById('inNtfy').value})">Speichern</button>
        </div>
      </div>
      <div class="card">
        <h3>🚀 Aktionen</h3>
        <div class="row">
          <button class="btn" onclick="ctrl({trigger:'scout'})">🔭 5-km-Scout starten</button>
          <button class="btn sec" onclick="ctrl({trigger:'heal'})">🩹 Selbstheilung</button>
          <button class="btn sec" onclick="ctrl({trigger:'test'})">🧪 Test-Wohnung</button>
        </div>
      </div>
      <div class="card"><h3>📊 Quellen-Erfolg (Conversion)</h3><div id="statsList"></div></div>
    </section>
  </main>
  <nav class="bottom">
    <button class="active" onclick="showTab('feed', this)"><span class="ico">🏠</span>Feed</button>
    <button onclick="showTab('map', this)"><span class="ico">🗺️</span>Karte</button>
    <button onclick="showTab('vip', this)"><span class="ico">🚨</span>VIP-Mails</button>
    <button onclick="showTab('ctrl', this)"><span class="ico">⚙️</span>Steuerung</button>
  </nav>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    if ('serviceWorker' in navigator) { navigator.serviceWorker.register('/sw.js').catch(()=>{}); }
    let stateData = null, map = null, layerHits = null, layerAgencies = null, currentFilter = 'all', showAgencies = true;
    function showTab(name, btn) {
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      document.querySelectorAll('nav.bottom button').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + name).classList.add('active');
      if (btn) btn.classList.add('active');
      if (name === 'map') { setTimeout(initOrRefreshMap, 80); }
    }
    async function postAct(lid, act) { const r = await fetch(`/api/listing/${lid}/${act}`, {method:'POST'}); const j = await r.json(); alert(j.message||'OK'); loadAll(); }
    async function ctrl(p) { await fetch('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(p)}); loadAll(); }
    function togglePause() { if (stateData) ctrl({paused: !stateData.paused}); }
    function toggleTg() { if (stateData) ctrl({telegram_enabled: !stateData.telegram_enabled}); }
    function toggleFilter(f, btn) { currentFilter = f; document.querySelectorAll('.filters .fbtn:not(#btnAgencies)').forEach(b=>b.classList.remove('on')); btn.classList.add('on'); renderMarkers(); }
    function toggleAgencies(btn) { showAgencies = !showAgencies; btn.classList.toggle('on', showAgencies); renderMarkers(); }
    function initOrRefreshMap() {
      if (!map) {
        map = L.map('mapBox').setView([48.1402, 11.5583], 13);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map);
        L.circle([48.1402, 11.5583], { color:'#3b82f6', fillOpacity:0.06, radius:5000 }).addTo(map);
        L.circleMarker([48.1402, 11.5583], { radius:7, color:'#ef4444', fillOpacity:1 }).addTo(map).bindPopup('<b>München Hbf</b><br>5-km-Suchzentrum');
        layerHits = L.layerGroup().addTo(map);
        layerAgencies = L.layerGroup().addTo(map);
      }
      map.invalidateSize(); renderMarkers();
    }
    function renderMarkers() {
      if (!map || !stateData) return;
      layerHits.clearLayers(); layerAgencies.clearLayers();
      for (const l of stateData.listings) {
        if (currentFilter === 'invite' && l.feedback !== 'invite') continue;
        if (currentFilter === 'phone' && !l.phone_e164) continue;
        const col = l.feedback === 'invite' ? '#22c55e' : (l.feedback === 'trash' ? '#ef4444' : '#3b82f6');
        const tel = l.phone_e164 ? `<br><a href="tel:${l.phone_e164.replace(/\s+/g,'')}">📞 ${l.phone_e164}</a>` : '';
        L.circleMarker([l.lat, l.lon], { radius:8, color:col, fillColor:col, fillOpacity:0.85 }).addTo(layerHits).bindPopup(`<b>${esc(l.title)}</b><br>${esc(l.preis)} • ${esc(l.lage)}${tel}<br><a href="${esc(l.url)}" target="_blank">Exposé ↗</a>`);
      }
      if (showAgencies) {
        for (const a of (stateData.osm_agencies || [])) {
          if (!a.lat || !a.lon) continue;
          L.circleMarker([a.lat, a.lon], { radius:5, color:'#f59e0b', fillColor:'#f59e0b', fillOpacity:0.7 }).addTo(layerAgencies).bindPopup(`🏢 <b>${esc(a.name)}</b><br>${a.dist_km} km zum Hbf<br><a href="${esc(a.url)}" target="_blank">Website ↗</a>`);
        }
      }
    }
    function esc(s) { return String(s||'').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
    async function loadAll() {
      const r = await fetch('/api/overview'); stateData = await r.json();
      document.getElementById('topStatus').textContent = (stateData.paused ? '⏸ Pausiert' : '🟢 Aktiv') + ' • ' + stateData.autopilot_mode;
      document.getElementById('btnPause').textContent = stateData.paused ? '▶ Fortsetzen' : '⏸ Pausieren';
      document.getElementById('btnTg').textContent = '📱 Telegram: ' + (stateData.telegram_enabled ? 'AN' : 'AUS');
      document.getElementById('inBudget').value = stateData.budget;
      document.getElementById('inNtfy').value = stateData.ntfy_topic || '';
      document.getElementById('feedList').innerHTML = stateData.listings.map(l => {
        const tel = l.phone_e164 ? `<a class="btn green" href="tel:${l.phone_e164.replace(/\s+/g,'')}">📞 ${esc(l.phone_e164)}</a>` : '';
        const mailBtn = l.contact_email && l.inquiry_status !== 'sent' ? `<button class="btn" onclick="postAct(${l.id},'send_mail')">✉️ Mail senden</button>` : '';
        const stopBtn = l.inquiry_status === 'countdown' ? `<button class="btn red" onclick="postAct(${l.id},'cancel_mail')">❌ Mail stoppen</button>` : '';
        return `<div class="card"><div><b>${esc(l.title)}</b></div><div class="meta">${esc(l.preis)} • ${esc(l.lage)} • ${esc(l.created_at||'')}</div>${l.contact_email ? `<div class="meta">📧 ${esc(l.contact_email)} (${esc(l.inquiry_status||'bereit')})</div>` : ''}<div class="row">${tel}<a class="btn sec" href="${esc(l.url)}" target="_blank">🔗 Exposé</a>${mailBtn}${stopBtn}<button class="btn green" onclick="postAct(${l.id},'invite')">🎉 Einladung</button><button class="btn sec" onclick="postAct(${l.id},'trash')">👎 Müll</button></div></div>`;
      }).join('') || '<div class="card meta">Noch keine Treffer gespeichert.</div>';
      document.getElementById('vipList').innerHTML = stateData.vips.map(v => `<div class="card"><b>${esc(v.subject)}</b><div class="meta">${esc(v.sender)} • ${esc(v.received_at)}</div><p style="margin:6px 0 0">${esc(v.summary)}</p></div>`).join('') || '<div class="card meta">Noch keine Vermieter-Antworten.</div>';
      document.getElementById('inqList').innerHTML = stateData.inquiries.map(q => `<div class="card"><b>${esc(q.recipient_email)}</b> ${q.invited ? '🎉' : ''}<div class="meta">${esc(q.subject)} • ${esc(q.sent_at)}</div></div>`).join('') || '<div class="card meta">Noch keine Anfragen.</div>';
      document.getElementById('statsList').innerHTML = stateData.stats.map(s => { const cr = s.inquiries_sent > 0 ? ((s.invitations_received / s.inquiries_sent)*100).toFixed(1)+'%' : '0%'; return `<div class="meta" style="padding:5px 0;border-bottom:1px solid #334155"><b>${esc(s.title || s.source_key)}</b>: ✅ ${s.true_positives} | ✉️ ${s.inquiries_sent} | 🎉 ${s.invitations_received} (${cr})</div>`; }).join('') || '<div class="meta">Noch keine Daten.</div>';
      if (map) renderMarkers();
    }
    loadAll(); setInterval(loadAll, 15000);
  </script>
</body>
</html>"""


def render_dashboard(mode: str, budget: int, tg_on: bool) -> str:
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Immobot München 4.0</title>
<style>body{{font-family:-apple-system,sans-serif;background:#0f172a;color:#f8fafc;max-width:720px;margin:40px auto;padding:0 20px}}.card{{background:#1e293b;border-radius:12px;padding:20px;border:1px solid #334155;margin-bottom:16px}}a.btn{{display:inline-block;background:#3b82f6;color:#fff;text-decoration:none;padding:11px 16px;border-radius:8px;font-weight:600;margin:4px 8px 4px 0}}a.sec{{background:#334155}}</style></head>
<body><h1>🧠 Immobot München 4.0</h1>
<div class="card">
  <p>Autopilot: <b>{mode}</b> | Budget: <b>{budget} €</b> | Telegram: <b>{'AN' if tg_on else 'AUS (App-Only)'}</b></p>
  <a class="btn" href="/app">📱 Eigene App öffnen (PWA)</a>
  <a class="btn sec" href="/map">🗺️ Live-Karte</a>
  <a class="btn sec" href="/test-wohnung" target="_blank">🧪 Test-Wohnung</a>
  <a class="btn sec" id="l5050" href="#">🏠 5050</a>
  <a class="btn sec" id="l9998" href="#">🔎 Fredy</a>
</div>
<script>document.getElementById('l5050').href=location.protocol+'//'+location.hostname+':5050';document.getElementById('l9998').href=location.protocol+'//'+location.hostname+':9998';</script></body></html>"""
