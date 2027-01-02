
def _resolve_item_color(pid, b=None, orca=None):
    b = b or {}
    orca = orca or {}
    for src in (b, orca):
        for k in ("color", "colour", "color_hex", "filament_colour", "default_filament_colour"):
            v = src.get(k)
            if isinstance(v, list) and v:
                v = v[0]
            if v and str(v).strip():
                return str(v).strip()
    return ""

import re
import threading

import json, os, sqlite3, re as _re, urllib.request as _ureq, time

_GATE_STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cfs_gate_state.json")
_GATE_MODES = ("always", "mismatch", "off")

def _load_gate_mode():
    # "always": open Map & Print before every print; "mismatch": only when the
    # loaded CFS-C filaments do not match the G-code; "off": never.
    try:
        with open(_GATE_STATE_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
        if st.get("mode") in _GATE_MODES:
            return st["mode"]
        return "always" if st.get("enabled", False) else "mismatch"
    except Exception:
        return "mismatch"

def _save_gate_mode(mode):
    try:
        os.makedirs(os.path.dirname(_GATE_STATE_FILE), exist_ok=True)
        with open(_GATE_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "enabled": mode == "always"}, f)
    except Exception:
        pass

_PENDING_ORCA_PRINT = {"filename": "", "mode": _load_gate_mode()}
_PENDING_ORCA_PRINT["enabled"] = _PENDING_ORCA_PRINT["mode"] == "always"
_PENDING_UPLOAD_CMDS = {}


def _cfs_color_to_hex(val):
    if isinstance(val, int):
        return f"{val & 0xFFFFFF:06X}"
    s = str(val or "").strip().lstrip("#").upper()
    if s.isdigit():
        return f"{int(s) & 0xFFFFFF:06X}"
    s = _re.sub(r"[^0-9A-F]", "", s)
    return s[-6:] if len(s) >= 6 else ""

