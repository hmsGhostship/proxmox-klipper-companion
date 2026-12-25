let ORCA_CANDIDATES = [];
function _orcaPick(d, k, defVal){ const v = d ? d[k] : undefined; if(Array.isArray(v)) return v.length ? v[0] : defVal; return (v !== undefined && v !== null && v !== '') ? v : defVal; }
function _checkCfsAllowed(probe){
  const u = String(probe || '').toUpperCase();
  if((u.includes('-CF') || u.includes('-GF')) && !SETTINGS.allow_cf) return 'External only (CF/GF disabled in CFS-C)';
  if(u.includes('GLOW') && !SETTINGS.allow_glow) return 'External only (Glow disabled in CFS-C)';
  if((u.includes('TPU 85A') || u.includes('TPU85A') || /\bTPE\b/.test(u)) && !SETTINGS.allow_soft) return 'External only (TPU/TPE disabled in CFS-C)';
  return '';
}
async function openOrcaPreviewFromFiles(fileArr){
  const jsonFiles = [...(fileArr || [])].filter(f => f && f.name && f.name.toLowerCase().endsWith('.json'));
  if(!jsonFiles.length){ alert('No .json filament files found.'); return; }
  ORCA_CANDIDATES = [];
  for(const f of jsonFiles){
    try{
      const raw = await f.text(), cfg = JSON.parse(String(raw).replace(/^\uFEFF/, ''));
      if(cfg.type && cfg.type !== 'filament') continue;
      const rawName = String(_orcaPick(cfg, 'name', f.name.replace(/\.json$/i,''))).split('@')[0].trim(), inh = String(_orcaPick(cfg, 'inherits', '')).split('@')[0].trim();
      let mtype = String(_orcaPick(cfg, 'filament_type', '')).trim(), probe = `${mtype} ${rawName} ${inh}`;
      if(!mtype) mtype = ['PLA-CF','PETG-CF','PA-CF','ASA','ABS','PETG','TPU','PA','PC','PLA'].find(c => probe.toUpperCase().includes(c)) || 'PLA';
      let brand = String(_orcaPick(cfg, 'filament_vendor', '')).trim();
      if(!brand) brand = ['Creality','Sunlu','Jayo','Eryone','eSun','Bambu','Polymaker','Prusament','Anycubic','Elegoo'].find(k => `${rawName} ${inh}`.toLowerCase().includes(k.toLowerCase())) || 'Custom';
      let fullName = rawName || mtype;
      if(fullName.toLowerCase().startsWith(brand.toLowerCase() + ' ')) fullName = fullName.slice(brand.length + 1).trim();
      const noz = _orcaPick(cfg, 'nozzle_temperature', '220'), bed = _orcaPick(cfg, 'textured_plate_temp', _orcaPick(cfg, 'hot_plate_temp', '60')), blockedReason = _checkCfsAllowed(probe);
      const exists = (typeof ITEMS !== 'undefined' ? ITEMS : []).some(it => it.custom && String(it.brand||'').toLowerCase() === brand.toLowerCase() && String(it.name||'').toLowerCase() === fullName.toLowerCase());
      ORCA_CANDIDATES.push({ raw, brand, fullName, mtype, noz, bed, blockedReason, exists });
    }catch(e){}
  }
  if(!ORCA_CANDIDATES.length){ alert('No valid OrcaSlicer filament profiles found.'); return; }
  const pHint = (SETTINGS.orca_path && SETTINGS.orca_path.trim()) ? SETTINGS.orca_path.trim() : '%APPDATA%\\OrcaSlicer\\user';
  document.getElementById('orcaImpHint').innerHTML = `Found <b>${ORCA_CANDIDATES.length}</b> profile(s) &middot; Default folder: <code>${pHint}</code>`;
  document.getElementById('orcaImpList').innerHTML = ORCA_CANDIDATES.map((c, idx) => `<label style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:#111827;padding:8px 10px;border-radius:6px;border:1px solid #374151;cursor:pointer;"><span style="display:flex;align-items:center;gap:8px"><input type="checkbox" class="orcaImpCb" data-idx="${idx}" ${r.selected ? "checked" : ""}> <b>${c.brand}</b> ${c.fullName} <span style="color:#9ca3af;font-size:12px">(${c.mtype} &middot; ${c.noz}&deg;C / ${c.bed}&deg;C)</span></span>${c.blockedReason?`<span style="background:#422006;color:#fbbf24;border:1px solid #b45309;padding:2px 7px;border-radius:999px;font-size:11px">${c.blockedReason}</span>`:(c.exists?`<span style="background:#1e3a8a;color:#93c5fd;padding:2px 7px;border-radius:999px;font-size:11px">UPDATE</span>`:`<span style="background:#14532d;color:#86efac;padding:2px 7px;border-radius:999px;font-size:11px">NEW</span>`)}</label>`).join('');
  document.getElementById('orcaImpModal').classList.add('open');
}
function toggleOrcaImpAll(v){ document.querySelectorAll('.orcaImpCb:not(:disabled)').forEach(cb => cb.checked = v); }
async function confirmOrcaImport(){
  const files = Array.from(document.querySelectorAll('.orcaImpCb:checked')).map(cb => ORCA_CANDIDATES[Number(cb.dataset.idx)].raw);
  if(!files.length) return alert('Please select at least one profile.');
  const r = await (await fetch('api/import_orca', { method: 'POST', body: JSON.stringify({ files, allow_cf: !!SETTINGS.allow_cf, allow_glow: !!SETTINGS.allow_glow, allow_soft: !!SETTINGS.allow_soft }) })).json();
  if(!r.ok) return alert(r.error);
  document.getElementById('orcaImpModal').classList.remove('open'); msg(`OrcaSlicer import: ${r.added} added, ${r.updated} updated`); load();
}
function openOrcaExportModal(){ document.getElementById('orcaExpStock').checked = false; renderOrcaExportList(); document.getElementById('orcaExpModal').classList.add('open'); }
function renderOrcaExportList(){
  const incStock = document.getElementById('orcaExpStock').checked, rows = (typeof ITEMS !== 'undefined' ? ITEMS : []).filter(it => incStock || it.custom), list = document.getElementById('orcaExpList');
  if(!rows.length){ list.innerHTML = `<div style="color:#9ca3af;font-size:12px;padding:8px">No custom profiles found.</div>`; return; }
  list.innerHTML = rows.map(it => `<label style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:#111827;padding:7px 10px;border-radius:6px;border:1px solid #374151;cursor:pointer"><span style="display:flex;align-items:center;gap:8px"><input type="checkbox" class="orcaExpCb" value="${it.id}" ${it.custom?'checked':''}> <code>${it.id}</code> <b>${it.brand}</b> ${it.name} <span style="color:#9ca3af;font-size:12px">(${it.type} &middot; ${it.nozzle}&deg;C / ${it.bed}&deg;C)</span></span><span style="font-size:11px;color:${it.custom?'#4ade80':'#9ca3af'}">${it.custom?'Custom':'Stock'}</span></label>`).join('');
}
function toggleOrcaExpAll(v){ document.querySelectorAll('.orcaExpCb').forEach(cb => cb.checked = v); }
async function confirmOrcaExport(){
  const ids = Array.from(document.querySelectorAll('.orcaExpCb:checked')).map(cb => cb.value);
  if(!ids.length) return alert('Please select at least one profile.');
  const res = await (await fetch('api/export_orca_json?ids=' + encodeURIComponent(ids.join(',')))).json();
  if(!res.ok) return alert(res.error || 'Export failed');
  const files = res.files || [];
  document.getElementById('orcaExpModal').classList.remove('open');
  for(let i = 0; i < files.length; i++){
    const f = files[i];
    const blob = new Blob([f.content], { type: 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = f.filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    if(i < files.length - 1) await new Promise(r => setTimeout(r, 180));
  }
  msg(`Downloaded ${files.length} OrcaSlicer .json profile(s)`);
}
async function _walkDirHandle(dirHandle, out){
  for await (const [, entry] of dirHandle.entries()){
    if(entry.kind === 'file' && entry.name.toLowerCase().endsWith('.json')) out.push(await entry.getFile());
    else if(entry.kind === 'directory') await _walkDirHandle(entry, out);
  }
}
async function pickOrcaFilesSmart(){
  if(window.showOpenFilePicker){
    try{ const hs = await window.showOpenFilePicker({ id: 'orca-filaments', multiple: true, types: [{ description: 'OrcaSlicer JSON', accept: { 'application/json': ['.json'] } }] }); const fs = await Promise.all(hs.map(h => h.getFile())); if(fs.length) openOrcaPreviewFromFiles(fs); return; }catch(e){ if(e && e.name === 'AbortError') return; }
  }
  document.getElementById('orcaFile').click();
}
async function pickOrcaDirSmart(rememberOnly){
  if(window.showDirectoryPicker){
    try{ const dh = await window.showDirectoryPicker({ id: 'orca-filaments', mode: 'read' }); if(rememberOnly){ const inp = document.getElementById('s_orca_path'); if(inp && !inp.value.trim()) inp.value = dh.name; msg('OrcaSlicer folder remembered: ' + dh.name); return; } const fs = []; await _walkDirHandle(dh, fs); openOrcaPreviewFromFiles(fs); return; }catch(e){ if(e && e.name === 'AbortError') return; }
  }
  if(!rememberOnly) document.getElementById('orcaDir').click();
}
function copyOrcaDefaultPath(){
  const p = (document.getElementById('s_orca_path') && document.getElementById('s_orca_path').value.trim()) || (SETTINGS.orca_path && SETTINGS.orca_path.trim()) || '%APPDATA%\\OrcaSlicer\\user';
  if(navigator.clipboard) navigator.clipboard.writeText(p);
  msg('Copied path: ' + p);
}
async function _collectDroppedFiles(dt){
  const out = [], items = dt.items ? [...dt.items] : [];
  async function walk(entry){ if(!entry) return; if(entry.isFile) await new Promise(res => entry.file(f => { out.push(f); res(); }, () => res())); else if(entry.isDirectory){ const rd = entry.createReader(); let b = []; do { b = await new Promise(res => rd.readEntries(res, () => res())); for(const ch of b) await walk(ch); } while(b.length > 0); } }
  if(items.length && items[0].webkitGetAsEntry){ for(const it of items){ const ent = it.webkitGetAsEntry(); if(ent) await walk(ent); } return out; }
  return [...(dt.files || [])];
}
let _dragDepth = 0;
document.addEventListener('dragenter', e => { if(e.dataTransfer && e.dataTransfer.types && e.dataTransfer.types.includes('Files')){ _dragDepth++; document.getElementById('dropOverlay').style.display = 'flex'; } });
document.addEventListener('dragleave', () => { _dragDepth = Math.max(0, _dragDepth - 1); if(_dragDepth === 0) document.getElementById('dropOverlay').style.display = 'none'; });
document.addEventListener('dragover', e => { e.preventDefault(); e.stopPropagation(); }, true);
document.addEventListener('drop', async e => { e.preventDefault(); e.stopPropagation(); _dragDepth = 0; document.getElementById('dropOverlay').style.display = 'none'; if(e.dataTransfer){ const files = await _collectDroppedFiles(e.dataTransfer); if(files.length) openOrcaPreviewFromFiles(files); } }, true);

document.addEventListener('dragover', e => { e.preventDefault(); e.stopPropagation(); if(e.dataTransfer) e.dataTransfer.dropEffect = 'copy'; }, true);
(function _initDropBar(){
  const bar = document.querySelector('.bar');
  if(!bar || document.getElementById('orcaDropBar')) return;
  const dz = document.createElement('div');
  dz.id = 'orcaDropBar';
  dz.style.cssText = 'border:1.5px dashed #374151;border-radius:8px;padding:8px 12px;margin:10px 0;text-align:center;font-size:12px;color:#9ca3af;cursor:pointer;transition:.15s';
  dz.innerHTML = '📂 <b>OrcaSlicer Drag &amp; Drop:</b> Ordner (z.B. <code>user</code> / <code>filament</code>) oder <code>.json</code>-Dateien einfach hier auf die Seite ziehen';
  dz.onclick = () => document.getElementById('orcaDir').click();
  bar.parentNode.insertBefore(dz, bar.nextSibling);
  if (!document.getElementById('orcaDiffQuickRow')) {
    const qRow = document.createElement('div');
    qRow.id = 'orcaDiffQuickRow';
    qRow.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;background:#111827;border:1px solid #374151;border-radius:8px;padding:7px 12px;margin:8px 0;';
    qRow.innerHTML = '<button type="button" id="btnQuickOrcaDiff" onclick="openOrcaDiffSmart()" style="background:#1e3a8a;border:1px solid #3b82f6;color:#dbeafe;font-weight:600;padding:6px 12px;border-radius:6px;cursor:pointer;display:inline-flex;align-items:center;gap:6px">&#128269; <span>' + _tr('Compare with OrcaSlicer (Diff)...') + '</span></button>' +
      '<div id="orcaDiffQuickStatus" onclick="openOrcaDiffSmart()" style="font-size:14px;color:#9ca3af;cursor:pointer">' + _tr('Not compared with OrcaSlicer yet') + '</div>';
    const barEl = document.querySelector('.bar') || dz; if (barEl && barEl.parentNode) barEl.parentNode.insertBefore(qRow, barEl.nextSibling);
  }
})();


let ORCA_DIFF_ROWS = [];
function _tr(s) {
  const lang = (typeof CUR_LANG !== 'undefined' && CUR_LANG) ? CUR_LANG : ((document.documentElement.lang || localStorage.getItem('cfs_editor_lang') || 'en').slice(0,2).toLowerCase());
  const m = window.__CFS_I18N_MAP ? window.__CFS_I18N_MAP[lang] : null;
  if (m && m[s]) return m[s];
  if (typeof t === 'function') { const r = t(s); if (r && r !== s) return r; }
  return s;
}
function confirmOrcaNetWrite(count) {
  return new Promise(resolve => {
    let m = document.getElementById('orcaNetConfirmModal');
    if (!m) {
      m = document.createElement('div');
      m.id = 'orcaNetConfirmModal';
      m.style.cssText = 'position:fixed;inset:0;background:rgba(2,6,23,.82);z-index:99999;display:flex;align-items:center;justify-content:center;padding:16px';
      document.body.appendChild(m);
    }
    m.innerHTML = '<div style="background:#0f172a;border:2px solid #f59e0b;border-radius:12px;max-width:480px;width:100%;padding:20px;color:#f8fafc;box-shadow:0 16px 40px rgba(0,0,0,.75)">' +
      '<div style="font-size:16px;font-weight:700;color:#fbbf24;margin-bottom:8px">⚠ OrcaSlicer-Profile ins Netzlaufwerk schreiben?</div>' +
      '<div style="font-size:13.5px;color:#e2e8f0;line-height:1.5;margin-bottom:16px">Es werden <b>' + count + ' Profil(e)</b> direkt in deinen OrcaSlicer-Ordner geschrieben.<br><br><span style="color:#fde68a">Falls <b>OrcaSlicer</b> gerade geöffnet ist, bitte zuerst schließen (oder danach neu starten und dort vorher nicht speichern), damit nichts überschrieben wird.</span></div>' +
      '<div style="display:flex;justify-content:flex-end;gap:10px">' +
      '<button type="button" id="btnOrcaNetCancel" style="background:#334155;color:#f8fafc;border:none;border-radius:6px;padding:8px 14px;cursor:pointer">Abbrechen</button>' +
      '<button type="button" id="btnOrcaNetOk" style="background:#16a34a;color:#fff;border:none;border-radius:6px;padding:8px 16px;font-weight:700;cursor:pointer">Jetzt schreiben</button>' +
      '</div></div>';
    m.style.display = 'flex';
    document.getElementById('btnOrcaNetCancel').onclick = () => { m.style.display = 'none'; resolve(false); };
    document.getElementById('btnOrcaNetOk').onclick = () => { m.style.display = 'none'; resolve(true); };
  });
}

async function syncAllToOrcaNetwork() {
  const r = await (await fetch('api/export_orca_json')).json();
  if (!r.ok || !Array.isArray(r.files)) return alert(r.error || 'Export failed');
  if (!(await confirmOrcaNetWrite(r.files.length))) return;
  const w = await (await fetch('api/orca_net_write', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({files: r.files})
  })).json();
  if (!w.ok) return alert(w.error || 'Write failed');
  if (typeof msg === 'function') msg('✓ ' + w.written + ' Profil(e) ins Netzlaufwerk geschrieben');
  await openOrcaDiffSmart();
}

function _renderOrcaDiffBanner() {
  const topBtn = document.getElementById('btnPickOrcaDiff');
  if (typeof SETTINGS !== 'undefined' && SETTINGS.orca_sync_mode === 'network') {
    if (topBtn) {
      topBtn.textContent = _tr('Reload');
      topBtn.onclick = () => openOrcaDiffSmart();
      let pushAllBtn = document.getElementById('btnPushAllOrcaNet');
      const applyBtn = document.getElementById('btnApplyOrcaDiff');
      if (!pushAllBtn && applyBtn && applyBtn.parentNode) {
        pushAllBtn = document.createElement('button');
        pushAllBtn.id = 'btnPushAllOrcaNet';
        pushAllBtn.type = 'button';
        pushAllBtn.style.cssText = 'background:#1e3a8a;border:1px solid #3b82f6;color:#dbeafe';
        applyBtn.parentNode.insertBefore(pushAllBtn, applyBtn);
      }
      if (pushAllBtn) {
        pushAllBtn.style.display = 'inline-block';
        pushAllBtn.textContent = _tr('Write All to Orca');
        pushAllBtn.onclick = () => syncAllToOrcaNetwork();
      }
    }
    const b = document.getElementById('orcaDiffPathBanner');
    const ts = new Date().toLocaleString();
    if (b) b.innerHTML = `<span style="color:#4ade80;font-size:12px"><b>${_tr('Network share mode active')}:</b> ${SETTINGS.orca_net_dir || '/mnt/omv_media/OrcaSlicer_Filaments'}</span> <span style="color:#9ca3af;font-size:12px">(${ts})</span>`;
    return;
  }
  const pushAllBtn = document.getElementById('btnPushAllOrcaNet');
  if (pushAllBtn) pushAllBtn.style.display = 'none';
  if (topBtn) {
    topBtn.textContent = _tr('Choose Orca Folder...');
    topBtn.onclick = () => pickOrcaDiffDir();
  }
  if (topBtn) {
    topBtn.textContent = _tr('Choose Orca Folder...');
    topBtn.onclick = () => pickOrcaDiffDir();
  }
  const b = document.getElementById('orcaDiffPathBanner');
  if (!b) return;
  const rawP = (typeof SETTINGS !== 'undefined' && SETTINGS.orca_path) ? SETTINGS.orca_path.trim() : '';
  const defP = '%APPDATA%\\OrcaSlicer\\user';
  if (!rawP) {
    b.innerHTML =
      '<div style="background:#451a03;border:1px solid #d97706;color:#fde68a;padding:8px 10px;border-radius:6px">' +
      '<b>' + _tr('Note:') + '</b> ' + _tr('No OrcaSlicer path set in Settings yet') +
      ' (' + _tr('Default:') + ' <code>' + defP + '</code>). ' +
      '<button type="button" style="padding:2px 7px;font-size:11px;margin-left:6px" ' +
      'onclick="navigator.clipboard&&navigator.clipboard.writeText(\'%APPDATA%\\\\OrcaSlicer\\\\user\');msg(_tr(\'Path copied\'))">' +
      _tr('Copy Path') + '</button>' +
      '<div style="font-size:11px;color:#fcd34d;margin-top:3px">' +
      _tr('Cryptic subfolders (e.g. 08dd646f-...) are scanned automatically.') + '</div></div>';
  } else {
    b.innerHTML =
      '<div style="background:#0f172a;border:1px solid #334155;color:#cbd5e1;padding:7px 10px;border-radius:6px">' +
      '<b>' + _tr('Settings Path:') + '</b> <code>' + rawP + '</code> ' +
      '<button type="button" style="padding:2px 7px;font-size:11px;margin-left:6px" ' +
      'onclick="copyOrcaDefaultPath()">' + _tr('Copy') + '</button>' +
      '<span style="color:#94a3b8;font-size:11px;margin-left:6px">(' +
      _tr('UUID subfolders are scanned automatically') + ')</span></div>';
  }
}
let _ORCA_SESSION_FILES = null;
function _orcaShouldRemember() {
  const hasPath = !!(typeof SETTINGS !== 'undefined' && SETTINGS.orca_path && SETTINGS.orca_path.trim());
  const cbOn = (typeof SETTINGS === 'undefined' || SETTINGS.orca_remember_dir !== false);
  return hasPath && cbOn;
}
function _idbOrcaHandle(mode, val) {
  return new Promise(res => {
    try {
      const req = indexedDB.open('cfs_orca_diff_db', 1);
      req.onupgradeneeded = () => req.result.createObjectStore('handles');
      req.onerror = () => res(null);
      req.onsuccess = () => {
        const tx = req.result.transaction('handles', mode === 'set' ? 'readwrite' : 'readonly');
        const st = tx.objectStore('handles');
        if (mode === 'set') { st.put(val, 'orca_dir'); tx.oncomplete = () => res(true); }
        else { const g = st.get('orca_dir'); g.onsuccess = () => res(g.result || null); g.onerror = () => res(null); }
      };
    } catch (e) { res(null); }
  });
}
async function autoCheckOrcaNetworkDiff() {
  if ((typeof SETTINGS === 'undefined') || SETTINGS.orca_sync_mode !== 'network') return;
  const r = await (await fetch('api/orca_net_files')).json();
  if (!r.ok) return;
  const fakeFiles = (r.files || []).map(f => ({
    name: f.filename,
    webkitRelativePath: 'filament/' + f.filename,
    text: async () => f.content
  }));
  await runOrcaDiffFromFiles(fakeFiles, true);
  const stEl = document.getElementById('orcaDiffQuickStatus') || Array.from(document.querySelectorAll('span,div')).find(el => el.children.length === 0 && /Noch nicht mit OrcaSlicer verglichen|Not compared with OrcaSlicer/i.test(el.textContent));
  if (stEl && Array.isArray(ORCA_DIFF_ROWS)) {
    const diffs = ORCA_DIFF_ROWS.filter(x => x.status === 'diff' || x.status === 'new' || x.status === 'k1only').length;
    const total = ORCA_DIFF_ROWS.length;
    stEl.id = 'orcaDiffQuickStatus';
    stEl.style.color = diffs ? '#fbbf24' : '#4ade80';
    stEl.style.fontWeight = '600';
    stEl.textContent = diffs ? `⚠ ${diffs} Abweichung(en) zu OrcaSlicer (${total} Profile)` : `✓ OrcaSlicer synchron (${total} Profile)`;
  }
}
async function openOrcaDiffSmart() {
  if (typeof SETTINGS !== 'undefined' && SETTINGS.orca_sync_mode === 'network') {
    await autoCheckOrcaNetworkDiff();
    document.getElementById('orcaDiffModal').classList.add('open');
    return;
  }
  _renderOrcaDiffBanner();
  document.getElementById('orcaDiffSummary').innerHTML = '';
  document.getElementById('btnApplyOrcaDiff').style.display = 'none';
  if (typeof _updateOrcaDiffMainBtn === 'function') _updateOrcaDiffMainBtn();
  document.getElementById('orcaDiffModal').classList.add('open');
  if (_orcaShouldRemember()) {
    const savedDh = await _idbOrcaHandle('get');
    if (savedDh) {
      try {
        let perm = await savedDh.queryPermission({ mode: 'read' });
        if (perm !== 'granted') perm = await savedDh.requestPermission({ mode: 'read' });
        if (perm === 'granted') {
          const fs = [];
          await _walkDirHandle(savedDh, fs);
          if (fs.length) { await runOrcaDiffFromFiles(fs); return; }
        }
      } catch (e) {}
    }
    if (_ORCA_SESSION_FILES && _ORCA_SESSION_FILES.length) {
      await runOrcaDiffFromFiles(_ORCA_SESSION_FILES);
      return;
    }
    try {
      const savedSnap = null; try { localStorage.setItem('cfs_orca_diff_snap', JSON.stringify({ ts: tsNow, entries: parsedEntries })); } catch(e) {}
      if (savedSnap && Array.isArray(savedSnap.entries) && savedSnap.entries.length) {
        _renderOrcaDiffFromEntries(savedSnap.entries, savedSnap.ts || '');
        return;
      }
    } catch (e) {}
  }
  document.getElementById('orcaDiffList').innerHTML =
    '<div style="color:#9ca3af;font-size:12px;padding:12px;text-align:center">' +
    'Klicke oben rechts auf <b>Choose Orca Folder...</b> und waehle deinen Orca <code>user</code>-Ordner aus.</div>';
  pickOrcaDiffDir();
}
async function pickOrcaDiffDir() {
  if (window.showDirectoryPicker) {
    try {
      const dh = await window.showDirectoryPicker({ id: 'orca-filaments', mode: 'read' });
      if (_orcaShouldRemember()) await _idbOrcaHandle('set', dh);
      const fs = [];
      await _walkDirHandle(dh, fs);
      _ORCA_SESSION_FILES = fs;
      await runOrcaDiffFromFiles(fs);
      return;
    } catch (e) { if (e && e.name === 'AbortError') return; }
  }
  document.getElementById('orcaDiffDir').click();
}
async function runOrcaDiffFromFiles(fileArr) {
  if (_orcaShouldRemember() && fileArr && fileArr.length) _ORCA_SESSION_FILES = [...fileArr];
  _renderOrcaDiffBanner();
  const listEl = document.getElementById('orcaDiffList');
  const sumEl = document.getElementById('orcaDiffSummary');
  listEl.innerHTML = '<div style="color:#9ca3af;padding:10px">Analysiere OrcaSlicer-Profile...</div>';
  const jsonFiles = [...(fileArr || [])].filter(f => {
    if (!f || !f.name || !f.name.toLowerCase().endsWith('.json')) return false;
    const rel = String(f.webkitRelativePath || '').replace(/\\/g, '/').toLowerCase();
    if (rel.includes('/machine/') || rel.includes('/process/')) return false;
    if (/_\d{14}\.json$/i.test(f.name) || /^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(f.name)) return false;
    return true;
  });
  const parsedEntries = [];
  for (const f of jsonFiles) {
    try {
      const raw = await f.text(), cfg = JSON.parse(String(raw).replace(/^\uFEFF/, ''));
      const cfgType = String(_orcaPick(cfg, 'type', '')).trim(); if (cfgType && cfgType !== 'filament') continue;
      const rawName = String(_orcaPick(cfg, 'name', f.name.replace(/\.json$/i, ''))).split('@')[0].trim();
      const inh = String(_orcaPick(cfg, 'inherits', '')).split('@')[0].trim();
      if (!rawName && !cfg.filament_type) continue;
      let mtype = String(_orcaPick(cfg, 'filament_type', '')).trim();
      const probe = `${mtype} ${rawName} ${inh}`;
      if (!mtype) mtype = ['PLA-CF','PETG-CF','PA-CF','ASA','ABS','PETG','TPU','PA','PC','PLA'].find(c => probe.toUpperCase().includes(c)) || 'PLA';
      let brand = String(_orcaPick(cfg, 'filament_vendor', '')).trim();
      if (!brand) brand = ['Creality','Sunlu','Jayo','Eryone','eSun','Bambu','Polymaker','Prusament','Anycubic','Elegoo'].find(k => `${rawName} ${inh}`.toLowerCase().includes(k.toLowerCase())) || 'Custom';
      let fullName = rawName || mtype;
      if (fullName.toLowerCase().startsWith(brand.toLowerCase() + ' ')) fullName = fullName.slice(brand.length + 1).trim();
      const noz = Number(_orcaPick(cfg, 'nozzle_temperature', 220)) || 220;
      const noz1 = Number(_orcaPick(cfg, 'nozzle_temperature_initial_layer', noz)) || noz;
      const defBed = /ABS|ASA|PC/i.test(mtype) ? 100 : (/PETG|PCTG/i.test(mtype) ? 75 : (/TPU/i.test(mtype) ? 45 : 60));
      const bed = Number(_orcaPick(cfg, 'textured_plate_temp', defBed)) || defBed;
      const flow = Number(_orcaPick(cfg, 'filament_max_volumetric_speed', 15)) || 15;
      const dens = Number(_orcaPick(cfg, 'filament_density', 1.24)) || 1.24;
      const orcaFlat = {};
      Object.keys(cfg || {}).forEach(k => {
        const v = cfg[k];
        orcaFlat[k] = Array.isArray(v) ? (v.length ? String(v[0]) : '') : (v !== null && v !== undefined ? String(v) : '');
      });
      parsedEntries.push({ raw, fileName: raw.fileName || '', brand, fullName, mtype, noz, noz1, bed, flow, dens, orca: orcaFlat, blocked: _checkCfsAllowed(probe) });
    } catch (e) {}
  }
  const tsNow = new Date().toLocaleString();
  if (_orcaShouldRemember() && parsedEntries.length) {
    try { localStorage.removeItem('cfs_orca_diff_snap'); } catch (e) {}
  }
  _renderOrcaDiffFromEntries(parsedEntries, tsNow);
  if (typeof _updateOrcaDiffMainBtn === 'function') _updateOrcaDiffMainBtn();
}
function stageSingleDiffParam(idx, rIdx, dir) {
  const r = ORCA_DIFF_ROWS[idx];
  const d = r && r.rowsDetail ? r.rowsDetail[rIdx] : null;
  if (!r || !d || !d.key) return;
  if (!d.origOrca) {
    d.origOrca = d.orca; d.origRawOrca = d.rawOrca;
    d.origK1c = d.k1c; d.origRawK1c = d.rawK1c; d.origDiff = d.diff;
  }
  if (dir === 'to_k1c') {
    d.rawK1c = d.origRawOrca; d.k1c = d.origOrca;
    d.rawOrca = d.origRawOrca; d.orca = d.origOrca;
    d.diff = false; d.staged = 'to_k1c';
  } else if (dir === 'to_orca') {
    d.rawOrca = d.origRawK1c; d.orca = d.origK1c;
    d.rawK1c = d.origRawK1c; d.k1c = d.origK1c;
    d.diff = false; d.staged = 'to_orca';
  } else if (dir === 'undo') {
    d.rawOrca = d.origRawOrca; d.orca = d.origOrca;
    d.rawK1c = d.origRawK1c; d.k1c = d.origK1c;
    d.diff = d.origDiff; d.staged = null;
  }
  r.dirty = r.rowsDetail.some(x => !!x.staged);
  openOrcaDiffDetail(idx);
}
function toggleRowDir(idx, dir, checked) {
  const r = ORCA_DIFF_ROWS[idx];
  if (!r) return;
  if (dir === 'k1c') {
    r.selToK1c = checked;
    if (checked && !r.hasMixedDetail) r.selToOrca = false;
  } else if (dir === 'orca') {
    r.selToOrca = checked;
    if (checked && !r.hasMixedDetail) r.selToK1c = false;
  }
  r.selected = !!r.selToK1c;
  _refreshOrcaDiffListOnly();
}
function _updateOrcaDiffMainBtn() {
  const rows = Array.isArray(ORCA_DIFF_ROWS) ? ORCA_DIFF_ROWS : [];
  const hasAct = rows.some(r => (r.status==='diff'||r.status==='new'||r.status==='k1only'||r.detailLock) && !(r.o&&r.o.blocked));
  const sw = document.getElementById('orcaDiffSelectAllWrap');
  if (sw) sw.style.display = hasAct ? 'inline-flex' : 'none';
  const btn = document.getElementById('btnApplyOrcaDiff');
  const nK1 = rows.filter(r => r.selToK1c).length;
  const nOr = rows.filter(r => r.selToOrca).length;
  if (btn) {
    btn.style.display = hasAct ? 'inline-block' : 'none';
    btn.disabled = (nK1 + nOr) === 0;
    btn.style.opacity = (nK1 + nOr) > 0 ? '1' : '0.4';
    const pts = [];
    if (nK1) pts.push(nK1 + ' → ' + _tr('Printer'));
    if (nOr) pts.push(nOr + ' ← Orca');
    btn.textContent = _tr('Sync Selected') + (pts.length ? ' (' + pts.join(', ') + ')' : '');
  }
}
async function confirmOrcaDiffDetail() {
  const idx = window.__ODD_ACTIVE_IDX;
  const r = idx !== undefined ? ORCA_DIFF_ROWS[idx] : null;
  if (!r) return;
  const nK = r.rowsDetail.filter(d => d.staged === 'to_k1c').length;
  const nO = r.rowsDetail.filter(d => d.staged === 'to_orca').length;
  r.selToK1c = nK > 0;
  r.selToOrca = nO > 0;
  r.hasMixedDetail = (nK > 0 && nO > 0);
  r.detailLock = (nK > 0 || nO > 0) ? { k1c: nK > 0, orca: nO > 0 } : null;
  r.stagedSummary = [nK ? nK + ' → ' + _tr('Printer') : '', nO ? nO + ' ← Orca' : ''].filter(Boolean).join(' · ');
  r.selected = r.selToK1c;
  const m = document.getElementById('orcaDiffDetailModal');
  if (m) m.classList.remove('open');
  if (typeof _refreshOrcaDiffListOnly === 'function') _refreshOrcaDiffListOnly();
}
function closeOrcaDiffDetail() {
  const idx = window.__ODD_ACTIVE_IDX;
  const r = idx !== undefined ? ORCA_DIFF_ROWS[idx] : null;
  if (r && r.rowsDetail) {
    r.rowsDetail.forEach((d, rIdx) => {
      if (d.staged) stageSingleDiffParam(idx, rIdx, 'undo');
    });
  }
  const m = document.getElementById('orcaDiffDetailModal');
  if (m) m.classList.remove('open');
}
function openOrcaDiffDetail(idx) {
  const r = ORCA_DIFF_ROWS[idx]; if (!r || !r.rowsDetail) return;
  let m = document.getElementById('orcaDiffDetailModal');
  if (!m) {
    m = document.createElement('div'); m.id = 'orcaDiffDetailModal';
    m.className = 'modal'; m.style.zIndex = '10100';
    m.onclick = (e) => { if (e.target === m) closeOrcaDiffDetail(); };
    m.innerHTML =
      '<div class="box" style="max-width:860px;max-height:84vh;' +
      'display:flex;flex-direction:column">' +
      '<h3 id="oddTitle" style="margin:0 0 6px"></h3>' +
      '<div id="oddSub" style="font-size:12px;color:#9ca3af;margin-bottom:10px"></div>' +
      '<div style="overflow-y:auto;flex:1;border:1px solid #1f2937;border-radius:8px">' +
      '<table style="width:100%;border-collapse:collapse;font-size:12.5px">' +
      '<thead style="position:sticky;top:0;background:#1b202b">' +
      '<tr style="border-bottom:1px solid #374151;color:#9ca3af;text-align:left">' +
      '<th style="padding:7px">Parameter</th><th style="padding:7px">OrcaSlicer</th>' +
      '<th style="padding:7px;text-align:center">Sync</th>' +
      `<th style="padding:7px">${_tr('Printer')}</th>` +
      '<th style="padding:7px">Status</th></tr></thead>' +
      '<tbody id="oddBody"></tbody></table></div>' +
      '<div style="display:flex;justify-content:flex-end;margin-top:12px">' +
      '<button type="button" class="ok" ' +
      'onclick="document.getElementById(\'orcaDiffDetailModal\').classList.remove(\'open\')">' +
      `${_tr('Close')}</button>` +
      '<button type="button" id="oddApplyBtn" class="ok" disabled ' +
      'style="margin-left:8px;opacity:0.45" onclick="confirmOrcaDiffDetail()">' +
      `${_tr('Apply')}</button></div></div>`;
    document.body.appendChild(m);
  }
  const t0 = r.o ? `${r.o.brand} ${r.o.fullName}` : `${r.k.brand} ${r.k.name}`;
  const t1 = r.k ? ` <span style="font-size:12px;color:#9ca3af">ID ${r.k.id}</span>` : '';
  document.getElementById('oddTitle').innerHTML = t0 + t1;
  const openDiffs = r.rowsDetail.filter(x => x.diff).length;
  document.getElementById('oddSub').textContent = openDiffs
    ? `${openDiffs} ${_tr('difference(s) found')}` : _tr('All compared values match');
  const grpNames = {
    filament: 'Filament', cooling: _tr('Cooling'),
    overrides: _tr('Setting Overrides'), advanced: _tr('Advanced')
  };
  let lastGrp = '';
  document.getElementById('oddBody').innerHTML = r.rowsDetail.map((d, rIdx) => {
    let hdr = '';
    if (d.grp && d.grp !== lastGrp) {
      lastGrp = d.grp;
      hdr = '<tr style="background:#111827;color:#93c5fd;font-weight:700">' +
        `<td colspan="5" style="padding:6px 8px">${grpNames[d.grp] || d.grp}</td></tr>`;
    }
    let bg = 'color:#cbd5e1;', btns = '', st = '<span style="color:#64748b">-</span>';
    const bStyle = 'padding:2px 6px;font-size:11px;color:#fff;';
    if (d.staged === 'to_k1c') {
      bg = 'background:rgba(29,78,216,0.18);color:#bfdbfe;font-weight:600;';
      st = `<span style="color:#60a5fa">✓ → ${_tr('Printer')} (${d.k1c})</span>`;
      btns = `<button type="button" title="Undo" style="${bStyle}background:#475569" ` +
        `onclick="stageSingleDiffParam(${idx},${rIdx},'undo')">↩️</button>`;
    } else if (d.staged === 'to_orca') {
      bg = 'background:rgba(4,120,87,0.18);color:#a7f3d0;font-weight:600;';
      st = `<span style="color:#34d399">✓ ← Orca (${d.orca})</span>`;
      btns = `<button type="button" title="Undo" style="${bStyle}background:#475569" ` +
        `onclick="stageSingleDiffParam(${idx},${rIdx},'undo')">↩️</button>`;
    } else if (d.diff && d.key && r.k && r.o) {
      bg = 'background:rgba(245,158,11,0.14);color:#fde68a;font-weight:600;';
      btns = '<div style="display:inline-flex;gap:4px">' +
        `<button type="button" style="${bStyle}background:#1d4ed8" ` +
        `onclick="stageSingleDiffParam(${idx},${rIdx},'to_k1c')">→ ${_tr('Printer')}</button>` +
        `<button type="button" style="${bStyle}background:#047857" ` +
        `onclick="stageSingleDiffParam(${idx},${rIdx},'to_orca')">← Orca</button></div>`;
    }
    return hdr + `<tr style="border-bottom:1px solid #1f2937;${bg}">` +
      `<td style="padding:6px 8px">${d.param}</td>` +
      `<td style="padding:6px 8px">${d.orca}</td>` +
      `<td style="padding:4px 6px;text-align:center;white-space:nowrap">${btns}</td>` +
      `<td style="padding:6px 8px">${d.k1c}</td>` +
      `<td style="padding:6px 8px;white-space:nowrap">${st}</td></tr>`;
  }).join('');
  window.__ODD_ACTIVE_IDX = idx;
  const ab = document.getElementById('oddApplyBtn');
  if (ab) { ab.disabled = !r.dirty; ab.style.opacity = r.dirty ? '1' : '0.45'; }
  m.classList.add('open');
}


function _renderOrcaDiffFromEntries(entries, tsLabel) {
  _renderOrcaDiffBanner();
  const listEl = document.getElementById('orcaDiffList');
  const sumEl = document.getElementById('orcaDiffSummary');
  if (tsLabel && _orcaShouldRemember()) {
    const b = document.getElementById('orcaDiffPathBanner');
    if (b) b.innerHTML += '<div style="font-size:11px;color:#86efac;margin-top:4px">Gespeicherter Orca-Stand: <b>' + tsLabel + '</b> (zum Aktualisieren oben rechts <b>Orca-Ordner waehlen...</b> klicken)</div>';
  }
  const orcaMap = new Map();
  for (const it of (entries || [])) {
    const key = `${String(it.brand||'').toLowerCase()}|${String(it.fullName||'').toLowerCase()}`;
    orcaMap.set(key, it);
  }
  const allItems = (typeof ITEMS !== 'undefined' ? ITEMS : []);
  const k1Map = new Map();
  for (const it of allItems) {
    if (!it) continue;
    const key = `${String(it.brand||'').toLowerCase()}|${String(it.name||'').toLowerCase()}`;
    const obj = { id: it.id, custom: !!it.custom, brand: it.brand || '', name: it.name || '', type: it.type || '', nozzle: Number(it.nozzle_temp ?? 0), nozzle1: Number((it.orca && it.orca.nozzle_temperature_initial_layer) ?? it.nozzle_temp_initial ?? it.nozzle_temp ?? 0), bed: Number(it.bed_temp ?? 0), flow: Number(it.max_vol ?? 0), dens: Number(it.density ?? 1.24), orca: it.orca || {} };
    if (!k1Map.has(key) || it.custom) k1Map.set(key, obj);
    const bLow = String(it.brand||'').toLowerCase(), nLow = String(it.name||'').toLowerCase();
    if (bLow && nLow.startsWith(bLow + ' ')) {
      const k2 = `${bLow}|${nLow.slice(bLow.length + 1).trim()}`;
      if (!k1Map.has(k2) || it.custom) k1Map.set(k2, obj);
    }
  }
  ORCA_DIFF_ROWS = [];
  const matchedK1Ids = new Set();
  let nDiff = 0, nNew = 0, nMissing = 0, nOk = 0;
  const k1ById = new Map();
  const k1ByName = new Map();
  const normN = (str) => String(str || '').toLowerCase().replace(/\s*\(\d{5}\)\s*$/g, '').replace(/\s*@.*$/g, '').replace(/[-_/]+/g, ' ').replace(/\b(high\s*speed|hyperspeed|hyper|rapid|fast)\b/g, 'hs').replace(/\s+/g, ' ').trim();
  for (const obj of k1Map.values()) {
    if (obj.id) k1ById.set(String(obj.id), obj);
    const nb = String(obj.brand || '').toLowerCase().trim();
    const nk = normN(obj.name);
    const nbk = `${nb}|${nk}`;
    if (nk && (!k1ByName.has(nbk) || obj.custom)) k1ByName.set(nbk, obj);
    if (nk === 'cr-hyper pla' || nk === 'hyper pla' || String(obj.id) === '01001') { k1ByName.set('hyper pla', obj); k1ByName.set('creality hyper pla', obj); }
  }
  for (const [key, o] of orcaMap.entries()) {
    const idMatch = String(o.fullName || '').match(/\((\d{5})\)/);
    const extractedId = idMatch ? idMatch[1] : '';
    const oClean = normN(o.fullName);
    const cleanKey = `${String(o.brand||'').toLowerCase()}|${oClean}`;
    const oBrand = String(o.brand || '').toLowerCase().trim();
    const k = (extractedId && k1ById.get(extractedId)) || k1Map.get(key) || k1Map.get(cleanKey) || k1ByName.get(`${oBrand}|${oClean}`) || k1ByName.get(`|${oClean}`);
    if (!k) {
      if (o.blocked || (o.brand.toLowerCase()==='generic' && ['bvoh','hips','pet','pva'].includes(o.fullName.toLowerCase()))) continue;
      nNew++;
      ORCA_DIFF_ROWS.push({ status: 'new', o, k: null, diffs: [_tr('Missing on K1C')] });
    } else {
      if (k.id) matchedK1Ids.add(String(k.id));
      k1Map.delete(key);
      const diffs = [];
      const oFull = Object.assign((typeof _getOrcaDefaultsClient === 'function' ? _getOrcaDefaultsClient(o.mtype) : {}), o.orca || {});
      oFull.nozzle_temperature = String(o.noz);
      oFull.nozzle_temperature_initial_layer = String(o.noz1 || o.noz);
      oFull.textured_plate_temp = String(o.bed);
      oFull.textured_plate_temp_initial_layer = String(o.bed);
      oFull.filament_max_volumetric_speed = String(o.flow);
      oFull.filament_density = String(o.dens || 1.24);
      const kFull = Object.assign((typeof _getOrcaDefaultsClient === 'function' ? _getOrcaDefaultsClient(k.type || o.mtype) : {}), k.orca || {});
      kFull.nozzle_temperature = String(k.nozzle);
      kFull.nozzle_temperature_initial_layer = String(k.nozzle1 || k.nozzle);
      kFull.textured_plate_temp = String(k.bed);
      kFull.textured_plate_temp_initial_layer = String(k.bed);
      kFull.filament_max_volumetric_speed = String(k.flow);
      kFull.filament_density = String(k.dens || 1.24);
      const rowsDetail = [
        { param: _tr('Material Type'), orca: o.mtype, k1c: k.type || '-', diff: String(o.mtype||'').toUpperCase() !== String(k.type||'').toUpperCase(), grp: 'filament' }
      ];
      (window.ORCA_SPECS || []).forEach(([sk, defV, isBool, sLbl, sGrp]) => {
        const ov = String(oFull[sk] !== undefined ? oFull[sk] : defV).trim();
        const kv = String(kFull[sk] !== undefined ? kFull[sk] : defV).trim();
        const oIsNil = (ov === '' || ov === 'nil');
        const kIsNil = (kv === '' || kv === 'nil');
        let isD = (oIsNil !== kIsNil) ? false : (ov !== kv);
        if (sk === 'filament_start_gcode' || sk === 'filament_end_gcode') {
          if (!ov || /^;filament (start|end) gcode\s*$/i.test(kv.trim())) isD = false;
        }
        if (!isD && !oIsNil && !kIsNil && !isBool && !isNaN(parseFloat(ov)) && !isNaN(parseFloat(kv)) && !String(ov).endsWith('%')) {
          isD = Math.abs(parseFloat(ov) - parseFloat(kv)) >= 0.01;
        }
        const fmtV = v => (v === '' || v === 'nil') ? _tr('Default (Printer)') : v;
        rowsDetail.push({ key: sk, rawOrca: ov, rawK1c: kv, param: _tr(sLbl || sk), orca: fmtV(ov), k1c: fmtV(kv), diff: isD, grp: sGrp || 'filament' });
      });
      rowsDetail.forEach(d => { if (d.diff) diffs.push(`${d.param}: ${d.orca} vs ${d.k1c}`); });
      if (diffs.length && k.custom) {
        nDiff++;
        ORCA_DIFF_ROWS.push({ status: 'diff', o, k, diffs, rowsDetail });
      } else {
        nOk++;
        ORCA_DIFF_ROWS.push({ status: 'ok', o, k, diffs: [], rowsDetail });
      }
    }
  }
  const seenK1Only = new Set();
  for (const k of k1Map.values()) {
    if (!k.custom || matchedK1Ids.has(String(k.id)) || seenK1Only.has(String(k.id))) continue;
    seenK1Only.add(String(k.id));
    nMissing++;
    ORCA_DIFF_ROWS.push({ status: 'k1only', o: null, k, diffs: [_tr('Not found in OrcaSlicer')] });
  }
  sumEl.innerHTML =
    `<span style="background:#78350f;color:#fde68a;padding:3px 9px;border-radius:999px">${_tr('Differences')}: <b>${nDiff}</b></span>` +
    `<span style="background:#1e3a8a;color:#93c5fd;padding:3px 9px;border-radius:999px">${_tr('Only in Orca')}: <b>${nNew}</b></span>` +
    `<span style="background:#422006;color:#fbbf24;border:1px solid #b45309;padding:3px 9px;border-radius:999px">${_tr('Only on Printer')}: <b>${nMissing}</b></span>` +
    `<span style="background:#14532d;color:#86efac;padding:3px 9px;border-radius:999px">${_tr('In Sync')}: <b>${nOk}</b></span>`;
  if (!ORCA_DIFF_ROWS.length) {
    listEl.innerHTML = '<div style="color:#9ca3af;padding:10px">Keine Benutzer-Filamentprofile im ausgewaehlten Ordner gefunden.</div>';
    document.getElementById('btnApplyOrcaDiff').style.display = 'none';
    return;
  }
  const order = { diff: 0, new: 1, k1only: 2, ok: 3 };
  ORCA_DIFF_ROWS.sort((a, b) => order[a.status] - order[b.status]);
  window._refreshOrcaDiffListOnly = function() {
    const listEl = document.getElementById('orcaDiffList');
    if (!listEl) return;
  listEl.innerHTML = ORCA_DIFF_ROWS.map((r, idx) => {
    const canSync = (r.status === 'diff' || r.status === 'new') && !r.o.blocked;
    const idTxt = r.k && r.k.id ? ` &middot; <code>ID ${r.k.id}</code>` : ' &middot; <span style="color:#93c5fd">Neu</span>';
    const title = r.o ? `<b>${r.o.brand}</b> ${r.o.fullName} <span style="color:#9ca3af">(${r.o.mtype}${idTxt})</span>` : `<b>${r.k.brand}</b> ${r.k.name} <span style="color:#9ca3af">(${r.k.type} &middot; <code>ID ${r.k.id}</code>)</span>`;
    const badge = r.status === 'diff' ? '<span style="background:#78350f;color:#fde68a;padding:2px 7px;border-radius:999px;font-size:11px">DIFF</span>'
      : r.status === 'new' ? '<span style="background:#1e3a8a;color:#93c5fd;padding:2px 7px;border-radius:999px;font-size:11px">ORCA ONLY</span>'
      : r.status === 'k1only' ? '<span style="background:#422006;color:#fbbf24;border:1px solid #b45309;padding:2px 7px;border-radius:999px;font-size:11px">PRINTER ONLY</span>'
      : '<span style="background:#14532d;color:#86efac;padding:2px 7px;border-radius:999px;font-size:11px">OK</span>';
    const hasDetails = Array.isArray(r.rowsDetail) && r.rowsDetail.length > 0;
    const sub = r.diffs.length
      ? `<div style="font-size:11.5px;color:#fbbf24;margin-top:2px">${r.diffs.length} Unterschied${r.diffs.length>1?'e':''} &middot; <span style="text-decoration:underline;cursor:pointer">${_tr('Show details')} &#9656;</span></div>`
      : (hasDetails ? `<div style="font-size:11px;color:#9ca3af;margin-top:2px;cursor:pointer">${_tr('Compare all values')} &#9656;</div>` : '');
    const blk = r.o && r.o.blocked;
    const dl = r.detailLock;
    const cK = !blk && (dl ? dl.k1c : (r.status === 'diff' || r.status === 'new'));
    const cO = !blk && (dl ? dl.orca : (r.status === 'diff' || r.status === 'k1only'));
    const pK = cK ? `<label onclick="event.stopPropagation()" style="display:inline-flex;align-items:center;gap:4px;padding:3px 7px;border-radius:6px;font-size:11.5px;font-weight:600;cursor:pointer;border:1px solid ${r.selToK1c?'#22c55e':'#374151'};background:${r.selToK1c?'#14532d':'#1f2937'};color:${r.selToK1c?'#86efac':'#cbd5e1'}"><input type="checkbox" ${r.selToK1c?'checked':''} onchange="toggleRowDir(${idx},'k1c',this.checked)">→ ${_tr('Printer')}</label>` : '';
    const pO = cO ? `<label onclick="event.stopPropagation()" style="display:inline-flex;align-items:center;gap:4px;padding:3px 7px;border-radius:6px;font-size:11.5px;font-weight:600;cursor:pointer;border:1px solid ${r.selToOrca?'#38bdf8':'#374151'};background:${r.selToOrca?'#0c4a6e':'#1f2937'};color:${r.selToOrca?'#7dd3fc':'#cbd5e1'}"><input type="checkbox" ${r.selToOrca?'checked':''} onchange="toggleRowDir(${idx},'orca',this.checked)">← Orca</label>` : '';
    const cb = (pK || pO) ? `<span style="display:inline-flex;align-items:center;gap:5px;flex-shrink:0">${pK}${pO}</span>` : '';
    const clickAttr = hasDetails ? ` onclick="openOrcaDiffDetail(${idx})"` : '';
    return `<div${clickAttr} style="display:flex;align-items:center;justify-content:space-between;gap:10px;background:#111827;padding:8px 10px;border-radius:6px;border:1px solid #374151;${hasDetails?'cursor:pointer;':''}">` +
      `<span style="display:flex;align-items:center;gap:8px">${cb}<span>${title}${sub}</span></span>${badge}</div>`;
  }).join('');
    _updateOrcaDiffMainBtn();
  };
  window._refreshOrcaDiffListOnly();
  document.getElementById('btnApplyOrcaDiff').style.display = (nDiff + nNew > 0) ? 'inline-block' : 'none';
  const qSt = document.getElementById('orcaDiffQuickStatus');
  if (qSt) {
    if (nDiff + nNew + nMissing === 0) {
      qSt.innerHTML = '<span style="background:#052e16;border:1px solid #166534;color:#86efac;padding:6px 14px;border-radius:999px;font-size:14.5px;font-weight:700;border-width:1.5px;display:inline-flex;align-items:center;gap:6px">&#10003; OrcaSlicer: ' + _tr('In Sync') + ' (0 ' + _tr('Differences') + ')</span>';
    } else {
      const pList = [];
      if (nDiff) pList.push(nDiff + ' ' + _tr('Differences'));
      if (nNew) pList.push(nNew + ' ' + _tr('Only in Orca'));
      if (nMissing) pList.push(nMissing + ' ' + _tr('Only on Printer'));
      qSt.innerHTML = '<span style="background:#451a03;border:1px solid #d97706;color:#fde68a;padding:6px 14px;border-radius:999px;font-size:14.5px;font-weight:700;border-width:1.5px;display:inline-flex;align-items:center;gap:6px">&#9888; OrcaSlicer: ' + pList.join(' &middot; ') + '</span>';
    }
  }
  const _ex = document.getElementById('orcaDiffMainAlert'); if (_ex) _ex.remove(); return; let alertBar = document.getElementById('orcaDiffMainAlert');
  if (!alertBar) {
    alertBar = document.createElement('div');
    alertBar.id = 'orcaDiffMainAlert';
    alertBar.onclick = () => openOrcaDiffSmart();
    const anchor = document.getElementById('orcaDropBar') || document.querySelector('.bar');
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(alertBar, anchor.nextSibling);
  }
  if (nDiff + nNew + nMissing === 0) {
    alertBar.style.cssText = 'background:#052e16;border:1px solid #166534;color:#86efac;border-radius:8px;padding:6px 12px;margin:8px 0;font-size:12px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px';
    alertBar.innerHTML = `<span><b>OrcaSlicer:</b> ${_tr('In Sync')} (0 ${_tr('Differences')})</span><span style="text-decoration:underline">${_tr('Compare with OrcaSlicer (Diff)...')}</span>`;
  } else {
    alertBar.style.cssText = 'background:#451a03;border:1px solid #d97706;color:#fde68a;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:12.5px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px';
    const parts = [];
    if (nDiff) parts.push(`${nDiff} ${_tr('Differences')}`);
    if (nNew) parts.push(`${nNew} ${_tr('Only in Orca')}`);
    if (nMissing) parts.push(`${nMissing} ${_tr('Only on Printer')}`);
    alertBar.innerHTML = `<span><b>OrcaSlicer:</b> ${parts.join(' &middot; ')}</span><span style="text-decoration:underline;font-weight:600">${_tr('Compare with OrcaSlicer (Diff)...')}</span>`;
  }
}
async function applySelectedOrcaDiffs() {
  const toOrcaRows = ORCA_DIFF_ROWS.filter(r => r.selToOrca);
  if (toOrcaRows.length) {
    const outFiles = [];
    for (const r of toOrcaRows) {
      if (r.o && r.o.raw && Array.isArray(r.rowsDetail) && r.rowsDetail.some(d => d.staged === 'to_orca')) {
        const cfg = typeof r.o.raw === 'string' ? JSON.parse(String(r.o.raw).replace(/^\uFEFF/, '')) : (r.o.raw.cfg || r.o.raw);
        r.rowsDetail.forEach(d => {
          if (d.staged === 'to_orca') {
            const val = (d.rawK1c === '' || d.rawK1c === 'nil') ? 'nil' : String(d.rawK1c);
            cfg[d.key] = Array.isArray(cfg[d.key]) ? [val] : (typeof cfg[d.key] === 'string' ? val : [val]);
          }
        });
        const fn = r.o.name || r.o.fileName || (r.k && r.k.id ? `${r.o.brand} ${r.o.fullName} (${r.k.id}).json` : `${r.o.brand} ${r.o.fullName}.json`);
        outFiles.push({ filename: fn, content: JSON.stringify(cfg, null, 2) });
      } else if (r.k && r.k.id) {
        const exp = await (await fetch('api/export_orca_json?ids=' + encodeURIComponent(r.k.id))).json();
        if (exp.ok && Array.isArray(exp.files)) outFiles.push(...exp.files);
      }
    }
    if (outFiles.length) {
      if (typeof SETTINGS !== 'undefined' && SETTINGS.orca_sync_mode === 'network') {
        if (!(await confirmOrcaNetWrite(outFiles.length))) return;
        await fetch('api/orca_net_write', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({files: outFiles}) });
      } else {
        const a = document.createElement('a');
        a.href = 'api/download_bat';
        a.download = 'Get_Orca_Filaments.bat';
        a.click();
      }
    }
  }
  if (!ORCA_DIFF_ROWS.some(r => r.selToK1c || r.selected)) {
    document.getElementById('orcaDiffModal').classList.remove('open');
    if (typeof msg === 'function') msg('✓ ' + toOrcaRows.length + ' Profil(e) ins Netzlaufwerk geschrieben');
    if (typeof autoCheckOrcaNetworkDiff === 'function') autoCheckOrcaNetworkDiff();
    return;
  }
  const files = Array.from(document.querySelectorAll('.orcaDiffCb:checked')).map(cb => ORCA_DIFF_ROWS[Number(cb.dataset.idx)].o.raw);
  if (!files.length) return alert(_tr('Please select at least one profile.'));
  const r = await (await fetch('api/import_orca', {
    method: 'POST',
    body: JSON.stringify({ files, allow_cf: !!SETTINGS.allow_cf, allow_glow: !!SETTINGS.allow_glow, allow_soft: !!SETTINGS.allow_soft })
  })).json();
  if (!r.ok) return alert(r.error);
  document.getElementById('orcaDiffModal').classList.remove('open');
  msg(`OrcaSlicer Sync: ${r.added} ${_tr('added')}, ${r.updated} ${_tr('updated')}`);
  load();
}