def _cfs_match_and_cmds(gcode_bytes):
    try:
        head = (gcode_bytes[:131072] + b"\n" + gcode_bytes[-262144:]).decode("utf-8", errors="ignore")
        types, colors, used_mm, used_g, fil_hdr = [], [], [], [], []
        for line in head.splitlines():
            if line.startswith("; filament_type ="):
                types = [t.strip().upper().replace("-", "") for t in line.split("=", 1)[1].split(";")]
            elif line.startswith("; filament_colour =") or line.startswith("; extruder_colour ="):
                if not colors:
                    colors = [_cfs_color_to_hex(c) for c in line.split("=", 1)[1].split(";")]
            elif line.startswith("; filament_used_mm ="):
                used_mm = [float(x.strip() or 0) for x in line.split("=", 1)[1].split(";")]
            elif line.startswith("; filament_used_g ="):
                used_g = [float(x.strip() or 0) for x in line.split("=", 1)[1].split(";")]
            elif line.startswith("; filament:"):
                fil_hdr = [int(x.strip()) - 1 for x in _re.split(r"[;,\s]+", line.split(":", 1)[1].strip()) if x.strip().isdigit() and int(x.strip()) > 0]
        used = [i for i, mm in enumerate(used_mm) if mm > 0.01]
        if not used and fil_hdr:
            for n in fil_hdr:
                if n not in used:
                    used.append(n)
        if not used:
            used = sorted({int(m.group(1)) for m in _re.finditer(r"(?m)^T([0-9]+)\b", head)})
        if not used:
            used = [0]
        def _base_mat(m):
            u = _re.sub(r"[^A-Z0-9]", "", str(m or "").upper())
            for pr in ("PLACF", "PETGCF", "PACF", "PLA", "PETG", "ABS", "ASA", "TPU"):
                if u.startswith(pr) or pr in u:
                    return pr
            return u
        def _rgb(h):
            h = _cfs_color_to_hex(h)
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)) if len(h) == 6 else None
        def _cmatch(c1, c2):
            a, b = _rgb(c1), _rgb(c2)
            if not a or not b:
                return True
            dist = ((a[0] - b[0])**2 + (a[1] - b[1])**2 + (a[2] - b[2])**2) ** 0.5
            if dist <= 115:
                return True
            def _dom(rgb):
                mx = max(rgb)
                s = sorted(rgb)
                return rgb.index(mx) if (mx - s[1]) >= 55 else -1
            da, db = _dom(a), _dom(b)
            return (da != -1 and da == db)
        reqs = []
        for t in used:
            m = types[t].strip() if t < len(types) and types[t].strip() else (types[0].strip() if types else "")
            c = colors[t] if t < len(colors) else (colors[0] if colors else "")
            g_req = used_g[t] if t < len(used_g) else ((used_mm[t] * 0.00298) if t < len(used_mm) else 0.0)
            if m:
                reqs.append((t, _base_mat(m), c, float(g_req or 0.0)))
        if not reqs:
            return True, [], []
        raw_boxes = _k1c_get_box_info()
        if not raw_boxes:
            return False, [], []
        sm_rem = {}
        try:
            if load_settings().get("spoolman_host"):
                for _s in get_spoolman_slots_state().get("slots", []):
                    if isinstance(_s.get("remaining_weight"), (int, float)):
                        sm_rem[_s.get("slot")] = float(_s["remaining_weight"])
        except Exception:
            sm_rem = {}
        id_to_type = {}
        try:
            for _it in load_db().get("result", {}).get("list", []):
                _b = _it.get("base", {})
                _pid = str(_b.get("id", "")).strip()
                _mt = str(_b.get("meterialType", "")).strip()
                if _pid and _mt:
                    id_to_type[_pid] = _mt
                    id_to_type[_pid.zfill(6)] = _mt
        except Exception:
            pass
        avail = []
        for bid in sorted(raw_boxes.keys()):
            bdata = raw_boxes.get(bid)
            if not isinstance(bdata, dict):
                continue
            bnum = int(bid.lstrip("T") or "1")
            for idx, sl in enumerate(bdata.get("list", [])):
                if sl.get("enable") == 1:
                    raw_t = str(sl.get("type", "")).strip() or id_to_type.get(str(sl.get("material_id", "")).strip(), "")
                    if not raw_t:
                        continue
                    sid = f"{bnum}{chr(65 + idx)}"
                    tn = (bnum - 1) * 4 + idx
                    avail.append([_base_mat(raw_t), _cfs_color_to_hex(sl.get("color", "")), sm_rem.get(sid), tn])
        pool = [list(x) for x in avail]
        cmds = []
        ws_upds = []
        for rt, rm, rc, rg in reqs:
            hit = next((i for i, (am, ac, arem, atn) in enumerate(pool) if am == rm and _cmatch(rc, ac) and (arem is None or rg <= 0 or arem >= rg + 5.0)), None)
            if hit is not None:
                tn_val = pool[hit][3]
                cmds.append(f"BOX_MODIFY_TN T{(rt // 4) + 1}{chr(65 + (rt % 4))}=T{(tn_val // 4) + 1}{chr(65 + (tn_val % 4))}")
                c_int = int(str(rc).lstrip("#")[:6], 16) if str(rc).lstrip("#") else 0
                ws_upds.append({"boxId": (tn_val // 4) + 1, "materialId": tn_val % 4, "type": rm, "color": c_int, "name": f"Generic {rm}", "vendor": "Generic"})
                if pool[hit][2] is not None and rg > 0:
                    pool[hit][2] -= rg
                continue
            same_idx = next((i for i, (am, ac, arem, atn) in enumerate(avail) if am == rm and _cmatch(rc, ac) and (arem is None or rg <= 0 or arem >= rg + 5.0)), None)
            if same_idx is not None:
                tn_val = avail[same_idx][3]
                cmds.append(f"BOX_MODIFY_TN T{(rt // 4) + 1}{chr(65 + (rt % 4))}=T{(tn_val // 4) + 1}{chr(65 + (tn_val % 4))}")
                c_int = int(str(rc).lstrip("#")[:6], 16) if str(rc).lstrip("#") else 0
                ws_upds.append({"boxId": (tn_val // 4) + 1, "materialId": tn_val % 4, "type": rm, "color": c_int, "name": f"Generic {rm}", "vendor": "Generic"})
                if avail[same_idx][2] is not None and rg > 0:
                    avail[same_idx][2] -= rg
                continue
            # Kein CFS-C Treffer -> bei 1-farbigem Druck gegen externen Spulenhalter (FLY-LLL Plus) pruefen
            if len(reqs) == 1:
                try:
                    ext = _load_ext_spool()
                    ext_t = _base_mat(ext.get("type", ""))
                    ext_c = _cfs_color_to_hex(ext.get("color", ""))
                    ext_rem = float(ext.get("rem_g") or 0.0)
                    _sid_fb = int(ext.get("spool_id") or ext.get("prev_spool_id") or 0)
                    if not ext_t and _sid_fb > 0:
                        try:
                            for _sp in _fetch_enriched_spools(load_settings()):
                                if int(_sp.get("id") or 0) == _sid_fb:
                                    _fil = _sp.get("filament") or {}
                                    ext_t = _base_mat(_fil.get("material") or _fil.get("name") or "")
                                    ext_c = _cfs_color_to_hex(_fil.get("color_hex") or "")
                                    ext_rem = float(_sp.get("remaining_weight") or 0.0)
                                    break
                        except Exception:
                            pass
                    esp_present = False
                    esp_host = get_ext_rfid_host()
                    try:
                        import urllib.request as _ur, json as _js
                        with _ur.urlopen(f"http://{esp_host}/lll/status", timeout=1.0) as _r:
                            esp_present = bool(_js.loads(_r.read().decode("utf-8", "ignore")).get("present"))
                    except Exception:
                        esp_present = bool(ext.get("prev_spool_id") or ext_rem > 0)
                    if (esp_present or bool(ext.get("spool_id") or ext.get("prev_spool_id") or ext_rem > 0)) and ext_t and ext_t == rm and _cmatch(rc, ext_c) and (ext_rem <= 0 or rg <= 0 or ext_rem >= rg + 2.0):
                        return True, ["SET_GCODE_VARIABLE MACRO=_CFS_EXT_PRINT VARIABLE=active VALUE=1"], []
                except Exception:
                    pass
            return False, [], []
        return True, cmds, ws_upds
    except Exception:
        return True, [], []

def _cfs_delayed_sd_start(fn_path, cmds):
    import threading, time
    def _worker():
        time.sleep(1.2)
        use_cfs = " USECFS=1" if any(str(c).startswith("BOX_MODIFY_TN") for c in (cmds or [])) else ""
        all_cmds = list(cmds or []) + [f'SDCARD_PRINT_FILE FILENAME="{fn_path}"{use_cfs}']
        _cfs_apply_cmds_to_klipper(all_cmds)
    threading.Thread(target=_worker, daemon=True).start()

def _cfs_rewrite_tn_in_gcode(raw_bytes, cmds):
    if not cmds:
        return raw_bytes
    mp = {}
    for c in cmds:
        parts = c.strip().split()
        if len(parts) == 2 and parts[0] == "BOX_MODIFY_TN" and "=" in parts[1]:
            k, v = parts[1].split("=", 1)
            mp[k.upper()] = v.upper()
    if not mp:
        return raw_bytes
    head = raw_bytes[:65536].decode("utf-8", errors="latin1")
    lines = head.splitlines(True)
    changed = False
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("BOX_MODIFY_TN "):
            toks = s.split()
            new_toks = [toks[0]]
            for tok in toks[1:]:
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    ku = k.upper()
                    if ku in mp:
                        new_toks.append(f"{ku}={mp[ku]}")
                        changed = True
                    else:
                        new_toks.append(tok)
                else:
                    new_toks.append(tok)
            if changed:
                eol = "\r\n" if ln.endswith("\r\n") else "\n"
                lines[idx] = " ".join(new_toks) + eol
                break
    if not changed:
        return raw_bytes
    return "".join(lines).encode("utf-8", errors="latin1") + raw_bytes[65536:]

def _cfs_notify_box_ws(slot_updates):
    if not slot_updates:
        return
    try:
        import websocket
        ws = websocket.create_connection("ws://localhost:9999", timeout=3.0)
        for upd in slot_updates:
            payload = {"method": "set", "params": {"setMaterialInfo": upd}}
            ws.send(json.dumps(payload))
        ws.close()
    except Exception:
        pass

def _cfs_wait_meta_and_start(fn_path, cmds, slot_updates=None):
    import threading, time, urllib.parse
    def _worker():
        enc = urllib.parse.quote(fn_path)
        for _ in range(45):
            try:
                r = _ureq.urlopen(f"http://{K1C_IP}:{K1C_MR_PORT}/server/files/metadata?filename=" + enc, timeout=2.0)
                if r.status == 200:
                    break
            except Exception:
                pass
            time.sleep(0.5)
        time.sleep(0.4)
        use_cfs = " USECFS=1" if cmds else ""
        all_cmds = list(cmds or []) + [f'SDCARD_PRINT_FILE FILENAME="{fn_path}"{use_cfs}']
        _cfs_apply_cmds_to_klipper(all_cmds)
    threading.Thread(target=_worker, daemon=True).start()

def _cfs_apply_cmds_to_klipper(cmds):
    if not cmds:
        return
    try:
        script = "\n".join(cmds)
        req = _ureq.Request(
            f"http://{K1C_IP}:{K1C_MR_PORT}/printer/gcode/script",
            data=json.dumps({"script": script}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        _ureq.urlopen(req, timeout=30.0).read()
    except Exception:
        pass

def _cfs_has_matching_materials(gcode_bytes):
    return bool(_cfs_match_and_cmds(gcode_bytes)[0])
def _sanitize_obj_ascii(raw_name):
    import unicodedata
    s = raw_name.strip().strip('"').strip("'")
    for k, v in (("ä","ae"),("ö","oe"),("ü","ue"),("Ä","Ae"),("Ö","Oe"),("Ü","Ue"),("ß","ss")):
        s = s.replace(k, v)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = _re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")
    return s or "object"

_EXCL_PAT = _re.compile(r'^((?:EXCLUDE_OBJECT(?:_DEFINE|_START|_END)?)\b[^\r\n]*?\bNAME=)("[^"]*"|\S+)')

def _sanitize_gcode_file(src_path, dst_path):
    changed = False
    try:
        with open(src_path, "rb") as fin, open(dst_path, "wb") as fout:
            for raw_line in fin:
                if raw_line.startswith(b"EXCLUDE_OBJECT"):
                    line = raw_line.decode("utf-8", errors="replace")
                    new_line = _EXCL_PAT.sub(lambda m: m.group(1) + _sanitize_obj_ascii(m.group(2)), line)
                    if new_line != line:
                        changed = True
                        fout.write(new_line.encode("utf-8"))
                        continue
                fout.write(raw_line)
    except Exception:
        pass
    return changed

def _start_gcode_ascii_watcher():
    import threading, time, gc
    def _loop():
        seen = {}
        gdir = "/usr/data/printer_data/gcodes"
        while True:
            try:
                if os.path.isdir(gdir):
                    for fn in os.listdir(gdir):
                        if not fn.lower().endswith((".gcode", ".gco", ".g")) or fn.endswith(".tmp_ascii"):
                            continue
                        fp = os.path.join(gdir, fn)
                        try:
                            st = os.stat(fp)
                        except Exception:
                            continue
                        sig = (st.st_mtime_ns, st.st_size)
                        if seen.get(fp) == sig:
                            continue
                        tmp = fp + ".tmp_ascii"
                        if _sanitize_gcode_file(fp, tmp):
                            os.replace(tmp, fp)
                            st = os.stat(fp)
                            sig = (st.st_mtime_ns, st.st_size)
                        elif os.path.exists(tmp):
                            os.remove(tmp)
                        seen[fp] = sig
                        gc.collect()
            except Exception:
                pass
            time.sleep(2.0)
    t = threading.Thread(target=_loop, daemon=True)
    t.start()

def _forward_upload_no_autoprint(handler, target_path="/server/files/upload"):
    import gc, tempfile, http.client
    from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
    ctype = handler.headers.get("Content-Type", "")
    clen = int(handler.headers.get("Content-Length", "0") or "0")
    sp = urlsplit(handler.path or target_path)
    qs = parse_qs(sp.query, keep_blank_values=True)
    q_print = any(v.strip().lower() in ("true", "1", "yes") for v in qs.get("print", []))
    want_print = q_print
    uploaded_name = ""
    should_intercept = _PENDING_ORCA_PRINT.get("enabled", True)

    tmp_in = tempfile.NamedTemporaryFile(dir=WEB_ROOT, prefix=".cfs_up_in_", delete=False)
    tmp_out = tempfile.NamedTemporaryFile(dir=WEB_ROOT, prefix=".cfs_up_out_", delete=False)
    in_path, out_path = tmp_in.name, tmp_out.name
    tmp_out.close()
    try:
        rem = clen
        while rem > 0:
            chunk = handler.rfile.read(min(65536, rem))
            if not chunk:
                break
            tmp_in.write(chunk)
            rem -= len(chunk)
        tmp_in.close()

        m = _re.search(r'boundary=([^;]+)', ctype)
        if m:
            boundary = m.group(1).strip().strip('"').encode("utf-8")
            delim = b"--" + boundary
            with open(in_path, "rb") as fin:
                raw_all = fin.read()
            parts = raw_all.split(delim)
            del raw_all
            gc.collect()

            for part in parts:
                if b"\r\n\r\n" not in part:
                    continue
                hdr_raw, val = part.split(b"\r\n\r\n", 1)
                hdr_str = hdr_raw.decode("utf-8", errors="ignore")
                fn_m = _re.search(r'filename="([^"]+)"', hdr_str)
                if fn_m:
                    uploaded_name = fn_m.group(1)
                    raw_val = val[:-2] if val.endswith(b"\r\n") else val
                    head_tail = raw_val[:131072] + b"\n" + raw_val[-262144:]
                    _m_ok, _m_cmds, _m_ws = _cfs_match_and_cmds(head_tail)
                    _PENDING_UPLOAD_CMDS[os.path.basename(uploaded_name)] = (bool(_m_ok), list(_m_cmds or []))
                    should_intercept = _PENDING_ORCA_PRINT.get("enabled", True) or (not _m_ok)
                if 'name="print"' in hdr_str:
                    if val.rstrip(b"\r\n").strip(b' "\'').lower() in (b"true", b"1", b"yes"):
                        want_print = True

            with open(out_path, "wb") as fout:
                for idx, part in enumerate(parts):
                    if idx > 0:
                        fout.write(delim)
                    if b"\r\n\r\n" not in part:
                        fout.write(part)
                        continue
                    hdr_raw, val = part.split(b"\r\n\r\n", 1)
                    hdr_str = hdr_raw.decode("utf-8", errors="ignore")
                    if 'filename="' in hdr_str and _m_ok and _m_cmds:
                        val = _cfs_rewrite_tn_in_gcode(val, _m_cmds)
                    if 'name="print"' in hdr_str and (want_print or q_print):
                        fout.write(hdr_raw + b"\r\n\r\nfalse\r\n")
                    elif _re.search(r'filename="([^"]+)"', hdr_str) and uploaded_name.lower().endswith((".gcode", ".gco", ".g")):
                        fout.write(hdr_raw + b"\r\n\r\n")
                        has_crlf = val.endswith(b"\r\n")
                        raw_val = val[:-2] if has_crlf else val
                        # Nur Kopf- und Fussbereich (je 256 KB) auf Nicht-ASCII bereinigen statt 40+ MB umzukopieren
                        if len(raw_val) <= 524288:
                            clean_val = raw_val.decode("utf-8", errors="ignore").encode("ascii", errors="ignore")
                            fout.write(clean_val)
                        else:
                            head_b = raw_val[:262144].decode("utf-8", errors="ignore").encode("ascii", errors="ignore")
                            tail_b = raw_val[-262144:].decode("utf-8", errors="ignore").encode("ascii", errors="ignore")
                            fout.write(head_b)
                            fout.write(memoryview(raw_val)[262144:-262144])
                            fout.write(tail_b)
                        del raw_val, val
                        if has_crlf:
                            fout.write(b"\r\n")
                    else:
                        fout.write(part)
            del parts
            gc.collect()
        else:
            os.replace(in_path, out_path)

        if q_print:
            qs["print"] = ["false"]
        fwd_path = urlunsplit(("", "", sp.path or target_path, urlencode(qs, doseq=True), ""))
        out_sz = os.path.getsize(out_path)
        conn = http.client.HTTPConnection(K1C_IP, K1C_MR_PORT, timeout=300)
        headers = {"Content-Length": str(out_sz)}
        if ctype:
            headers["Content-Type"] = ctype
        with open(out_path, "rb") as f_out:
            conn.request("POST", fwd_path, body=f_out, headers=headers)
        resp = conn.getresponse()
        st, rbody, rct = resp.status, resp.read(), resp.getheader("Content-Type", "application/json")
        conn.close()
        conn.close()
        if st in (200, 201) and (want_print or q_print) and not should_intercept and uploaded_name:
            try:
                _rj = json.loads(rbody.decode("utf-8", errors="ignore"))
                _fn_base = (_rj.get("item", {}).get("path") or _rj.get("files", {}).get("local", {}).get("path") or os.path.basename(uploaded_name))
                _cfs_wait_meta_and_start(_fn_base, _m_cmds)
            except Exception:
                pass

        if want_print and should_intercept and st in (200, 201):
            try:
                rj = json.loads(rbody.decode("utf-8", errors="ignore"))
                fn = rj.get("item", {}).get("path") or uploaded_name
            except Exception:
                fn = uploaded_name
            if fn:
                _PENDING_ORCA_PRINT["filename"] = fn
                _q = chr(34)
                _fn_esc = fn.replace(_q, chr(92) + _q)
                _cfs_apply_cmds_to_klipper([
                    "SET_GCODE_VARIABLE MACRO=_CFS_MAP_STATE VARIABLE=awaiting VALUE=1",
                    "SET_GCODE_VARIABLE MACRO=_CFS_MAP_STATE VARIABLE=filename VALUE='" + _q + _fn_esc + _q + "'",
                    "SET_GCODE_VARIABLE MACRO=_CFS_MAP_STATE VARIABLE=rawparams VALUE='" + _q + "FILENAME=" + chr(92) + _q + _fn_esc + chr(92) + _q + _q + "'"
                ])
        handler.send_response(st)
        handler.send_header("Content-Type", rct)
        handler.send_header("Content-Length", str(len(rbody)))
        handler.end_headers()
        handler.wfile.write(rbody)
    finally:
        for tf in (in_path, out_path):
            if os.path.exists(tf):
                try: os.remove(tf)
                except Exception: pass
        gc.collect()

#!/usr/bin/env python3
import copy, json, os, shutil, tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from orca_defaults import ORCA_FIELD_SPECS, ORCA_TYPE_TEMPLATES, get_orca_defaults_for_type, normalize_orca_settings
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "material_database.json")
ORCA_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orca_profiles.json")
def load_orca_db():
    try:
        return json.load(open(ORCA_DB_PATH, "r", encoding="utf-8")) if os.path.exists(ORCA_DB_PATH) else {}
    except Exception:
        return {}
ORCA_BAK_PATH = ORCA_DB_PATH + ".bak"
def save_orca_db(odb):
    if os.path.exists(ORCA_DB_PATH):
        shutil.copy2(ORCA_DB_PATH, ORCA_BAK_PATH)
    tmp = ORCA_DB_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(odb, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ORCA_DB_PATH)
BACKUP_PATH = DB_PATH + ".bak"
WEB_ROOT = os.path.dirname(os.path.abspath(__file__))
def _load_printer_cfg():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "printer.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"printer_ip": "192.168.178.58", "moonraker_port": 7126, "bridge_port": 8089}
_PCFG = _load_printer_cfg()
K1C_IP = str(_PCFG.get("printer_ip") or "192.168.178.58").strip()
K1C_MR_PORT = int(_PCFG.get("moonraker_port") or 7126)
K1C_BRIDGE_URL = f"http://{K1C_IP}:{int(_PCFG.get('bridge_port') or 8089)}"
def _k1c_get_box_info():
    try:
        with _ureq.urlopen(K1C_BRIDGE_URL + "/box_info", timeout=2.0) as r:
            d = json.loads(r.read().decode("utf-8"))
            return d.get("box_info") or {}
    except Exception:
        return {}

PORT = 8088

PRESET_PACK_7 = [
    ("04301", "Sunlu",  "HighSpeed PLA",        "PLA",  "215", "220", "55",  "20",   1.24, 50, 6),
    ("05301", "Sunlu",  "HighSpeed Matte PETG", "PETG", "245", "245", "75",  "14",   1.23, 65, 6),
    ("05302", "Sunlu",  "PETG",                 "PETG", "245", "245", "75",  "10.5", 1.23, 65, 6),
    ("07301", "Sunlu",  "High Speed ABS",       "ABS",  "265", "265", "100", "18",   1.08, 80, 6),
    ("05601", "Jayo",   "HighSpeed Matte PETG", "PETG", "245", "245", "75",  "14",   1.23, 65, 6),
    ("07401", "Eryone", "HyperSpeed ABS",         "ABS",  "265", "265", "100", "18",   1.08, 80, 6),
    ("07501", "eSun",   "ABS+",                 "ABS",  "260", "260", "100", "15",   1.08, 80, 6),
]

CUSTOM_TYPE_RANGES = {
    "PLA": (4301, 4999),
    "PLA+": (4301, 4999),
    "PLA-CF": (2501, 2999),
    "ABS": (7301, 7999),
    "ABS+": (7301, 7999),
    "PETG": (5301, 5999),
    "PETG-CF": (6501, 6999),
    "TPU": (10501, 10999),
    "PA": (11501, 11999),
    "PA-CF": (12501, 12999),
    "ASA": (19501, 19999),
}

def _is_custom_id(pid):
    s = str(pid or "").strip()
    if not s.isdigit():
        return False
    n = int(s)
    if n >= 90000:
        return True
    if n in (4301, 4302, 5301, 5302, 5601, 7301, 7401, 7501):
        return True
    for lo, hi in CUSTOM_TYPE_RANGES.values():
        if lo <= n <= hi:
            return True
    return (3501 <= n <= 3999) or (6501 <= n <= 6999) or (89501 <= n <= 89999)

def _normalize_base_mtype(mtype):
    t = str(mtype or "PLA").strip()
    u = t.upper()
    for pfx in ("PLA-CF", "PLA-GF", "PETG-CF", "PETG-GF", "ABS-CF", "ABS-GF", "ASA-CF", "ASA-GF", "PA-CF", "PA6-CF", "PA12-CF", "PA-GF", "PC-CF", "PET-CF", "PP-CF", "PP-GF"):
        if u.startswith(pfx):
            return pfx
    if u.startswith("PLA"): return "PLA"
    if u.startswith("PETG") or u == "PCTG": return "PETG"
    if u.startswith("ABS"): return "ABS"
    if u.startswith("ASA"): return "ASA"
    if u.startswith("TPU") or u == "TPE": return "TPU"
    if u.startswith("PA"): return "PA"
    if u.startswith("PC"): return "PC"
    if u.startswith("PET"): return "PET"
    return t

def _next_custom_id(mtype, items):
    t = str(mtype or "PLA").strip().upper()
    lo, hi = CUSTOM_TYPE_RANGES.get(t, (89501, 89999))
    used = {int(str(i["base"]["id"])) for i in items if str(i.get("base", {}).get("id", "")).isdigit()}
    for cand in range(lo, hi + 1):
        if cand not in used:
            return f"{cand:05d}"
    return f"{lo:05d}"



def ensure_backup():
    if os.path.exists(DB_PATH) and not os.path.exists(BACKUP_PATH):
        shutil.copy2(DB_PATH, BACKUP_PATH)


import glob
APP_DB_PATHS = glob.glob("/usr/apps/etc/gui/resource/box/*CFS-C/material_database.json")
SQL_DBS = ["/usr/data/printer_data/database/nexusp-sql.db", "/usr/data/printer_data/database/moonraker-sql.db"]

def _cfs_item_allowed(b, st_cfg):
    if b.get("cfs_allowed") is False:
        return False
    chk = f"{b.get('brand','')} {b.get('name','')} {b.get('meterialType','')}".upper()
    if (not st_cfg.get("allow_cf")) and re.search(r'-(CF|GF)\b|CARBON|GLASS', chk):
        return False
    if (not st_cfg.get("allow_glow")) and ("GLOW" in chk):
        return False
    if (not st_cfg.get("allow_soft")) and re.search(r'\b(TPU|TPE)\b', chk):
        return False
    return True

_K1C_KV_KEYS = {
    "nozzle_temperature", "nozzle_temperature_initial_layer",
    "hot_plate_temp", "hot_plate_temp_initial_layer",
    "cool_plate_temp", "cool_plate_temp_initial_layer",
    "eng_plate_temp", "eng_plate_temp_initial_layer",
    "textured_plate_temp", "textured_plate_temp_initial_layer",
    "filament_flow_ratio", "pressure_advance",
    "filament_density", "filament_diameter", "filament_cost",
    "fan_min_speed", "fan_max_speed", "overhang_fan_speed",
    "close_fan_the_first_x_layers", "slow_down_layer_time",
    "filament_max_volumetric_speed", "filament_retraction_length",
    "filament_retraction_speed", "filament_z_hop"
}

def _slim_k1c_db(db_obj, item_list):
    slim_items = []
    for it in item_list:
        kv = it.get("kvParam") or {}
        slim_kv = {k: v for k, v in kv.items() if k in _K1C_KV_KEYS}
        slim_items.append({"base": it.get("base", {}), "kvParam": slim_kv})
    out = dict(db_obj)
    if isinstance(out.get("result"), dict):
        out["result"] = dict(out["result"], list=slim_items)
    return out

def sync_all_targets(data):
    import sqlite3
    st_cfg = load_settings()
    all_list = data.get("result", {}).get("list", [])
    cfs_list = [it for it in all_list if _cfs_item_allowed(it.get("base", {}), st_cfg)]
    k1c_full_db = _slim_k1c_db(data, all_list)
    cfs_payload = _slim_k1c_db(data, cfs_list)
    raw_cfs_bytes = json.dumps(cfs_payload, separators=(",", ":")).encode("utf-8")
    if len(raw_cfs_bytes) > 512 * 1024:
        raise ValueError(f"cfs_payload zu groß ({len(raw_cfs_bytes) // 1024} KB > 240 KB Limit für nexusp)")

    def _push_k1c(payload_obj):
        if _is_printer_busy():
            return
        try:
            body = raw_cfs_bytes if payload_obj is cfs_payload else json.dumps(payload_obj, separators=(",", ":")).encode("utf-8")
            if len(body) > 512 * 1024:
                return
            req = _ureq.Request(K1C_BRIDGE_URL + "/sync_targets", data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            _ureq.urlopen(req, timeout=8.0)
        except Exception:
            pass
    for ap in APP_DB_PATHS:
        if os.path.exists(ap):
            if not os.path.exists(ap + ".bak"):
                shutil.copy2(ap, ap + ".bak")
            with open(ap, "w", encoding="utf-8") as af:
                json.dump(cfs_payload, af, ensure_ascii=False, indent=2)
    brand_opts = {}
    mat_ids = {}
    brands = []
    for item in cfs_list:
        b, kv = item.get("base", {}), item.get("kvParam", {})
        pid, brand, name, mtype = str(b.get("id", "")), b.get("brand", ""), b.get("name", ""), b.get("meterialType", "")
        if not pid or not brand or not name or not mtype:
            continue
        info = {"id": pid, "min_temp": int(b.get("minTemp", 190)), "max_temp": int(b.get("maxTemp", 260)), "pa": float(kv.get("pressure_advance", 0.04) or 0.04), "nozzle_temp": int(float(kv.get("nozzle_temperature", 220)))}
        mat_ids[pid] = dict(info, brand=brand, type=mtype, name=name)
        pid6 = pid.zfill(6)
        if pid6 != pid:
            mat_ids[pid6] = dict(info, id=pid6, brand=brand, type=mtype, name=name)
        if brand not in brand_opts:
            brand_opts[brand] = {"options": ""}
            brands.append(brand)
        if mtype not in brand_opts[brand]:
            brand_opts[brand][mtype] = {"options": ""}
            brand_opts[brand]["options"] += mtype + "\n"
        brand_opts[brand][mtype][name] = info
        brand_opts[brand][mtype]["options"] += name + "\n"
    brand_opts["options"] = "\n".join(brands) + ("\n" if brands else "")
    _push_k1c({"full_db": k1c_full_db})
    _push_k1c({"cfs_payload": cfs_payload})
    _push_k1c({"brand_opts": brand_opts, "mat_ids": mat_ids})
    for sdb in SQL_DBS:
        if os.path.exists(sdb):
            con = sqlite3.connect(sdb)
            cur = con.cursor()
            if cur.execute("SELECT 1 FROM namespace_store WHERE namespace='color_box' LIMIT 1").fetchone():
                cur.execute("INSERT OR REPLACE INTO namespace_store (namespace, key, value) VALUES ('color_box', 'brand_options', ?)", (json.dumps(brand_opts, separators=(",", ":")),))
                cur.execute("INSERT OR REPLACE INTO namespace_store (namespace, key, value) VALUES ('color_box', 'material_ids', ?)", (json.dumps(mat_ids, separators=(",", ":")),))
                con.commit()
            con.close()

SETTINGS_PATH = os.path.join(WEB_ROOT, "settings.json")
DEFAULT_SETTINGS = {"allow_cf": False, "allow_edit_stock": False, "spoolman_host": "", "spoolman_port": 7912, "spoolman_mode": "manual", "show_fluidd_card": True}

def _sm_url(cfg, b=None):
    b = b or {}
    h = str(b.get("spoolman_host", cfg.get("spoolman_host", "")) or "").strip().replace("http://","").replace("https://","").split("/")[0].strip()
    pt = str(b.get("spoolman_port", cfg.get("spoolman_port", 7912)) or "7912").strip()
    if ":" in h: h, pt = h.rsplit(":", 1)
    if not h: raise ValueError("Spoolman Host/IP not set in Settings")
    return f"http://{h}:{pt}/api/v1"

def _sm_req(u, path, method="GET", body=None):
    import urllib.request
    d = json.dumps(body).encode("utf-8") if body is not None else None
    r = _ureq.Request(u + path, data=d, method=method)
    if d is not None: r.add_header("Content-Type", "application/json")
    with _ureq.urlopen(r, timeout=8) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else {}


def _detect_sm_variant(name, chex):
    nm = str(name or "").lower()
    h = str(chex or "").strip().lstrip("#").upper()
    if any(k in nm for k in ("transparent", "clear", "natur")):
        return "#E2E8F080"
    if len(h) == 8 and int(h[6:8], 16) < 245:
        return "#E2E8F080"
    if any(k in nm for k in ("-cf", "-gf", "carbon", "glass")):
        return "#334155"
    if "glow" in nm:
        return "#86EFAC"
    if any(k in nm for k in ("silk", "glossy")):
        return "#FDE68A"
    if "matte" in nm:
        return "#64748B"
    if any(k in nm for k in ("white", "weiß", "weiss")):
        return "#FFFFFF"
    if len(h) >= 6:
        try:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            if r >= 235 and g >= 235 and b >= 235:
                return "#FFFFFF"
        except Exception:
            pass
    return ""

def _find_existing_db_id(db_list, brand, name, cmt, desired_variant=""):
    import re
    odb = load_orca_db()
    existing_ids = {str(i.get("base", {}).get("id", "")).strip() for i in db_list}

    def _matches_variant(pid):
        if not desired_variant:
            return True
        cur = str((odb.get(pid) or {}).get("default_filament_colour") or "").strip().upper()
        return cur.startswith(desired_variant[:7].upper())

    br_l = str(brand or "").strip().lower()
    if br_l == "creality":
        def _norm_nm(s):
            v = re.sub(r"\([^)]*\)", "", str(s or "")).strip().lower()
            return re.sub(r"\s+", " ", v)
        nm_l = _norm_nm(name)
        for it in db_list:
            b, kv = it.get("base", {}), it.get("kvParam", {})
            pid = str(b.get("id", "")).strip()
            ibr = str(b.get("brand") or kv.get("filament_vendor") or "").strip().lower()
            inm = _norm_nm(b.get("name") or "")
            if ibr == "creality" and (nm_l == inm or nm_l in inm or inm in nm_l):
                return pid
        return "01001"

    m_id = re.search(r"Creality DB ID:\s*(\d{5})", str(cmt or ""))
    if m_id and m_id.group(1) in existing_ids and _matches_variant(m_id.group(1)):
        return m_id.group(1)

    def _norm_nm(s):
        v = re.sub(r"\([^)]*\)", "", str(s or "")).strip().lower()
        return re.sub(r"\s+", " ", v)
    nm_l = _norm_nm(name)
    for it in db_list:
        b, kv = it.get("base", {}), it.get("kvParam", {})
        pid = str(b.get("id", "")).strip()
        ibr = str(b.get("brand") or kv.get("filament_vendor") or "").strip().lower()
        inm = _norm_nm(b.get("name") or "")
        if br_l == ibr and nm_l == inm and _matches_variant(pid):
            return pid
    return ""

def spoolman_import_preview(body=None):
    u = _sm_url(load_settings(), body)
    db_list = load_db().get("result", {}).get("list", [])
    out = []
    for f in _sm_req(u, "/filament"):
        fid = f.get("id")
        br = str((f.get("vendor") or {}).get("name") or "Generic").strip()
        nm = str(f.get("name") or "PLA").strip()
        mat = str(f.get("material") or "PLA").strip()
        noz = int(float(f.get("settings_extruder_temp") or 215))
        bed = int(float(f.get("settings_bed_temp") or 60))
        dens = float(f.get("density") or 1.24)
        chex = str(f.get("color_hex") or "").strip().lstrip("#").upper()
        color = _detect_sm_variant(nm, chex)
        linked_id = _find_existing_db_id(db_list, br, nm, f.get("comment"), color)
        out.append({
            "sm_id": fid, "brand": br, "name": nm, "type": mat,
            "nozzle": noz, "bed": bed, "density": dens,
            "color": color, "linked_id": linked_id
        })
    return out

def _upsert_db_id_comment(cmt, pid):
    import re
    s = str(cmt or "").strip()
    tag = f"Creality DB ID: {pid}"
    if re.search(r"Creality DB ID:\s*\d{5}", s):
        return re.sub(r"Creality DB ID:\s*\d{5}", tag, s)
    return f"{s} | {tag}".strip(" |") if s else tag

def import_from_spoolman(sm_ids=None, body=None):
    import re
    as_universal = bool((body or {}).get("as_universal", False))
    u = _sm_url(load_settings(), body)
    sel = {int(x) for x in (sm_ids or []) if str(x).isdigit()}
    if not sel:
        return {"imported": 0}
    data = load_db()
    items = data.get("result", {}).get("list", [])
    tpl = next((i for i in items if i.get("base", {}).get("id") == "01001"), items[0])
    odb = load_orca_db()
    imported = 0
    imported_pids = []
    for f in _sm_req(u, "/filament"):
        fid = f.get("id")
        if fid not in sel:
            continue
        br = str((f.get("vendor") or {}).get("name") or "Generic").strip() or "Generic"
        nm = str(f.get("name") or "PLA").strip() or "PLA"
        raw_mtype = str(f.get("material") or "PLA").strip() or "PLA"
        noz = str(int(float(f.get("settings_extruder_temp") or 215)))
        bed = str(int(float(f.get("settings_bed_temp") or 60)))
        dens = float(f.get("density") or 1.24)
        chex = str(f.get("color_hex") or "").strip().lstrip("#").upper()
        color = _detect_sm_variant(nm, chex)
        cmt = str(f.get("comment") or "")
        existing_pid = _find_existing_db_id(items, br, nm, cmt, color)
        if existing_pid or br.lower() == "creality":
            continue

        if False:
            pid = existing_pid
        else:
            pid = existing_pid if existing_pid else _next_custom_id(raw_mtype, items)
            merged_orca = normalize_orca_settings(raw_mtype, odb.get(pid, {}))
            merged_orca["nozzle_temperature"] = noz
            merged_orca["nozzle_temperature_initial_layer"] = noz
            merged_orca["textured_plate_temp"] = bed
            merged_orca["textured_plate_temp_initial_layer"] = bed
            merged_orca["filament_density"] = str(dens)
            if color:
                merged_orca["default_filament_colour"] = color
            odb[pid] = merged_orca

            mvol = str(merged_orca.get("filament_max_volumetric_speed") or 15)
            entry = build_entry(tpl, pid, br, nm, _normalize_base_mtype(raw_mtype), noz, noz, bed, mvol, dens, 55, 6)
            replaced = False
            for idx, it in enumerate(items):
                if str(it.get("base", {}).get("id", "")) == pid:
                    items[idx] = entry
                    replaced = True
                    break
            if not replaced:
                items.append(entry)

        imported += 1
        imported_pids.append(pid)
        new_cmt = _upsert_db_id_comment(cmt, pid)
        if new_cmt != cmt.strip():
            try:
                _sm_req(u, f"/filament/{fid}", "PATCH", {"comment": new_cmt})
            except Exception:
                pass
        try:
            for sp in _sm_req(u, "/spool"):
                if (sp.get("filament") or {}).get("id") == fid:
                    sc = str(sp.get("comment") or "").strip()
                    new_sc = _upsert_db_id_comment(sc, pid)
                    if new_sc != sc:
                        _sm_req(u, f"/spool/{sp.get('id')}", "PATCH", {"comment": new_sc})
        except Exception:
            pass

    save_orca_db(odb)
    save_db(data)
    if imported_pids:
        mark_pending(imported_pids)
    sync_all_targets(data)
    return {"imported": imported}

def _norm_sm_key(vendor, name):
    import re
    v = str(vendor or "").strip().lower()
    s = str(name or "").strip().lower()
    s = re.sub(r"[()]+", " ", s)
    s = re.sub(r"[-_/]+", " ", s)
    s = re.sub(r"\b(high\s*speed|hyperspeed|hyper|rapid|fast)\b", "hs", s)
    tokens = sorted(t for t in s.split() if t)
    return (v, " ".join(tokens))


def spoolman_preview(body=None):
    u = _sm_url(load_settings(), body)
    exist = {_norm_sm_key((f.get("vendor") or {}).get("name",""), f.get("name","")) for f in _sm_req(u, "/filament")}
    out = []
    for it in load_db().get("result", {}).get("list", []):
        b, kv = it.get("base", {}), it.get("kvParam", {})
        pid = str(b.get("id", "")).strip()
        br = str(b.get("brand") or kv.get("filament_vendor") or "Generic").strip()
        nm = str(b.get("name") or "PLA").strip()
        out.append({"id": pid, "custom": _is_custom_id(pid), "brand": br, "name": nm, "type": str(b.get("meterialType") or "PLA"), "nozzle": str(kv.get("nozzle_temperature") or "210"), "bed": str(kv.get("textured_plate_temp") or "60"), "exists": _norm_sm_key(br, nm) in exist})
    return out

def _sm_material_type(base_mat, prof_name):
    import re
    txt = f"{base_mat or ''} {prof_name or ''}"
    txt = re.sub(r"\s*\([^)]*\)", "", txt).strip()
    for pat, label in [
        (r"\bPLA-CF\b", "PLA-CF"), (r"\bPLA-GF\b", "PLA-GF"),
        (r"\bPLA\s*Matte\b", "PLA Matte"), (r"\bPLA[- ]?Silk\b", "PLA-Silk"),
        (r"PLA\+", "PLA+"), (r"\bPETG-CF\b", "PETG-CF"), (r"\bPETG-GF\b", "PETG-GF"),
        (r"\bPETG\s*Matte\b", "PETG Matte"), (r"PETG\+", "PETG+"),
        (r"\bABS-CF\b", "ABS-CF"), (r"\bABS-GF\b", "ABS-GF"),
        (r"\bABS\s*Pro\b", "ABS Pro"), (r"ABS\+", "ABS+"),
        (r"\bASA-CF\b", "ASA-CF"), (r"\bASA-GF\b", "ASA-GF"),
        (r"\bPA6-CF\b", "PA6-CF"), (r"\bPA12-CF\b", "PA12-CF"),
        (r"\bPA-CF\b", "PA-CF"), (r"\bPA6\b", "PA6"),
        (r"\bPC-CF\b", "PC-CF"), (r"\bPC-ABS\b", "PC-ABS"),
        (r"\bTPU\s*85A\b", "TPU 85A"), (r"\bTPU\s*95A\b", "TPU 95A"),
        (r"\bTPU\s*98A\b", "TPU 98A"), (r"\bTPU\b", "TPU"),
        (r"\bTPE\b", "TPE"),
    ]:
        if re.search(pat, txt, re.I):
            return label
    base = re.sub(r"\s*\([^)]*\)", "", str(base_mat or "PLA")).strip()
    return base or "PLA"


def sync_to_spoolman(ids=None, body=None):
    u = _sm_url(load_settings(), body)
    sel = {str(x).strip() for x in (ids or [])}
    if not sel: return {"added": 0, "updated": 0}
    vendors = {str(v.get("name","")).strip().lower(): v.get("id") for v in _sm_req(u, "/vendor")}
    exist_map = {_norm_sm_key((f.get("vendor") or {}).get("name",""), f.get("name","")): f.get("id") for f in _sm_req(u, "/filament")}
    added = updated = 0
    for it in load_db().get("result", {}).get("list", []):
        b, kv = it.get("base", {}), it.get("kvParam", {})
        pid = str(b.get("id", "")).strip()
        if pid not in sel: continue
        br = str(b.get("brand") or kv.get("filament_vendor") or "Generic").strip()
        nm = str(b.get("name") or "PLA").strip()
        vid = vendors.get(br.lower()) or _sm_req(u, "/vendor", "POST", {"name": br}).get("id")
        vendors[br.lower()] = vid
        col_val = _resolve_item_color(pid, b, load_orca_db().get(pid) or {}).lstrip("#")[:6]
        payload = {"name": nm, "vendor_id": vid, "material": _sm_material_type(b.get("meterialType"), nm), "density": float(b.get("density") or 1.24), "diameter": float(b.get("diameter") or 1.75), "weight": 1000, "spool_weight": 200, "settings_extruder_temp": int(float(kv.get("nozzle_temperature") or 210)), "settings_bed_temp": int(float(kv.get("textured_plate_temp") or 60)), "comment": f"Creality DB ID: {pid}"}
        if len(col_val) == 6:
            payload["color_hex"] = col_val.upper()
        fid = exist_map.get(_norm_sm_key(br, nm))
        if fid:
            _sm_req(u, f"/filament/{fid}", "PATCH", payload)
            updated += 1
        else:
            res_f = _sm_req(u, "/filament", "POST", payload)
            exist_map[(br.lower(), nm.lower())] = res_f.get("id")
            added += 1
    try:
        key_to_pid = {}
        for it in load_db().get("result", {}).get("list", []):
            b, kv = it.get("base", {}), it.get("kvParam", {})
            pid = str(b.get("id", "")).strip()
            if _is_custom_id(pid):
                br = str(b.get("brand") or kv.get("filament_vendor") or "Generic").strip().lower()
                nm = str(b.get("name") or "PLA").strip().lower()
                key_to_pid[(br, nm)] = pid
        fid_to_pid = {}
        for f in _sm_req(u, "/filament"):
            f_br = str((f.get("vendor") or {}).get("name") or "").strip().lower()
            f_nm = str(f.get("name") or "").strip().lower()
            pid_tag = key_to_pid.get((f_br, f_nm))
            if not pid_tag:
                for (k_br, k_nm), k_pid in key_to_pid.items():
                    if f_br == k_br and f_nm.startswith(k_nm + " ("):
                        pid_tag = k_pid
                        break
            if pid_tag:
                fid_to_pid[f.get("id")] = pid_tag
                fc = str(f.get("comment") or "").strip()
                tag = f"Creality DB ID: {pid_tag}"
                new_fc = _upsert_db_id_comment(fc, pid_tag)
                if new_fc != fc:
                    _sm_req(u, f"/filament/{f.get('id')}", "PATCH", {"comment": new_fc})
        for sp in _sm_req(u, "/spool"):
            fid = (sp.get("filament") or {}).get("id")
            pid_tag = fid_to_pid.get(fid)
            if pid_tag:
                sc = str(sp.get("comment") or "").strip()
                tag = f"Creality DB ID: {pid_tag}"
                if tag not in sc:
                    new_sc = f"{sc} | {tag}".strip(" |") if sc else tag
                    _sm_req(u, f"/spool/{sp.get('id')}", "PATCH", {"comment": new_sc})
    except Exception:
        pass
    return {"added": added, "updated": updated}

def spoolman_online_status(body=None):
    cfg = load_settings()
    b = body or {}
    h = str(b.get("spoolman_host", cfg.get("spoolman_host", "")) or "").strip()
    if not h:
        return {"online": False, "reason": "not_configured"}
    try:
        u = _sm_url(cfg, b)
        import urllib.request
        r = _ureq.Request(u + "/info", method="GET")
        with _ureq.urlopen(r, timeout=2) as resp:
            raw = resp.read().decode("utf-8")
            info = json.loads(raw) if raw else {}
        return {"online": True, "version": info.get("version", "ok")}
    except Exception as e:
        return {"online": False, "reason": str(e)}

def full_sync_spoolman(body=None):
    u = _sm_url(load_settings(), body)
    custom_items = [it for it in load_db().get("result", {}).get("list", []) if _is_custom_id(it.get("base", {}).get("id", ""))]
    custom_ids = [str(it["base"]["id"]).strip() for it in custom_items]
    res = sync_to_spoolman(custom_ids, body)
    valid_keys = {(str((it.get("base") or {}).get("brand") or (it.get("kvParam") or {}).get("filament_vendor") or "Generic").strip().lower(), str((it.get("base") or {}).get("name") or "PLA").strip().lower()) for it in custom_items}
    deleted = 0
    for f in _sm_req(u, "/filament"):
        fid = f.get("id")
        cm = str(f.get("comment", "") or "")
        if fid and "Creality DB ID:" in cm:
            f_br = str((f.get("vendor") or {}).get("name", "")).strip().lower()
            f_nm = str(f.get("name", "")).strip().lower()
            if (f_br, f_nm) not in valid_keys:
                try:
                    _sm_req(u, f"/filament/{fid}", "DELETE")
                    deleted += 1
                except Exception:
                    pass
    res["deleted"] = deleted
    return res

def delete_from_spoolman(brand, name, pid="", body=None):
    u = _sm_url(load_settings(), body)
    br_l = str(brand or "").strip().lower()
    nm_l = str(name or "").strip().lower()
    pid_s = str(pid or "").strip()
    deleted = 0
    for f in _sm_req(u, "/filament"):
        fid = f.get("id")
        if not fid:
            continue
        f_br = str((f.get("vendor") or {}).get("name", "")).strip().lower()
        f_nm = str(f.get("name", "")).strip().lower()
        f_cm = str(f.get("comment", "") or "")
        if (f_br == br_l and f_nm == nm_l) or (pid_s and f"Creality DB ID: {pid_s}" in f_cm):
            _sm_req(u, f"/filament/{fid}", "DELETE")
            deleted += 1
    return {"deleted": deleted}

PENDING_FILE = os.path.join(WEB_ROOT, "pending_ids.json")

def get_pending():
    if os.path.exists(PENDING_FILE):
        try:
            d = json.load(open(PENDING_FILE, "r", encoding="utf-8"))
            if isinstance(d, dict):
                return set(str(x) for x in (d.get("ids") or []))
            if isinstance(d, list):
                return set(str(x) for x in d)
        except Exception:
            pass
    return set()


def _is_printer_busy():
    try:
        mr_url = f"http://{K1C_IP}:{K1C_MR_PORT}/printer/objects/query?print_stats"
        req = _ureq.Request(mr_url)
        with _ureq.urlopen(req, timeout=1.5) as r:
            d = json.loads(r.read().decode("utf-8", "ignore"))
        st = (((d.get("result") or {}).get("status") or {}).get("print_stats") or {}).get("state", "")
        return str(st).lower() in ("printing", "paused")
    except Exception:
        return False

def _get_auto_restart_queued():
    try:
        if os.path.exists(PENDING_FILE):
            d = json.load(open(PENDING_FILE, encoding="utf-8"))
            if isinstance(d, dict):
                return bool(d.get("auto_restart_queued"))
    except Exception:
        pass
    return False

def _set_auto_restart_queued(flag):
    try:
        pids = sorted(get_pending())
        os.makedirs(os.path.dirname(PENDING_FILE), exist_ok=True)
        with open(PENDING_FILE, "w", encoding="utf-8") as f:
            json.dump({"ids": pids, "auto_restart_queued": bool(flag)}, f)
    except Exception:
        pass

SNAPSHOT_FILE = os.path.join(WEB_ROOT, "active_snapshot.json")

def _build_db_snapshot():
    snap = {}
    for it in load_db().get("result", {}).get("list", []):
        pid = str((it.get("base") or {}).get("id", "")).strip()
        if pid:
            snap[pid] = json.dumps(it, sort_keys=True, ensure_ascii=False)
    return snap

def _save_active_snapshot():
    try:
        with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
            json.dump(_build_db_snapshot(), f, ensure_ascii=False)
    except Exception:
        pass

def _load_active_snapshot():
    if not os.path.exists(SNAPSHOT_FILE):
        _save_active_snapshot()
    try:
        return json.load(open(SNAPSHOT_FILE, "r", encoding="utf-8"))
    except Exception:
        return {}

def clear_pending():
    try:
        with open(PENDING_FILE, 'w', encoding='utf-8') as f: json.dump([], f)
    except Exception: pass

def _restart_nexusp_now():
    try:
        req = _ureq.Request(K1C_BRIDGE_URL + "/restart_nexusp", data=b"{}", method="POST")
        req.add_header("Content-Type", "application/json")
        _ureq.urlopen(req, timeout=4.0)
    except Exception:
        pass
    clear_pending()
    _save_active_snapshot()

def _handle_material_change_restart():
    if not get_pending():
        _set_auto_restart_queued(False)
        return "unchanged"
    if _is_printer_busy():
        if load_settings().get("auto_restart_cfs", True):
            _set_auto_restart_queued(True)
            return "queued"
        return "busy"
    if load_settings().get("auto_restart_cfs", True):
        _restart_nexusp_now()
        return "restarted"
    return "manual"

def mark_pending(ids):
    cur = get_pending()
    snap = _load_active_snapshot()
    now_snap = _build_db_snapshot()
    if not snap:
        _save_active_snapshot()
        snap = now_snap
    for i in ids:
        pid = str(i or "").strip()
        if not pid:
            continue
        if pid in snap and pid in now_snap and snap[pid] == now_snap[pid]:
            cur.discard(pid)
        else:
            cur.add(pid)
    with open(PENDING_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(cur), f)



def load_settings():
    cfg = dict(DEFAULT_SETTINGS)
    if os.path.exists(SETTINGS_PATH):
        try:
            cfg.update(json.load(open(SETTINGS_PATH, "r", encoding="utf-8")))
        except Exception:
            pass
    hub_p = os.path.expanduser("~/companion-dashboard/modules.json")
    if os.path.exists(hub_p):
        try:
            hm = json.load(open(hub_p, "r", encoding="utf-8"))
            cfg["managed_by_companion"] = True
            if hm.get("spoolman_enabled", True):
                if hm.get("spoolman_host"):
                    cfg["spoolman_host"] = str(hm["spoolman_host"]).strip()
                if hm.get("spoolman_port"):
                    cfg["spoolman_port"] = int(hm["spoolman_port"])
            else:
                cfg["spoolman_host"] = ""
        except Exception:
            cfg["managed_by_companion"] = False
    else:
        cfg["managed_by_companion"] = False
    return cfg

def _sync_spoolman_nav(cfg):
    try:
        nav_path = "/usr/data/printer_data/config/.theme/navi.json"
        if not os.path.isdir("/usr/data/printer_data/config"):
            return
        os.makedirs(os.path.dirname(nav_path), exist_ok=True)
        items = []
        if os.path.exists(nav_path):
            try:
                loaded = json.load(open(nav_path, "r", encoding="utf-8"))
                if isinstance(loaded, list):
                    items = [x for x in loaded if isinstance(x, dict) and str(x.get("title", "")).strip().lower() != "spoolman"]
            except Exception:
                items = []
        h = str((cfg or {}).get("spoolman_host", "") or "").strip().replace("http://", "").replace("https://", "").split("/")[0].strip()
        pt = str((cfg or {}).get("spoolman_port", 7912) or "7912").strip()
        if ":" in h:
            h, pt = h.rsplit(":", 1)
        if h:
            href = f"http://{h}:{pt}" if pt else f"http://{h}"
            sm_entry = {
                "title": "Spoolman",
                "href": href,
                "target": "_blank",
                "icon": "M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,9A3,3 0 0,1 15,12A3,3 0 0,1 12,15A3,3 0 0,1 9,12A3,3 0 0,1 12,9Z"
            }
            mat_idx = next((i for i, x in enumerate(items) if str(x.get("title", "")).strip().lower() == "material db"), -1)
            if mat_idx >= 0:
                items.insert(mat_idx + 1, sm_entry)
            else:
                items.append(sm_entry)
        if items:
            with open(nav_path, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2)
        elif os.path.exists(nav_path):
            os.remove(nav_path)

        # Sync Mainsail sidebar navigation entries via Moonraker DB
        import subprocess as _sp
        ip_out = _sp.check_output("ip -4 addr show wlan0 2>/dev/null || ip -4 addr 2>/dev/null", shell=True).decode("utf-8", "ignore")
        lan_ip = ""
        for ln in ip_out.splitlines():
            ln = ln.strip()
            if ln.startswith("inet ") and not ln.startswith("inet 127."):
                lan_ip = ln.split()[1].split("/")[0]
                break
        if lan_ip:
            mr_port = 7126
            mr_base = f"http://{K1C_IP}:{K1C_MR_PORT}/server/database/item"
            cur_entries = []
            try:
                r = _ureq.urlopen(f"{mr_base}?namespace=mainsail&key=navigation", timeout=2)
                d = json.loads(r.read().decode("utf-8", "ignore"))
                cur_entries = (d.get("result") or {}).get("value", {}).get("entries") or []
            except Exception:
                cur_entries = []
            kept = [e for e in cur_entries if isinstance(e, dict) and str(e.get("title", "")).strip() not in ("Material-Datenbank", "Spoolman DB", "Spoolman")]
            kept.append({"type": "link", "title": "Material-Datenbank", "icon": "mdiDatabase", "href": f"http://{lan_ip}:{PORT}", "target": "_blank", "position": 100})
            if h:
                sm_href = f"http://{h}:{pt}" if pt else f"http://{h}"
                kept.append({"type": "link", "title": "Spoolman DB", "icon": "mdiAdjust", "href": sm_href, "target": "_blank", "position": 101})
            payload = json.dumps({"namespace": "mainsail", "key": "navigation", "value": {"entries": kept}}).encode("utf-8")
            req = _ureq.Request(mr_base, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            _ureq.urlopen(req, timeout=2)
    except Exception:
        pass

def save_settings(cfg):
    data = dict(DEFAULT_SETTINGS)
    data.update(cfg or {})
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    import threading
    threading.Thread(target=lambda: (_sync_spoolman_nav(data), sync_all_targets(load_db())), daemon=True).start()
    return data

def load_db():
    with open(DB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

EXT_RFID_HOST = "192.168.178.196"

def get_ext_rfid_host():
    try:
        cfg = load_settings()
        h = str(cfg.get("ext_rfid_host", "")).strip()
        if h:
            return h
    except Exception:
        pass
    return (globals().get("EXT_RFID_HOST") or "").strip()

def set_ext_rfid_host(ip):
    ip = str(ip or "").strip()
    if not ip or ip.startswith("127.") or ip == "::1":
        return
    if globals().get("EXT_RFID_HOST") == ip:
        return
    globals()["EXT_RFID_HOST"] = ip
    try:
        cfg = load_settings()
        if str(cfg.get("ext_rfid_host", "")).strip() != ip:
            cfg["ext_rfid_host"] = ip
            save_settings(cfg)
            print(f"[EXT-RFID] Auto-learned host -> {ip}")
    except Exception:
        pass
EXT_RFID_PENDING_FILE = os.path.join(os.path.dirname(DB_PATH), "rfid_sync.pending")

def _build_rfid_idmap(data):
    lines = []
    for it in (data.get("result") or {}).get("list", []):
        b = it.get("base") if isinstance(it.get("base"), dict) else {}
        fid = str(b.get("id") or "").strip()
        br = str(b.get("brand") or "").strip()
        nm = str(b.get("name") or "").strip()
        if fid and nm:
            lines.append(f"{fid}|{br}|{nm}")
    return "\n".join(lines) + "\n"

def _multipart_file_body(field, filename, content_bytes):
    boundary = "----CFSExtRfidBoundary7MA4YWxkTrZu0gW"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: application/json\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return boundary, head + content_bytes + tail

def sync_ext_rfid_reader(data=None):
    import urllib.request, urllib.parse
    try:
        if data is None:
            with open(DB_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        raw_db = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        idmap_txt = _build_rfid_idmap(data)

        # 1. /idmap aktualisieren
        idmap_data = urllib.parse.urlencode({"map": idmap_txt}).encode("utf-8")
        req1 = urllib.request.Request(
            f"http://{get_ext_rfid_host()}/idmap",
            data=idmap_data,
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req1, timeout=3) as r1:
            r1.read()

        # 2. /updatedb.html mit material_database.json aktualisieren
        boundary, mp_body = _multipart_file_body("file", "material_database.json", raw_db)
        req2 = urllib.request.Request(
            f"http://{get_ext_rfid_host()}/updatedb.html",
            data=mp_body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(req2, timeout=5) as r2:
            r2.read()

        if os.path.exists(EXT_RFID_PENDING_FILE):
            os.remove(EXT_RFID_PENDING_FILE)
        print(f"[EXT-RFID] Sync OK -> {get_ext_rfid_host()}")
    except Exception as e:
        try:
            with open(EXT_RFID_PENDING_FILE, "w", encoding="utf-8") as pf:
                pf.write("pending\n")
        except Exception:
            pass
        print(f"[EXT-RFID] Reader offline/nicht erreichbar ({e}) -> rfid_sync.pending gesetzt")

def _ext_rfid_pending_watcher():
    while True:
        __import__("time").sleep(60)
        if os.path.exists(EXT_RFID_PENDING_FILE):
            sync_ext_rfid_reader(None)

threading.Thread(target=_ext_rfid_pending_watcher, daemon=True).start()

def save_db(data):
    ensure_backup()
    try:
        res = data.setdefault("result", {})
        cur_v = int(str(res.get("version", 0) or 0))
        res["count"] = len(res.get("list", []))
        res["version"] = str(max(cur_v + 1, int(__import__("time").time())))
    except Exception:
        pass
    fd, tmp_path = tempfile.mkstemp(prefix=".matdb_", suffix=".tmp", dir=os.path.dirname(DB_PATH))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, DB_PATH)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    threading.Timer(0.8, sync_all_targets, args=(data,)).start()
    threading.Timer(1.5, sync_ext_rfid_reader, args=(data,)).start()

def build_entry(tpl, pid, brand, name, mtype, t_nozzle, t_init, t_bed, mvol, dens=1.24, dry_t=55, dry_h=6):
    entry = copy.deepcopy(tpl)
    b, kv = entry["base"], entry["kvParam"]
    b["id"], b["brand"], b["name"], b["meterialType"] = str(pid).strip(), str(brand).strip(), str(name).strip(), str(mtype).strip()
    b["density"] = float(dens)
    b["minTemp"], b["maxTemp"] = int(float(t_nozzle)) - 20, int(float(t_nozzle)) + 15
    b["dryingTemp"], b["dryingTime"] = int(float(dry_t)), int(float(dry_h))
    b["dryingTempLow"], b["dryingTempHigh"] = int(float(dry_t)) - 5, int(float(dry_t)) + 5
    kv["filament_vendor"], kv["filament_type"], kv["filament_density"] = b["brand"], b["meterialType"], str(dens)
    kv["nozzle_temperature"], kv["nozzle_temperature_initial_layer"] = str(int(float(t_nozzle))), str(int(float(t_init)))
    kv["nozzle_temperature_range_low"], kv["nozzle_temperature_range_high"] = str(b["minTemp"]), str(b["maxTemp"])
    kv["textured_plate_temp"] = kv["textured_plate_temp_initial_layer"] = kv["hot_plate_temp"] = kv["hot_plate_temp_initial_layer"] = str(int(float(t_bed)))
    kv["filament_max_volumetric_speed"] = str(mvol)
    return entry

class Handler(BaseHTTPRequestHandler):
    def address_string(self):
        return self.client_address[0]
    def log_message(self, fmt, *args): pass

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if urlparse(self.path).path == "/api/esp32/config":
            client_ip = (self.headers.get("X-Real-IP") or (self.client_address[0] if self.client_address else "")).strip()
            if client_ip and not client_ip.startswith("127.") and client_ip != "::1":
                set_ext_rfid_host(client_ip)
            mod_file = os.path.expanduser("~/companion-dashboard/modules.json")
            mods = {"cfs_enabled": True, "ext_spool_enabled": True, "lll_plus_enabled": True, "spoolman_enabled": True, "auto_push_ms": 30000}
            try:
                if os.path.exists(mod_file):
                    with open(mod_file, "r", encoding="utf-8") as mf:
                        mods.update(json.load(mf))
            except Exception:
                pass
            if client_ip and not client_ip.startswith("127.") and client_ip != "::1":
                try:
                    mods["esp32_host"] = client_ip
                    mods["esp32_last_seen"] = time.time()
                    os.makedirs(os.path.dirname(mod_file), exist_ok=True)
                    with open(mod_file, "w", encoding="utf-8") as mf:
                        json.dump(mods, mf, indent=2)
                except Exception:
                    pass
            prn_ip = K1C_IP
            try:
                prn_file = os.path.expanduser("~/companion-dashboard/printers.json")
                if os.path.exists(prn_file):
                    plst = json.load(open(prn_file, "r", encoding="utf-8"))
                    if plst and plst[0].get("ip"):
                        prn_ip = str(plst[0]["ip"]).strip()
            except Exception:
                pass
            vm_ip = (self.headers.get("Host") or "").split(":")[0].strip()
            if not vm_ip or vm_ip.startswith("127."):
                try:
                    import socket
                    s_tmp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    s_tmp.connect((prn_ip or "8.8.8.8", 80))
                    vm_ip = s_tmp.getsockname()[0]
                    s_tmp.close()
                except Exception:
                    vm_ip = "192.168.178.191"
            cfg = load_settings()
            sm_host = str(cfg.get("spoolman_host") or vm_ip).strip()
            sm_port = str(cfg.get("spoolman_port") or "7912").strip()
            sm_on = bool(mods.get("spoolman_enabled", True))
            self._send_json(200, {
                "ok": True,
                "printer_host": prn_ip,
                "k1c_host": prn_ip,
                "companion_host": vm_ip + ":8088",
                "spoolman_enabled": sm_on,
                "spoolman_host": sm_host if sm_on else "",
                "spoolman_port": sm_port if sm_on else "",
                "cfs_enabled": bool(mods.get("cfs_enabled", True)),
                "ext_spool_enabled": bool(mods.get("ext_spool_enabled", True)),
                "lll_plus_enabled": bool(mods.get("lll_plus_enabled", True)),
                "auto_push_ms": int(mods.get("auto_push_ms", 30000)),
            })
            return
        if urlparse(self.path).path == "/api/ext_spool":
            mod_file = os.path.expanduser("~/companion-dashboard/modules.json")
            mods = {"cfs_enabled": True, "ext_spool_enabled": True, "lll_plus_enabled": True, "spoolman_enabled": True}
            try:
                if os.path.exists(mod_file):
                    raw_m = json.load(open(mod_file, "r", encoding="utf-8")); mods.update({k: (str(v).lower() not in ("false","0","no","off") if k.endswith("_enabled") else v) for k, v in raw_m.items()})
            except Exception:
                pass
            self._send_json(200, {"ok": True, "ext_spool": _load_ext_spool(), "cfs_slots": _load_cfs_box_slots(), "modules": mods})
            return
        if urlparse(self.path).path == "/cfs-gate/slots":
            try:
                try:
                    _r = _ureq.urlopen(f"http://{K1C_IP}:{K1C_MR_PORT}/printer/objects/query?gcode_macro%20_LLL_WATCHER_STATE", timeout=0.6)
                    _jd = json.loads(_r.read().decode("utf-8", errors="ignore"))
                    if int((_jd.get("result", {}).get("status", {}).get("gcode_macro _LLL_WATCHER_STATE") or {}).get("nexusp_paused", 0)) == 1:
                        self._send_json(200, {"slots": [], "nexusp_paused": True})
                        return
                except Exception:
                    pass
                raw = _k1c_get_box_info()
                id_to_mat = {str(it.get("base", {}).get("id", "")).strip(): str(it.get("base", {}).get("meterialType", "")).strip() for it in load_db().get("result", {}).get("list", [])}
                out = []
                for bid in sorted(k for k, v in raw.items() if isinstance(v, dict)):
                    bnum = bid.lstrip("T") or "1"
                    for idx, sl in enumerate(raw.get(bid, {}).get("list", [])):
                        mtype = str(sl.get("type", "")).strip() or id_to_mat.get(str(sl.get("material_id", "")).strip().lstrip("0"), "") or id_to_mat.get(str(sl.get("material_id", "")).strip(), "")
                        if sl.get("enable") == 1 and mtype:
                            col = _cfs_color_to_hex(sl.get("color", "")) or "9CA3AF"
                            out.append({"id": f"{bnum}{chr(65+idx)}", "mat": mtype, "col": f"#{col}", "nc": col})
                self._send_json(200, {"slots": out})
            except Exception as e:
                self._send_json(200, {"slots": []})
            return
        if urlparse(self.path).path == "/cfs-gate/enabled":
            self._send_json(200, {"mode": _PENDING_ORCA_PRINT.get("mode", "always"), "enabled": _PENDING_ORCA_PRINT.get("enabled", True)})
            return
        if urlparse(self.path).path == "/cfs-gate/pending":
            fn = _PENDING_ORCA_PRINT.get("filename", "")
            self._send_json(200, {"filename": fn})
            return
        if urlparse(self.path).path == "/cfs-gate/check":
            from urllib.parse import parse_qs
            qs = parse_qs(urlparse(self.path).query)
            fn = (qs.get("filename") or [""]).pop(0)
            gpath = os.path.join("/usr/data/printer_data/gcodes", fn.lstrip("/"))
            try:
                if os.path.exists(gpath):
                    with open(gpath, "rb") as gf:
                        head = gf.read(65536)
                        gf.seek(0, os.SEEK_END)
                        sz = gf.tell()
                        tail = b""
                        if sz > 65536:
                            gf.seek(max(0, sz - 262144))
                            tail = gf.read(262144)
                else:
                    import urllib.request as _ur, urllib.parse as _up
                    pc = _load_printer_cfg()
                    pip = str(pc.get("printer_ip") or "").strip()
                    mport = int(pc.get("moonraker_port") or 7126)
                    enc_fn = "/".join(_up.quote(seg) for seg in fn.lstrip("/").split("/"))
                    gurl = f"http://{pip}:{mport}/server/files/gcodes/{enc_fn}"
                    req_h = _ur.Request(gurl, headers={"Range": "bytes=0-65535"})
                    with _ur.urlopen(req_h, timeout=3.0) as resp:
                        head = resp.read(65536)
                        cr = resp.headers.get("Content-Range", "")
                        sz = int(cr.split("/")[-1]) if "/" in cr else len(head)
                    tail = b""
                    if sz > 65536:
                        t_start = max(0, sz - 262144)
                        req_t = _ur.Request(gurl, headers={"Range": f"bytes={t_start}-{sz-1}"})
                        with _ur.urlopen(req_t, timeout=3.0) as resp_t:
                            tail = resp_t.read(262144)
                matched, cmds, _ = _cfs_match_and_cmds(head + b"\n" + tail)
                if matched and cmds:
                    _cfs_apply_cmds_to_klipper(cmds)
            except Exception:
                matched, cmds = True, []
            self._send_json(200, {"match": bool(matched), "cmds": cmds, "enabled": _PENDING_ORCA_PRINT.get("enabled", True)})
            return
        p = urlparse(self.path).path
        if p == "/api/materials":
            try:
                data = load_db()
                rows = []
                for item in data.get("result", {}).get("list", []):
                    b, kv = item.get("base", {}), item.get("kvParam", {})
                    pid = str(b.get("id", ""))
                    mtype = b.get("meterialType", "PLA")
                    orca_cfg = normalize_orca_settings(mtype, load_orca_db().get(pid), item)
                    rows.append({
                        "id": pid, "brand": b.get("brand", ""), "name": b.get("name", ""),
                        "type": mtype, "nozzle_temp": kv.get("nozzle_temperature", ""),
                        "nozzle_init": kv.get("nozzle_temperature_initial_layer", kv.get("nozzle_temperature", "")),
                        "bed_temp": kv.get("textured_plate_temp", ""), "max_vol": kv.get("filament_max_volumetric_speed", ""),
                        "density": b.get("density", 1.24), "dry_temp": b.get("dryingTemp", 55),
                        "dry_time": b.get("dryingTime", 6),
                        "color": str(orca_cfg.get("default_filament_colour") or b.get("color") or "#3B82F6FF").strip(),
                        "custom": _is_custom_id(pid), "pending": pid in get_pending(),
                        "orca": orca_cfg
                    })
                self._send_json(200, {"ok": True, "has_backup": os.path.exists(BACKUP_PATH), "pending_count": len(get_pending()), "auto_restart_queued": _get_auto_restart_queued(), "settings": load_settings(), "orca_specs": ORCA_FIELD_SPECS, "orca_templates": ORCA_TYPE_TEMPLATES, "items": rows})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return
        if p == "/api/presets":
            data = load_db()
            by_id = {str(i.get("base", {}).get("id", "")): i for i in data.get("result", {}).get("list", [])}
            plist = []
            for r in PRESET_PACK_7:
                pid, brand, name, mtype, noz, ini, bed, mvol = r.__getitem__(0), r.__getitem__(1), r.__getitem__(2), r.__getitem__(3), r.__getitem__(4), r.__getitem__(5), r.__getitem__(6), r.__getitem__(7)
                ex = by_id.get(pid)
                if not ex:
                    plist.append({"id": pid, "brand": brand, "name": name, "type": mtype, "nozzle": noz, "bed": bed, "max_vol": mvol, "state": "new"})
                else:
                    eb, ekv = ex.get("base", {}), ex.get("kvParam", {})
                    if eb.get("brand") != brand or eb.get("name") != name or str(ekv.get("nozzle_temperature")) != str(noz) or str(ekv.get("textured_plate_temp")) != str(bed):
                        plist.append({"id": pid, "brand": brand, "name": name, "type": mtype, "nozzle": noz, "bed": bed, "max_vol": mvol, "state": "modified"})
            self._send_json(200, {"ok": True, "presets": plist})
            return
        if p == "/orca_sync.js":
            with open(os.path.join(WEB_ROOT, "orca_sync.js"), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/api/download_link_bat":
            st = load_settings()
            unc = (st.get("orca_win_unc") or "\\\\192.168.178.40\\Media\\OrcaSlicer_Filaments").strip()
            bat = (
                "@echo off\r\n"
                "setlocal EnableDelayedExpansion\r\n"
                "net session >nul 2>&1 || (powershell -Command \"Start-Process '%~f0' -Verb RunAs\" & exit /b)\r\n"
                f"set \"TARGET={unc}\"\r\n"
                ":checkorca\r\n"
                "tasklist /FI \"IMAGENAME eq orca-slicer.exe\" 2>NUL | find /I \"orca-slicer.exe\" >NUL\r\n"
                "if %errorlevel%==0 (echo [WARNUNG] OrcaSlicer laeuft noch! Bitte zuerst schliessen. & pause & goto checkorca)\r\n"
                "if not exist \"%TARGET%\" (echo [FEHLER] Netzwerkordner %TARGET% nicht erreichbar! & pause & exit /b 1)\r\n"
                "for /d %%D in (\"%APPDATA%\\OrcaSlicer\\user\\*\") do (\r\n"
                "  if /I not \"%%~nxD\"==\"default\" (\r\n"
                "    set \"FIL=%%D\\filament\"\r\n"
                "    if exist \"!FIL!\" (fsutil reparsepoint query \"!FIL!\" >nul 2>&1 && rmdir \"!FIL!\" || (xcopy \"!FIL!\\*\" \"%TARGET%\\\" /E /I /Y /Q >nul & rmdir /S /Q \"!FIL!\"))\r\n"
                "    mklink /D \"!FIL!\" \"%TARGET%\"\r\n"
                "  )\r\n"
                ")\r\n"
                "echo Fertig! OrcaSlicer nutzt jetzt den Netzwerk-Ordner.\r\n"
                "pause\r\n"
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", "attachment; filename=Link_Orca_Network_Share.bat")
            self.send_header("Content-Length", str(len(bat)))
            self.end_headers()
            self.wfile.write(bat)
            return
        if p == "/api/orca_net_check":
            from urllib.parse import parse_qs
            q = parse_qs(urlparse(self.path).query)
            nd = (q.get("dir", [""])[0] or load_settings().get("orca_net_dir") or "").strip()
            ok = bool(nd and os.path.isdir(nd) and os.access(nd, os.R_OK | os.W_OK))
            cnt = len([f for f in os.listdir(nd) if f.lower().endswith(".json")]) if ok else 0
            self._send_json(200, {"ok": ok, "dir": nd, "count": cnt})
            return
        if p == "/api/orca_net_files":
            import re
            st = load_settings()
            nd = (st.get("orca_net_dir") or "").strip()
            if not nd or not os.path.isdir(nd):
                self._send_json(200, {"ok": False, "error": "Network folder not found", "files": []})
                return
            out = []
            for fn in sorted(os.listdir(nd)):
                if not fn.lower().endswith(".json"):
                    continue
                if re.search(r"_\d{14}\.json$", fn, re.I) or re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", fn, re.I):
                    continue
                fp = os.path.join(nd, fn)
                if os.path.isfile(fp):
                    try:
                        out.append({"filename": fn, "content": open(fp, "r", encoding="utf-8-sig").read()})
                    except Exception:
                        pass
            self._send_json(200, {"ok": True, "dir": nd, "files": out})
            return
        if p == "/api/export_orca_json":
            import re
            from urllib.parse import parse_qs
            q = parse_qs(urlparse(self.path).query)
            sel = set((q.get("ids", [""])[0]).split(",")) if q.get("ids", [""])[0] else None
            inc_stock = q.get("include_stock", ["0"])[0] in ("1", "true", "yes")
            st_cfg = load_settings()
            data = load_db()
            files_out = []
            for it in data.get("result", {}).get("list", []):
                b, kv = it.get("base", {}), it.get("kvParam", {})
                pid = str(b.get("id", ""))
                if sel is not None and pid not in sel:
                    continue
                if sel is None and not inc_stock and not _is_custom_id(pid):
                    continue
                if sel is None and inc_stock and not _is_custom_id(pid):
                    chk = f"{b.get('name','')} {b.get('type','')}".upper()
                    if (not st_cfg.get("allow_cf")) and re.search(r'-(CF|GF)\b|CARBON|GLASS', chk):
                        continue
                    if (not st_cfg.get("allow_glow")) and ("GLOW" in chk):
                        continue
                    if (not st_cfg.get("allow_soft")) and re.search(r'\b(TPU|TPE)\b', chk):
                        continue
                brand = str(b.get("brand") or kv.get("filament_vendor") or "Generic").strip()
                name = str(b.get("name") or "PLA").strip()
                mtype = str(b.get("type") or kv.get("filament_type") or "PLA").strip()
                base_t = mtype.split("-")[0].split(" ")[0].upper() if mtype else "PLA"
                if base_t not in ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "PVA", "BVOH", "HIPS", "PP", "PET"):
                    base_t = "PLA"
                inh_t = base_t if base_t in ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "PVA", "HIPS") else "PLA"
                noz = str(kv.get("nozzle_temperature") or "220")
                ini = str(kv.get("nozzle_temperature_initial_layer") or noz)
                bed = str(kv.get("textured_plate_temp") or kv.get("hot_plate_temp") or "60")
                mvol = str(kv.get("filament_max_volumetric_speed") or "15")
                dens = str(b.get("density") or "1.24")
                disp = name if name.lower().startswith(brand.lower() + " ") else f"{brand} {name}".strip()
                ocfg = normalize_orca_settings(mtype, load_orca_db().get(pid), it)
                orca_json = {
                    "type": "filament", "name": disp, "filament_settings_id": [disp],
                    "from": "User", "instantiation": "true",
                    "inherits": f"Creality Generic {inh_t}", "filament_id": pid,
                    "compatible_printers": [],
                    "filament_type": [base_t], "filament_vendor": [brand],
                    "version": "2.2.0.0"
                }
                for ok_k, ok_v in ocfg.items():
                    if ok_k not in ("type", "name", "from", "instantiation", "inherits", "filament_id", "compatible_printers", "version", "filament_type", "filament_vendor"):
                        orca_json[ok_k] = [str(ok_v)]
                safe_fn = re.sub(r'[\\/:*?"<>|]+', "_", f"{disp} ({pid}).json")
                files_out.append({"filename": safe_fn, "content": json.dumps(orca_json, indent=2, ensure_ascii=False)})
            self._send_json(200, {"ok": True, "files": files_out})
            return
        if p == "/api/export_orca":
            import io, re, zipfile
            from urllib.parse import parse_qs
            q = parse_qs(urlparse(self.path).query)
            sel = set((q.get("ids", [""])[0]).split(",")) if q.get("ids", [""])[0] else None
            data = load_db()
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                exported_paths = []
                for it in data.get("result", {}).get("list", []):
                    b, kv = it.get("base", {}), it.get("kvParam", {})
                    pid = str(b.get("id", ""))
                    if sel is not None and pid not in sel:
                        continue
                    if sel is None and not _is_custom_id(pid):
                        continue
                    brand = str(b.get("brand") or kv.get("filament_vendor") or "Generic").strip()
                    name = str(b.get("name") or "PLA").strip()
                    mtype = str(b.get("type") or kv.get("filament_type") or "PLA").strip()
                    base_t = mtype.split("-")[0].split(" ")[0].upper() if mtype else "PLA"
                    if base_t not in ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "PVA", "BVOH", "HIPS", "PP", "PET"):
                        base_t = "PLA"
                    inh_t = base_t if base_t in ("PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC", "PVA", "HIPS") else "PLA"
                    noz = str(kv.get("nozzle_temperature") or "220")
                    ini = str(kv.get("nozzle_temperature_initial_layer") or noz)
                    bed = str(kv.get("textured_plate_temp") or kv.get("hot_plate_temp") or "60")
                    mvol = str(kv.get("filament_max_volumetric_speed") or "15")
                    dens = str(b.get("density") or "1.24")
                    disp = name if name.lower().startswith(brand.lower() + " ") else f"{brand} {name}".strip()
                    orca_json = {
                        "type": "filament", "name": disp, "filament_settings_id": [disp],
                        "from": "User", "instantiation": "true",
                        "inherits": f"Creality Generic {inh_t}", "filament_id": pid,
                        "compatible_printers": [],
                        "filament_type": [base_t], "filament_vendor": [brand],
                        "nozzle_temperature": [noz], "nozzle_temperature_initial_layer": [ini],
                        "textured_plate_temp": [bed], "textured_plate_temp_initial_layer": [bed],
                        "hot_plate_temp": [bed], "hot_plate_temp_initial_layer": [bed],
                        "filament_max_volumetric_speed": [mvol], "filament_density": [dens],
                        "version": "2.2.0.0"
                    }
                    safe_fn = re.sub(r'[\\/:*?"<>|]+', "_", f"{disp} ({pid}).json")
                    arc_path = "filament/" + safe_fn
                    zf.writestr(arc_path, json.dumps(orca_json, indent=2, ensure_ascii=False))
                    exported_paths.append(arc_path)
                zf.writestr("bundle_structure.json", json.dumps({"version": "2.2.0.0", "filament": exported_paths}, indent=2))
            zbytes = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="OrcaSlicer_K1C_Filaments.zip"')
            self.send_header("Content-Length", str(len(zbytes)))
            self.end_headers()
            self.wfile.write(zbytes)
            return
        if p == "/api/download_export_bat":
            host = (self.headers.get("Host") or "").partition(":").__getitem__(0).strip() or "127.0.0.1"
            from urllib.parse import parse_qs
            ql = (parse_qs(urlparse(self.path).query).get("lang", [""])[0] or "").strip().lower()
            sc = load_settings()
            el = ql if ql and ql != "auto" else (str(sc.get("lang") or "").strip().lower() or "auto")
            with open(os.path.join(WEB_ROOT, "Get_Orca_Filaments.bat"), "r", encoding="utf-8") as f:
                bat = f.read().replace("__IP__", host).replace("__ORCA_PATH__", str(sc.get("orca_path") or "").replace('"', '')).replace("__LANG__", el).replace("\n", "\r\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="Get_Orca_Filaments.bat"')
            self.send_header("Content-Length", str(len(bat)))
            self.end_headers()
            self.wfile.write(bat)
            return
        if p == "/api/download_bat":
            host = (self.headers.get("Host") or "").partition(":").__getitem__(0).strip() or "127.0.0.1"
            with open(os.path.join(WEB_ROOT, "Send_Filament_to_K1C.bat"), "r", encoding="utf-8") as f:
                bat = f.read().replace("__IP__", host).replace("__ALLOW_CF__", "1" if load_settings().get("allow_cf") else "0").replace("__ALLOW_GLOW__", "1" if load_settings().get("allow_glow") else "0").replace("__ALLOW_SOFT__", "1" if load_settings().get("allow_soft") else "0").replace("__ORCA_PATH__", str(load_settings().get("orca_path") or "").replace("\"", "")).replace("\n", "\r\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="Send_Filament_to_K1C.bat"')
            self.send_header("Content-Length", str(len(bat)))
            self.end_headers()
            self.wfile.write(bat)
            return
        if p == "/api/export":
            import shutil, gc
            sz = os.path.getsize(DB_PATH)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Disposition", 'attachment; filename="material_database.json"')
            self.send_header("Content-Length", str(sz))
            self.end_headers()
            with open(DB_PATH, "rb") as f:
                shutil.copyfileobj(f, self.wfile, length=16384)
            gc.collect()
            return
        if p == "/i18n.js":
            js_p = os.path.join(WEB_ROOT, "i18n.js")
            raw_js = open(js_p, "rb").read() if os.path.exists(js_p) else b""
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw_js)))
            self.end_headers()
            self.wfile.write(raw_js)
            return
        if p == "/api/ui_lang":
            langs = {}
            try:
                con = sqlite3.connect("/usr/data/printer_data/database/moonraker-sql.db")
                for ns, k, field in (("mainsail", "general", "language"), ("fluidd", "uiSettings", "locale")):
                    row = con.execute("SELECT value FROM namespace_store WHERE namespace=? AND key=?", (ns, k)).fetchone()
                    if row and row is not None:
                        raw = row.decode("utf-8", errors="ignore") if isinstance(row, (bytes, bytearray)) else str(row)
                        m = _re.search(r'"' + field + r'"\s*:\s*"([a-zA-Z_-]+)"', raw)
                        if m:
                            langs[ns] = m.group(1)
                con.close()
            except Exception:
                pass
            self._send_json(200, {"ok": True, "lang": langs.get("mainsail") or langs.get("fluidd") or "", **langs})
            return
        _gp = urlparse(self.path).path
        if _gp.startswith(("/server/", "/printer/", "/access/", "/machine/")) or _gp in ("/api/version", "/api/server", "/api/printer"):
            try:
                _mr_url = f"http://{K1C_IP}:{K1C_MR_PORT}{self.path}"
                with _ureq.urlopen(_mr_url, timeout=10.0) as _resp:
                    _raw = _resp.read()
                    _ct = _resp.headers.get("Content-Type", "application/json")
                    self.send_response(_resp.status)
                    self.send_header("Content-Type", _ct)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Content-Length", str(len(_raw)))
                    self.end_headers()
                    self.wfile.write(_raw)
            except Exception as _e:
                self._send_json(502, {"error": str(_e)})
            return
        idx = os.path.join(WEB_ROOT, "index.html")
        with open(idx, "rb") as f: html = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def do_POST(self):
        _pp = urlparse(self.path).path
        if _pp == "/ext/retract":
            host = get_ext_rfid_host()
            res = {"ok": False, "skipped": True}
            if host:
                try:
                    url = f"http://{host}/lll/cmd"
                    with _ureq.urlopen(_ureq.Request(url, data=b"cmd=retract", headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST"), timeout=0.8) as _r:
                        res = {"ok": True, "status": _r.status}
                except Exception as _e:
                    res = {"ok": False, "error": str(_e)}
            body = json.dumps(res).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if _pp in ("/server/files/upload", "/api/files/local"):
            _forward_upload_no_autoprint(self, _pp)
            return
        if _pp.startswith("/api/files/local/"):
            from urllib.parse import unquote
            fn_rel = unquote(_pp[len("/api/files/local/"):]).lstrip("/")
            cl = int(self.headers.get("Content-Length", "0") or "0")
            raw_b = self.rfile.read(cl) if cl > 0 else b"{}"
            try:
                jb = json.loads(raw_b.decode("utf-8", "ignore") or "{}")
            except Exception:
                jb = {}
            if jb.get("command") == "select" and jb.get("print"):
                m_ok, m_cmds = _PENDING_UPLOAD_CMDS.get(os.path.basename(fn_rel), (True, []))
                if _PENDING_ORCA_PRINT.get("enabled", True) or (not m_ok):
                    _PENDING_ORCA_PRINT["filename"] = fn_rel
                else:
                    _cfs_wait_meta_and_start(fn_rel, m_cmds)
                self._send_json(204, {})
                return
        if _pp == "/cfs-gate/clear":
            _PENDING_ORCA_PRINT["filename"] = ""
            self._send_json(200, {"ok": True})
            return
        if _pp == "/cfs-gate/enabled":
            cl = int(self.headers.get("Content-Length", "0") or "0")
            body = json.loads(self.rfile.read(cl).decode("utf-8") or "{}")
            mode = body.get("mode")
            if mode not in _GATE_MODES:
                mode = "always" if body.get("enabled", True) else "mismatch"
            _PENDING_ORCA_PRINT["mode"] = mode
            _PENDING_ORCA_PRINT["enabled"] = mode == "always"
            _save_gate_mode(mode)
            self._send_json(200, {"ok": True, "mode": mode, "enabled": _PENDING_ORCA_PRINT["enabled"]})
            return
        p = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        try:
            data = load_db()
            items = data.get("result", {}).get("list", [])
            tpl = next((i for i in items if i.get("base", {}).get("id") == "01001"), items[0] if items else None)
            if p == "/api/save":
                pid = str(body.get("id", "")).strip()
                raw_mtype = str(body.get("type", "PLA")).strip() or "PLA"
                if not pid:
                    pid = _next_custom_id(raw_mtype, items)
                odb = load_orca_db()
                orca_in = body.get("orca") if isinstance(body.get("orca"), dict) else {}
                merged_orca = normalize_orca_settings(raw_mtype, {**odb.get(pid, {}), **orca_in})
                merged_orca["nozzle_temperature"] = str(body.get("nozzle_temp", merged_orca.get("nozzle_temperature", 215)))
                merged_orca["nozzle_temperature_initial_layer"] = str(body.get("nozzle_init", merged_orca.get("nozzle_temperature_initial_layer", 215)))
                merged_orca["textured_plate_temp"] = str(body.get("bed_temp", merged_orca.get("textured_plate_temp", 60)))
                merged_orca["textured_plate_temp_initial_layer"] = merged_orca["textured_plate_temp"]
                merged_orca["filament_max_volumetric_speed"] = str(body.get("max_vol", merged_orca.get("filament_max_volumetric_speed", 15)))
                if body.get("density") not in (None, ""):
                    merged_orca["filament_density"] = str(body.get("density"))
                raw_col = str(body.get("color") if "color" in body else (merged_orca.get("default_filament_colour") or "")).strip().upper()
                if raw_col:
                    if not raw_col.startswith("#"):
                        raw_col = "#" + raw_col
                    if len(raw_col) == 7:
                        raw_col += "FF"
                    merged_orca["default_filament_colour"] = raw_col
                else:
                    merged_orca.pop("default_filament_colour", None)
                odb[pid] = merged_orca
                save_orca_db(odb)
                dens_v = float(merged_orca.get("filament_density") or 1.24)
                entry = build_entry(tpl, pid, (body.get("brand") or "").strip() or "Custom", (body.get("name") or "").strip() or raw_mtype, _normalize_base_mtype(raw_mtype),
                                    merged_orca["nozzle_temperature"], merged_orca["nozzle_temperature_initial_layer"], merged_orca["textured_plate_temp"],
                                    merged_orca["filament_max_volumetric_speed"], dens_v, body.get("dry_temp",55), body.get("dry_time",6))
                if merged_orca.get("pressure_advance") not in (None, "", "nil"):
                    entry["kvParam"]["pressure_advance"] = str(merged_orca["pressure_advance"])
                for idx, it in enumerate(items):
                    if str(it.get("base", {}).get("id", "")) == pid:
                        items[idx] = entry; break
                else:
                    items.append(entry)
                save_db(data)
                mark_pending((pid,))
                cfg_s = load_settings()
                if cfg_s.get("spoolman_mode") in ("autopush", "autosync"):
                    def _bg_sm_save(_pid=pid):
                        try:
                            if spoolman_online_status().get("online"):
                                sync_to_spoolman([_pid])
                        except Exception:
                            pass
                    threading.Timer(1.5, _bg_sm_save).start()
                self._send_json(200, {"ok": True, "id": pid, "spoolman": {"queued": True}})
            elif p == "/api/delete":
                pid = str(body.get("id", "")).strip()
                if not (_is_custom_id(pid)):
                    self._send_json(400, {"ok": False, "error": "Stock entries are protected."}); return
                target = next((i for i in items if str(i.get("base", {}).get("id", "")) == pid), None)
                data["result"]["list"] = [i for i in items if str(i.get("base", {}).get("id", "")) != pid]
                save_db(data)
                sm_res = None
                if body.get("delete_spoolman") and target and spoolman_online_status().get("online"):
                    try:
                        tb, tkv = target.get("base", {}), target.get("kvParam", {})
                        br = str(tb.get("brand") or tkv.get("filament_vendor") or "Generic").strip()
                        nm = str(tb.get("name") or "PLA").strip()
                        sm_res = delete_from_spoolman(br, nm, pid)
                    except Exception as _sme:
                        sm_res = {"error": str(_sme)}
                self._send_json(200, {"ok": True, "spoolman": sm_res})
            elif p == "/api/revert":
                rev_pid = str(body.get("id", "")).strip()
                if rev_pid and os.path.exists(ORCA_BAK_PATH):
                    try:
                        obak = json.load(open(ORCA_BAK_PATH, "r", encoding="utf-8"))
                        ocur = load_orca_db()
                        if rev_pid in obak: ocur[rev_pid] = obak[rev_pid]
                        else: ocur.pop(rev_pid, None)
                        tmp_o = ORCA_DB_PATH + ".tmp"
                        with open(tmp_o, "w", encoding="utf-8") as f: json.dump(ocur, f, ensure_ascii=False, indent=2)
                        os.replace(tmp_o, ORCA_DB_PATH)
                    except Exception: pass
                pid = str(body.get("id", "")).strip()
                snap = _load_active_snapshot()
                if pid in snap:
                    orig_item = json.loads(snap[pid])
                    replaced = False
                    for idx, it in enumerate(items):
                        if str((it.get("base") or {}).get("id", "")).strip() == pid:
                            items[idx] = orig_item
                            replaced = True
                            break
                    if not replaced:
                        items.append(orig_item)
                else:
                    data["result"]["list"] = [i for i in items if str((i.get("base") or {}).get("id", "")).strip() != pid]
                save_db(data)
                cur = get_pending()
                cur.discard(pid)
                keep_q = bool(cur) and _get_auto_restart_queued()
                with open(PENDING_FILE, "w", encoding="utf-8") as f:
                    json.dump({"ids": sorted(cur), "auto_restart_queued": keep_q}, f)
                self._send_json(200, {"ok": True})
            elif p == "/api/import_pack7":
                sel_ids = [str(x) for x in (body.get("ids") or [r[0] for r in PRESET_PACK_7])]
                existing = {str(i.get("base", {}).get("id", "")) for i in items}
                added = sum(1 for r in PRESET_PACK_7 if r[0] in sel_ids and r[0] not in existing and not items.append(build_entry(tpl, *r)))
                save_db(data)
                mark_pending(sel_ids)
                sm_res = None
                if load_settings().get("spoolman_mode") in ("autopush", "autosync") and spoolman_online_status().get("online"):
                    try:
                        sm_res = sync_to_spoolman(sel_ids)
                    except Exception as _sme:
                        sm_res = {"error": str(_sme)}
                self._send_json(200, {"ok": True, "added": added, "spoolman": sm_res})
            elif p == "/api/orca_net_write":
                st = load_settings()
                nd = (st.get("orca_net_dir") or "").strip()
                if not nd or not os.path.isdir(nd):
                    self._send_json(400, {"ok": False, "error": "Network directory not available"})
                    return
                written = 0
                for item in (body.get("files") or []):
                    fn = os.path.basename(str(item.get("filename") or "").strip())
                    if not fn.endswith(".json"):
                        continue
                    fp = os.path.join(nd, fn)
                    with open(fp, "w", encoding="utf-8", newline="\n") as f:
                        f.write(str(item.get("content") or ""))
                    inf = fp[:-5] + ".info"
                    if not os.path.exists(inf):
                        with open(inf, "w", encoding="utf-8", newline="\n") as f:
                            f.write("sync_info = \nuser_id = \nsetting_id = \nbase_id = \nupdated_time = 0\n")
                    written += 1
                self._send_json(200, {"ok": True, "written": written})
                return
            elif p == "/api/import_orca":
                files = body.get("files", [])
                cfg_s = load_settings()
                allow_cf = bool(body.get("allow_cf", False)) and bool(cfg_s.get("allow_cf", False))
                allow_glow = bool(body.get("allow_glow", False)) and bool(cfg_s.get("allow_glow", False))
                allow_soft = bool(body.get("allow_soft", False)) and bool(cfg_s.get("allow_soft", False))
                added, updated, skipped_cf, changed_ids = 0, 0, [], []
                def val(d, k, default):
                    v = d.get(k, default)
                    return next(iter(v)) if isinstance(v, list) and v else (v if v not in (None, "") else default)
                for raw_f in files:
                    try:
                        cfg = json.loads(raw_f) if isinstance(raw_f, str) else raw_f
                    except Exception:
                        continue
                    raw_name = str(val(cfg, "name", "")).partition("@").__getitem__(0).strip()
                    inh = str(val(cfg, "inherits", "")).partition("@").__getitem__(0).strip()
                    probe = f"{val(cfg, 'filament_type', '')} {raw_name} {inh}".upper()
                    if False:
                        pass
                    mtype = str(val(cfg, "filament_type", "")).strip()
                    if not mtype:
                        for cand in ("PLA-CF", "PETG-CF", "PA-CF", "ASA", "ABS", "PETG", "TPU", "PA", "PC", "PLA"):
                            if cand in probe:
                                mtype = cand
                                break
                        else:
                            mtype = "PLA"
                    brand = str(val(cfg, "filament_vendor", "")).strip()
                    if not brand:
                        for known in ("Creality", "Sunlu", "Jayo", "Eryone", "eSun", "Bambu", "Polymaker", "Prusament", "Anycubic", "Elegoo"):
                            if known.lower() in f"{raw_name} {inh}".lower():
                                brand = known
                                break
                        else:
                            brand = "Custom"
                    full_name = raw_name or mtype
                    if full_name.lower().startswith(brand.lower() + " "):
                        full_name = full_name[len(brand)+1:].strip()
                    m_id = re.search(r"\s*\((\d{5})\)\s*$", full_name)
                    hint_id = m_id.group(1) if m_id else str(val(cfg, "filament_id", "")).strip()
                    full_name = re.sub(r"\s*\(\d{5}\)\s*$", "", full_name).strip()
                    t_noz = val(cfg, "nozzle_temperature", "220")
                    t_ini = val(cfg, "nozzle_temperature_initial_layer", t_noz)
                    t_bed = val(cfg, "textured_plate_temp", val(cfg, "hot_plate_temp", "60"))
                    mvol = val(cfg, "filament_max_volumetric_speed", "15")
                    dens = val(cfg, "filament_density", "1.24")
                    dry_t = 80 if "ABS" in mtype.upper() or "ASA" in mtype.upper() else (65 if "PETG" in mtype.upper() else 50)
                    match = next((it for it in items if hint_id and str(it.get("base",{}).get("id","")) == hint_id), None) or next((it for it in items if _is_custom_id(it.get("base", {}).get("id", "")) and it["base"].get("brand","").lower() == brand.lower() and it["base"].get("name","").lower() == full_name.lower()), None)
                    odb = load_orca_db()
                    if match:
                        pid = str(match["base"]["id"])
                        idx = items.index(match)
                        odb[pid] = normalize_orca_settings(mtype, {**odb.get(pid, {}), **cfg})
                        save_orca_db(odb)
                        new_entry = build_entry(tpl, pid, brand, full_name, _normalize_base_mtype(mtype), t_noz, t_ini, t_bed, mvol, dens, dry_t, 6)
                        if new_entry != match:
                            items[idx] = new_entry
                            updated += 1
                            changed_ids.append(str(pid))
                    else:
                        pid = str(_next_custom_id(mtype, items))
                        odb[pid] = normalize_orca_settings(mtype, cfg)
                        save_orca_db(odb)
                        items.append(build_entry(tpl, pid, brand, full_name, _normalize_base_mtype(mtype), t_noz, t_ini, t_bed, mvol, dens, dry_t, 6))
                        added += 1
                        changed_ids.append(str(pid))
                if changed_ids:
                    save_db(data)
                    mark_pending(tuple(changed_ids))
                cust_ids = [str(i.get("base", {}).get("id", "")) for i in items if _is_custom_id(i.get("base", {}).get("id", ""))]
                sm_res = None
                if load_settings().get("spoolman_mode") in ("autopush", "autosync") and spoolman_online_status().get("online"):
                    try:
                        sm_res = sync_to_spoolman(cust_ids)
                    except Exception as _sme:
                        sm_res = {"error": str(_sme)}
                self._send_json(200, {"ok": True, "added": added, "updated": updated, "skipped_cf": skipped_cf, "spoolman": sm_res})
            elif p == "/api/restart_cfs":
                if _is_printer_busy():
                    if load_settings().get("auto_restart_cfs", True):
                        _set_auto_restart_queued(True)
                        self._send_json(200, {"ok": True, "status": "queued"})
                    else:
                        self._send_json(200, {"ok": False, "status": "busy", "error": "Printer is busy – restart blocked until print finishes."})
                    return
                _restart_nexusp_now()
                self._send_json(200, {"ok": True, "status": "restarted"})
                return
            elif p == "/api/ext_spool":
                cur = _load_ext_spool()
                sid = int(body.get("spool_id") or 0)
                if sid == 0 and int(cur.get("spool_id") or 0) != 0 and _is_lll_plus_detected():
                    self._send_json(200, {"ok": True, "ext_spool": cur, "held_by_lll": True})
                else:
                    st = {"spool_id": sid, "prev_spool_id": int(cur.get("spool_id") or 0) if sid == 0 else 0, "brand": str(body.get("brand") or ""), "type": str(body.get("type") or ""), "name": str(body.get("name") or ""), "color": str(body.get("color") or ""), "rem_g": float(body.get("rem_g") or 0), "updated_at": time.time() if sid != 0 else 0}
                    _save_ext_spool(st)
                    self._send_json(200, {"ok": True, "ext_spool": st})
            elif p == "/api/settings":
                s = save_settings(body.get("settings", body)); ensure_moonraker_spoolman(s); self._send_json(200, {"ok": True, "settings": s})
            elif p == "/api/spoolman_slots":
                if "slot_map" in body:
                    sc = load_settings(); sc["spoolman_slot_map"] = body.get("slot_map") or {}; save_settings(sc)
                self._send_json(200, get_spoolman_slots_state())
            elif p == "/api/spoolman_status":
                self._send_json(200, {"ok": True, **spoolman_online_status(body)})
            elif p == "/api/spoolman_test":
                info = _sm_req(_sm_url(load_settings(), body), "/info")
                self._send_json(200, {"ok": True, "version": info.get("version", "ok")})
            elif p == "/api/spoolman_import_preview":
                self._send_json(200, {"ok": True, "items": spoolman_import_preview(body)})
            elif p == "/api/spoolman_import":
                self._send_json(200, {"ok": True, **import_from_spoolman(body.get("sm_ids"), body)})
            elif p == "/api/spoolman_preview":
                self._send_json(200, {"ok": True, "items": spoolman_preview(body)})
            elif p == "/api/spoolman_sync":
                res = full_sync_spoolman(body) if body.get("full_sync") else sync_to_spoolman(body.get("ids"), body)
                self._send_json(200, {"ok": True, **res})
            elif p == "/api/restore_backup":
                shutil.copy2(BACKUP_PATH, DB_PATH)
                self._send_json(200, {"ok": True})
        except Exception as e:
            self._send_json(500, {"ok": False, "error": str(e)})


MOONRAKER_CONF = "/usr/data/printer_data/config/moonraker.conf"
SM_QUEUE_PATH = os.path.join(WEB_ROOT, "spoolman_queue.json")

def _load_sm_queue():
    try:
        return json.load(open(SM_QUEUE_PATH)) if os.path.exists(SM_QUEUE_PATH) else {}
    except Exception:
        return {}

def _save_sm_queue(q):
    try:
        open(SM_QUEUE_PATH, "w").write(json.dumps(q, indent=2))
    except Exception:
        pass

def ensure_moonraker_spoolman(cfg=None):
    cfg = cfg or load_settings()
    mr_base = f"http://{K1C_IP}:{K1C_MR_PORT}"
    h = str(cfg.get("spoolman_host") or "").strip().replace("http://","").replace("https://","").split("/")[0].strip()
    pt = str(cfg.get("spoolman_port") or 7912).strip()
    if ":" in h: h, pt = h.rsplit(":", 1)
    try:
        with _ureq.urlopen(f"{mr_base}/server/files/config/moonraker.conf", timeout=5) as r:
            txt = r.read().decode("utf-8")
    except Exception:
        return
    if not h:
        ntxt = _re.sub(r"\n?\[spoolman\][\s\S]*?(?=\n\[|$)", "", txt).rstrip() + "\n"
    else:
        blk = f"[spoolman]\nserver: http://{h}:{pt}\nsync_rate: 5"
        ntxt = _re.sub(r"\[spoolman\][\s\S]*?(?=\n\[|$)", blk, txt, 1) if "[spoolman]" in txt else txt.rstrip() + "\n\n" + blk + "\n"
    if ntxt != txt:
        boundary = "----CFSCompanionSpoolmanSync"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"root\"\r\n\r\nconfig\r\n",
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"moonraker.conf\"\r\nContent-Type: text/plain\r\n\r\n{ntxt}\r\n",
            f"--{boundary}--\r\n",
        ]
        body = "".join(parts).encode("utf-8")
        try:
            req = _ureq.Request(
                f"{mr_base}/server/files/upload",
                data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            _ureq.urlopen(req, timeout=8).read()
            _ureq.urlopen(_ureq.Request(f"{mr_base}/server/restart", data=b"{}", method="POST"), timeout=3).read()
        except Exception:
            pass


def _auto_match_spool_for_slot(sl, spools):
    if not spools:
        return None
    raw_rfid = str(sl.get("rfid") or "").strip().upper()
    sl_sn = raw_rfid[28:34] if len(raw_rfid) >= 34 else ""
    sl_res = raw_rfid[34:40] if len(raw_rfid) >= 40 else ""
    # 0a. Selbst geschriebener Tag mit direkter Spoolman-Signatur (534D00)
    if sl_res == "534D00" and sl_sn.isdigit():
        sm_sid = int(sl_sn)
        if any(sp.get("id") == sm_sid for sp in spools):
            return sm_sid
    # 0b. Original-Creality-Tag: Eindeutige Zuordnung ueber Tag-Seriennummer in Spoolman lot_nr
    if sl_sn and sl_sn != "000000" and sl_res != "534D00":
        for sp in spools:
            lot = str(sp.get("lot_nr") or "").strip().upper()
            com = str(sp.get("comment") or "").upper()
            if lot == sl_sn or f"SN:{sl_sn}" in com or f"SERIAL:{sl_sn}" in com:
                return sp.get("id")
    sl_id = str(sl.get("id") or sl.get("material_id") or "").strip()
    sl_type = _re.sub(r"[^A-Z0-9]", "", str(sl.get("type") or "").upper())
    sl_brand = str(sl.get("brand") or sl.get("vender") or "").strip().lower()
    sl_col = _cfs_color_to_hex("" if sl.get("color") is None else sl.get("color"))
    def _pick_best(lst):
        if not lst:
            return None
        if sl_brand and sl_brand != "generic":
            b_hit = [x for x in lst if sl_brand in str(((x.get("filament") or {}).get("vendor") or {}).get("name") or "").lower()]
            if b_hit:
                lst = b_hit
        used_first = [x for x in lst if float(x.get("used_weight") or 0) > 0 and float(x.get("remaining_weight") or 0) > 5]
        chosen = next(iter(used_first)) if used_first else next(iter(lst))
        return chosen.get("id")
    # 1. Treffer über Lot-Nr / Spulen- oder Filament-Kommentar mit Creality-Material-ID + Farbe
    if sl_id:
        id_hits = []
        for sp in spools:
            lot = str(sp.get("lot_nr") or "")
            com = str(sp.get("comment") or "")
            f_com = str(((sp.get("filament") or {}).get("comment")) or "")
            all_meta = f"{lot} {com} {f_com}"
            if sl_id in all_meta or f"#{sl_id}" in all_meta or f"id:{sl_id}" in all_meta.lower():
                if not sl_col or not sp.get("_hex") or sp.get("_hex") == sl_col:
                    id_hits.append(sp)
        best_id = _pick_best(id_hits)
        if best_id is not None:
            return best_id
    # 2. Treffer über Materialtyp + Farbe + Hersteller
    cands = []
    for sp in spools:
        f = sp.get("filament") or {}
        ft = _re.sub(r"[^A-Z0-9]", "", str(f.get("material") or f.get("name") or "").upper())
        if sl_type and ft and (sl_type in ft or ft in sl_type):
            cands.append(sp)
    if sl_col:
        exact = [sp for sp in cands if sp.get("_hex") == sl_col]
        if exact:
            return _pick_best(exact)
        def _rgb(h): return (int(h[0:2],16), int(h[2:4],16), int(h[4:6],16)) if len(h)==6 else None
        a = _rgb(sl_col)
        if a:
            near = []
            for sp in cands:
                b = _rgb(sp.get("_hex") or "")
                if b and abs(a[0]-b[0])<=22 and abs(a[1]-b[1])<=22 and abs(a[2]-b[2])<=22:
                    near.append(sp)
            if near:
                return _pick_best(near)
    return _pick_best(cands) if len(cands) == 1 else None

def _fetch_enriched_spools(cfg):
    out = []
    for sp in _sm_req(_sm_url(cfg), "/spool"):
        if sp.get("archived"):
            continue
        f = sp.get("filament") or {}
        sp["_hex"] = _cfs_color_to_hex(f.get("color_hex") or "")
        out.append(sp)
    return out

EXT_SPOOL_FILE = os.path.join(WEB_ROOT, "ext_spool_state.json")
def _load_cfs_box_slots():
    try:
        raw = _k1c_get_box_info()
        if not raw:
            return []
        lst = ((raw.get("T1") or {}).get("list")) or []
        letters = ["1A", "1B", "1C", "1D"]
        out = []
        for idx, item in enumerate(lst[:4]):
            lbl = letters[idx]
            en = int(item.get("enable") or 0) == 1
            t = str(item.get("type") or "").strip().upper()
            has_mat = en and t not in ("", "NONE", "-1")
            c_int = int(item.get("color") or 0)
            c_hex = f"#{c_int & 0xFFFFFF:06x}" if has_mat else "#64748b"
            pct = float(item.get("percent") or 0)
            rem_g = round((pct / 100.0) * 1000.0) if (has_mat and pct > 0) else 0
            tlen = float(item.get("total_len") or 330)
            used_len = round(((100.0 - pct) / 100.0) * tlen) if (has_mat and tlen > 0) else 0
            out.append({
                "slot": lbl, "display_label": "Channel " + lbl, "is_holder": False, "box_id": 1,
                "material_index": idx, "state": 1 if has_mat else 0,
                "status": "Ready" if has_mat else "Empty",
                "present": False, "selected": False,
                "rfid": str(item.get("vender") or ""),
                "spool_id": 0, "remaining_weight": rem_g,
                "type": t if has_mat else "Empty",
                "name": str(item.get("name") or "") if has_mat else "",
                "vendor": str(item.get("brand") or "") if has_mat else "",
                "manufacturer": str(item.get("brand") or "") if has_mat else "",
                "material_db_id": str(item.get("material_id") or "") if has_mat else "",
                "color": c_hex, "temp_min": 0, "temp_max": 0,
                "used_material_length": used_len, "raw": item
            })
        return out
    except Exception:
        return []

def _load_ext_spool():
    try:
        if os.path.exists(EXT_SPOOL_FILE):
            with open(EXT_SPOOL_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {"spool_id": 0, "brand": "", "type": "", "color": "", "rem_g": 0}

def _is_lll_plus_detected():
    for port in (7126,):
        try:
            qr = _ureq.urlopen(f"http://{K1C_IP}:{K1C_MR_PORT}/printer/objects/query?filament_switch_sensor%20lll_plus_sensor", timeout=1.5)
            qd = json.loads(qr.read().decode("utf-8", "ignore"))
            st = (((qd.get("result") or {}).get("status") or {}).get("filament_switch_sensor lll_plus_sensor") or {})
            if "filament_detected" in st:
                return bool(st.get("filament_detected"))
        except Exception:
            pass
    return False

def _save_ext_spool(st):
    with open(EXT_SPOOL_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f)
    sid = int(st.get("spool_id") or 0)
    try:
        cfg = load_settings()
        u = _sm_url(cfg)
        if sid > 0:
            _sm_req(u, f"/spool/{sid}", "PATCH", {"location": "Externer Halter"})
        else:
            prev = int(st.get("prev_spool_id") or 0)
            if prev > 0:
                _sm_req(u, f"/spool/{prev}", "PATCH", {"location": "Regal"})
    except Exception:
        pass

def get_spoolman_slots_state():
    cfg = load_settings()
    smap = cfg.get("spoolman_slot_map") or {}
    slots, spools = [], []
    try:
        raw = _k1c_get_box_info()
        for bid in sorted(raw):
            bn = bid.lstrip("T") or "1"
            for i, sl in enumerate(raw.get(bid, {}).get("list", [])):
                sid = f"{bn}{chr(65+i)}"
                slots.append({"slot": sid, "type": str(sl.get("type") or ""), "color": "#" + (_cfs_color_to_hex(sl.get("color")) or "9CA3AF")})
    except Exception: pass
    try:
        raw_spools = _fetch_enriched_spools(cfg)
        for sp in raw_spools:
            f = sp.get("filament") or {}
            rem = sp.get("remaining_weight")
            rem_s = f" ({int(round(rem))}g)" if isinstance(rem, (int, float)) else ""
            loc = str(sp.get("location") or f.get("location") or "").strip()
            loc_s = f" [{loc}]" if loc else ""
            spools.append({"id": sp.get("id"), "label": f"#{sp.get('id')} {(f.get('vendor') or {}).get('name','')} {f.get('name','')}{rem_s}{loc_s}".strip()})
        raw_box = _k1c_get_box_info()
        for s_item in slots:
            sid = s_item["slot"]
            if smap.get(sid):
                s_item["resolved_id"] = smap[sid]
                s_item["mode"] = "manual"
            else:
                bn = sid[:-1]
                idx = ord(sid[-1]) - 65
                sl_obj = (raw_box.get("T" + bn) or raw_box.get(bn) or {}).get("list", [])
                sl_d = sl_obj[idx] if 0 <= idx < len(sl_obj) else {}
                aid = _auto_match_spool_for_slot(sl_d, raw_spools) if sl_d.get("enable") == 1 else None
                s_item["resolved_id"] = aid or ""
                s_item["mode"] = "auto" if aid else "none"
                rid_str = str(s_item.get("resolved_id") or "")
                if rid_str.isdigit():
                    sp_obj = next((x for x in raw_spools if str(x.get("id")) == rid_str), None)
                    if sp_obj:
                        s_item["remaining_weight"] = sp_obj.get("remaining_weight")
                        s_item["initial_weight"] = sp_obj.get("initial_weight")
    except Exception as e:
        return {"ok": True, "slots": slots, "spools": [], "slot_map": smap, "queued": _load_sm_queue(), "error": str(e)}
    return {"ok": True, "slots": slots, "spools": spools, "slot_map": smap, "queued": _load_sm_queue()}

def _active_slot():
    try:
        raw = _k1c_get_box_info()
        for bid in sorted(raw):
            bn, bd = bid.lstrip("T") or "1", raw.get(bid) or {}
            fil = str(bd.get("filament") or "").strip().upper()
            if fil in ("A", "B", "C", "D"): return f"{bn}{fil}"
            ci = bd.get("current_slot")
            if isinstance(ci, int) and 0 <= ci < 4: return f"{bn}{chr(65+ci)}"
            for i, sl in enumerate(bd.get("list", [])):
                if sl.get("in_use") == 1 or sl.get("state") in (2, "2"): return f"{bn}{chr(65+i)}"
    except Exception: pass
    return None

def _flush_q(cfg):
    q = _load_sm_queue()
    if not q: return
    try:
        u = _sm_url(cfg)
        for k, mm in list(q.items()):
            if float(mm) > 0.1: _sm_req(u, f"/spool/{k}/use", "PUT", {"use_length": round(float(mm), 2)})
            del q[k]
        _save_sm_queue(q)
    except Exception: pass

def _sync_spool_locations(cfg, st_now, raw_spools, last_loc):
    try:
        u = _sm_url(cfg)
        def_loc = str(cfg.get("default_spool_location") or "Regal").strip() or "Regal"
        active_by_id = {}
        for s in st_now.get("slots", []):
            rid = str(s.get("resolved_id") or "").strip()
            if rid.isdigit():
                active_by_id[rid] = f"CFS-C {s.get('slot')}"
        for sp in raw_spools:
            sid = str(sp.get("id") or "").strip()
            if not sid.isdigit():
                continue
            cur_loc = str(sp.get("location") or "").strip()
            target = active_by_id.get(sid)
            if target:
                if cur_loc != target and last_loc.get(sid) != target:
                    _sm_req(u, f"/spool/{sid}", "PATCH", {"location": target})
                    last_loc[sid] = target
            elif cur_loc.startswith("CFS-C ") and last_loc.get(sid) != def_loc:
                _sm_req(u, f"/spool/{sid}", "PATCH", {"location": def_loc})
                last_loc[sid] = def_loc
    except Exception:
        pass

EXT_SPOOL_TIMEOUT = 25.0
def _check_ext_spool_expiry(lll_det, lll_off_since):
    st = _load_ext_spool()
    sid = int(st.get("spool_id") or 0)
    if sid == 0:
        return
    if lll_det:
        if float(st.get("updated_at") or 0) != 0:
            st["updated_at"] = time.time()
            with open(EXT_SPOOL_FILE, "w", encoding="utf-8") as f:
                json.dump(st, f)
        return
    ref_t = max(float(st.get("updated_at") or 0), float(lll_off_since or 0))
    if ref_t <= 0:
        st["updated_at"] = time.time()
        with open(EXT_SPOOL_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f)
        return
    if (time.time() - ref_t) >= EXT_SPOOL_TIMEOUT:
        try:
            esp_ip = get_ext_rfid_host()
            if esp_ip:
                r = _ureq.urlopen(f"http://{esp_ip}/lll/status", timeout=2.0).read().decode("utf-8", "ignore")
                if '"present":true' in r.replace(" ", ""):
                    st["updated_at"] = time.time()
                    with open(EXT_SPOOL_FILE, "w", encoding="utf-8") as f:
                        json.dump(st, f)
                    return
        except Exception:
            pass
        st["updated_at"] = time.time()
        with open(EXT_SPOOL_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f)

def _start_spoolman_slot_watcher():
    def _w():
        ls, lm, lo, last_loc, lll_was_on, lll_off_since, tick = None, None, False, {}, False, 0.0, 0
        while True:
            tick += 1
            try:
                if _get_auto_restart_queued() and not _is_printer_busy():
                    _restart_nexusp_now()
                lll_now = _is_lll_plus_detected()
                if lll_now:
                    lll_was_on = True
                    lll_off_since = 0.0
                elif lll_was_on:
                    lll_was_on = False
                    lll_off_since = time.time()
                _check_ext_spool_expiry(lll_now, lll_off_since)
                cfg = load_settings()
                smap = cfg.get("spoolman_slot_map") or {}
                if cfg.get("spoolman_host"):
                    on = bool(spoolman_online_status(cfg).get("online"))
                    if on and not lo: _flush_q(cfg)
                    lo = on
                    lll_det = lll_now
                    ext_st = _load_ext_spool()
                    ext_sid = int(ext_st.get("spool_id") or 0)
                    sl = None if lll_det else _active_slot()
                    tid = ext_sid if (lll_det and ext_sid > 0) else (int(smap[sl]) if sl and str(smap.get(sl,"")).isdigit() else None)
                    if on:
                        st_now = get_spoolman_slots_state()
                        if sl and not tid:
                            m_sl = next((x for x in st_now.get("slots", []) if x.get("slot") == sl), {})
                            if str(m_sl.get("resolved_id") or "").isdigit():
                                tid = int(m_sl["resolved_id"])
                        if tick % 3 == 1:
                            try:
                                _sync_spool_locations(cfg, st_now, _fetch_enriched_spools(cfg), last_loc)
                            except Exception:
                                pass
                    if tid != ls:
                        r = _ureq.Request(f"http://{K1C_IP}:{K1C_MR_PORT}/server/spoolman/spool_id", data=json.dumps({"spool_id": tid if tid else None}).encode(), method="POST")
                        r.add_header("Content-Type", "application/json")
                        _ureq.urlopen(r, timeout=3).read()
                        ls = tid
                        ls = tid
                    ps = json.loads(_ureq.urlopen(f"http://{K1C_IP}:{K1C_MR_PORT}/printer/objects/query?print_stats", timeout=2).read()).get("result",{}).get("status",{}).get("print_stats",{})
                    cm = float(ps.get("filament_used") or 0)
                    if ps.get("state") == "printing" and cm > 0:
                        if lm is not None and cm > lm and tid and not on:
                            q = _load_sm_queue()
                            q[str(tid)] = round(float(q.get(str(tid), 0)) + (cm - lm), 2)
                            _save_sm_queue(q)
                        lm = cm
                    else:
                        lm = None
                        if on: _flush_q(cfg)
            except Exception: pass
            time.sleep(15)
    threading.Thread(target=_w, daemon=True).start()

def _ensure_presets_on_boot():
    try:
        data = load_db()
        items = data.get("result", {}).get("list", [])
        tpl = next((i for i in items if i.get("base", {}).get("id") == "01001"), items[0] if items else None)
        existing = {str(i.get("base", {}).get("id", "")) for i in items}
        if tpl and any(r[0] not in existing for r in PRESET_PACK_7):
            for r in PRESET_PACK_7:
                if r[0] not in existing:
                    items.append(build_entry(tpl, *r))
            save_db(data)
        else:
            sync_all_targets(data)
    except Exception:
        pass



def _register_vm_url_on_k1c():
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect((K1C_IP, 80))
        my_ip = sock.getsockname()[0]
        sock.close()
        if not my_ip or my_ip.startswith("127."):
            return
        eurl = f"http://{my_ip}:{PORT}"
        req = _ureq.Request(K1C_BRIDGE_URL + "/set_editor_url", data=json.dumps({"editor_url": eurl}).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json")
        _ureq.urlopen(req, timeout=3.0)
    except Exception:
        pass

if __name__ == "__main__":
    threading.Thread(target=_register_vm_url_on_k1c, daemon=True).start()
    _ensure_presets_on_boot()
    _sync_spoolman_nav(load_settings())
    ensure_moonraker_spoolman()
    _start_spoolman_slot_watcher()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