function _computeOrcaDiffCounts(entries) {
  const allItems = (typeof ITEMS !== 'undefined' ? ITEMS : []);
  const k1Map = new Map();
  for (const it of allItems) {
    if (!it) continue;
    const obj = { id: it.id, custom: !!it.custom, brand: it.brand || '', name: it.name || '', nozzle: Number(it.nozzle_temp ?? 0), bed: Number(it.bed_temp ?? 0), flow: Number(it.max_vol ?? 0) };
    const k1 = `${obj.brand.toLowerCase()}|${obj.name.toLowerCase()}`;
    if (!k1Map.has(k1) || obj.custom) k1Map.set(k1, obj);
    const bLow = obj.brand.toLowerCase(), nLow = obj.name.toLowerCase();
    if (bLow && nLow.startsWith(bLow + ' ')) {
      const k2 = `${bLow}|${nLow.slice(bLow.length + 1).trim()}`;
      if (!k1Map.has(k2) || obj.custom) k1Map.set(k2, obj);
    }
  }
  let nDiff = 0, nNew = 0, nMissing = 0;
  for (const o of (entries || [])) {
    const key = `${String(o.brand||'').toLowerCase()}|${String(o.fullName||'').toLowerCase()}`;
    const k = k1Map.get(key);
    if (!k) {
      if (o.blocked || (String(o.brand||'').toLowerCase()==='generic' && ['bvoh','hips','pet','pva'].includes(String(o.fullName||'').toLowerCase()))) continue;
      nNew++;
    } else {
      k1Map.delete(key);
      if (Math.abs(o.noz - k.nozzle) >= 1 || Math.abs(o.bed - k.bed) >= 1 || Math.abs(o.flow - k.flow) >= 0.5) nDiff++;
    }
  }
  for (const k of k1Map.values()) { if (k.custom) nMissing++; }
  return { nDiff, nNew, nMissing };
}
async function checkOrcaDiffOnStartup() {
  if (!_orcaShouldRemember() || typeof ITEMS === 'undefined' || !ITEMS.length) return;
  let entries = null;
  const savedDh = await _idbOrcaHandle('get');
  if (savedDh) {
    try {
      if ((await savedDh.queryPermission({ mode: 'read' })) === 'granted') {
        const fs = [];
        await _walkDirHandle(savedDh, fs);
        if (fs.length) {
          const jsonFiles = fs.filter(f => f && f.name && f.name.toLowerCase().endsWith('.json') && !/_\d{14}\.json$/i.test(f.name) && !/^[0-9a-f]{8}-[0-9a-f]{4}-/i.test(f.name));
          entries = [];
          for (const f of jsonFiles) {
            try {
              const rel = String(f.webkitRelativePath || '').replace(/\\/g, '/').toLowerCase();
              if (rel.includes('/machine/') || rel.includes('/process/')) continue;
              const cfg = JSON.parse(await f.text());
              if (cfg.type && cfg.type !== 'filament') continue;
              const rawName = String(_orcaPick(cfg, 'name', f.name.replace(/\.json$/i, ''))).split('@')[0].trim();
              const inh = String(_orcaPick(cfg, 'inherits', '')).split('@')[0].trim();
              let mtype = String(_orcaPick(cfg, 'filament_type', '')).trim();
              const probe = `${mtype} ${rawName} ${inh}`;
              if (!mtype) mtype = ['PLA-CF','PETG-CF','PA-CF','ASA','ABS','PETG','TPU','PA','PC','PLA'].find(c => probe.toUpperCase().includes(c)) || 'PLA';
              let brand = String(_orcaPick(cfg, 'filament_vendor', '')).trim();
              if (!brand) brand = ['Creality','Sunlu','Jayo','Eryone','eSun','Bambu','Polymaker','Prusament','Anycubic','Elegoo'].find(k => `${rawName} ${inh}`.toLowerCase().includes(k.toLowerCase())) || 'Custom';
              let fullName = rawName || mtype;
              if (fullName.toLowerCase().startsWith(brand.toLowerCase() + ' ')) fullName = fullName.slice(brand.length + 1).trim();
              entries.push({ brand, fullName, mtype, noz: Number(_orcaPick(cfg, 'nozzle_temperature', 220))||220, bed: Number(_orcaPick(cfg, 'textured_plate_temp', _orcaPick(cfg, 'hot_plate_temp', 60)))||60, flow: Number(_orcaPick(cfg, 'filament_max_volumetric_speed', 15))||15, blocked: _checkCfsAllowed(probe) });
            } catch (e) {}
          }
        }
      }
    } catch (e) {}
  }
  if (!entries) {
    try {
      const snap = JSON.parse(localStorage.getItem('cfs_orca_diff_snap') || 'null');
      if (snap && Array.isArray(snap.entries) && snap.entries.length) entries = snap.entries;
    } catch (e) {}
  }
  if (!entries || !entries.length) return;
  const { nDiff, nNew, nMissing } = _computeOrcaDiffCounts(entries);
  const qSt = document.getElementById('orcaDiffQuickStatus');
  if (qSt) {
    if (nDiff + nNew + nMissing === 0) {
      qSt.innerHTML = '<span style="background:#052e16;border:1px solid #166534;color:#86efac;padding:6px 14px;border-radius:999px;font-size:14.5px;font-weight:700;border-width:1.5px;display:inline-flex;align-items:center;gap:6px">&#10003; OrcaSlicer: ' + _tr('In Sync') + ' (0 ' + _tr('Differences') + ')</span>';
    } else {
      const pList = [];
      if (nDiff) pList.push(nDiff + ' ' + _tr('Differences'));
      if (nNew) pList.push(nNew + ' ' + _tr('Only in Orca'));
      if (nMissing) pList.push(nMissing + ' ' + _tr('Only on Printer'));
      qSt.innerHTML = '<span style="background:#451a03;border:1px solid #d97706;color:#fde68a;padding:6px 14px;border-radius:999px;font-size:14.5px;font-weight:700;border-width:1.5px;display:inline-flex;align-items:center;gap:6px">&#9888; OrcaSlicer: ' + pList.join(' &middot; ') + '</span>';
    }
  }
  const _ex = document.getElementById('orcaDiffMainAlert'); if (_ex) _ex.remove(); return; let alertBar = document.getElementById('orcaDiffMainAlert');
  if (!alertBar) {
    alertBar = document.createElement('div');
    alertBar.id = 'orcaDiffMainAlert';
    alertBar.onclick = () => openOrcaDiffSmart();
    const anchor = document.getElementById('orcaDropBar') || document.querySelector('.bar');
    if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(alertBar, anchor.nextSibling);
  }
  if (nDiff + nNew + nMissing === 0) {
    alertBar.style.cssText = 'background:#052e16;border:1px solid #166534;color:#86efac;border-radius:8px;padding:6px 12px;margin:8px 0;font-size:12px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px';
    alertBar.innerHTML = `<span><b>OrcaSlicer:</b> ${_tr('In Sync')} (0 ${_tr('Differences')})</span><span style="text-decoration:underline">${_tr('Compare with OrcaSlicer (Diff)...')}</span>`;
    return;
  }
  alertBar.style.cssText = 'background:#451a03;border:1px solid #d97706;color:#fde68a;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:12.5px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:8px';
  const parts = [];
  if (nDiff) parts.push(`${nDiff} ${_tr('Differences')}`);
  if (nNew) parts.push(`${nNew} ${_tr('Only in Orca')}`);
  if (nMissing) parts.push(`${nMissing} ${_tr('Only on Printer')}`);
  alertBar.innerHTML = `<span><b>OrcaSlicer:</b> ${parts.join(' &middot; ')}</span><span style="text-decoration:underline;font-weight:600">${_tr('Compare with OrcaSlicer (Diff)...')}</span>`;
}
setTimeout(checkOrcaDiffOnStartup, 1400);

if (typeof load === 'function') { const _origLoad = load; load = async function(){ await _origLoad.apply(this, arguments); setTimeout(checkOrcaDiffOnStartup, 200); }; }


(function _bootOrcaNetAutoDiff() {
  let tries = 0;
  const iv = setInterval(() => {
    tries++;
    if (typeof SETTINGS !== 'undefined' && Array.isArray(typeof ITEMS !== 'undefined' ? ITEMS : null) && ITEMS.length > 0 && document.getElementById('orcaDiffQuickStatus')) {
      clearInterval(iv);
      if (SETTINGS.orca_sync_mode === 'network' && typeof autoCheckOrcaNetworkDiff === 'function') {
        autoCheckOrcaNetworkDiff();
      }
    } else if (tries > 50) {
      clearInterval(iv);
    }
  }, 200);
})();
