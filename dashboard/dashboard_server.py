import sysmon
import updater
import printers
import installer
#!/usr/bin/env python3
import http.server, json, os, subprocess

PORT = 8080
HOME = os.path.expanduser("~")
CONFIGS = {
    "system-hub": (f"{HOME}/companion-dashboard/modules.json", "system-hub", "system-hub"),
    "telegram": (f"{HOME}/companions/telegram-bot/config/telegram.conf", "docker", "moonraker-telegram-bot"),
    "mobileraker": (f"{HOME}/companions/mobileraker/mobileraker.conf", "docker", "mobileraker_companion"),
    "obico": (f"{HOME}/moonraker-obico.cfg", "systemd", "moonraker-obico"),
    "octoeverywhere": (f"{HOME}/.octoeverywhere-companion/octoeverywhere.conf", "systemd", "octoeverywhere-companion"),
    "octoapp": (f"{HOME}/companions/octoapp/docker-compose.yml", "docker-compose", "octoapp_companion"),
    "cfs-editor": (f"{HOME}/cfs-material-editor/printer.json", "systemd", "cfs-material-editor"),
    "esp32-ext-rfid": (f"{HOME}/companion-dashboard/esp32_rfid.json", "esp32", "esp32-ext-rfid"),
    "diun": (f"{HOME}/companions/diun/docker-compose.yml", "docker-compose", "diun"),
    "spoolman": (f"{HOME}/companions/spoolman/docker-compose.yml", "docker-compose", "spoolman"),
    "manyfold": (f"{HOME}/companions/manyfold/docker-compose.yml", "docker-compose", "manyfold"),
    "obico-notif": ("__obico_apprise__", "obico-apprise", "obico-server_web_1")
}
SYSTEMD_SVCS = ["moonraker-obico", "octoeverywhere-companion", "oe-remote-agent", "tailscaled", "cfs-material-editor"]

def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


_OBICO_APPRISE_CACHE = None

def get_obico_apprise(force=False):
    global _OBICO_APPRISE_CACHE
    if _OBICO_APPRISE_CACHE is not None and not force:
        return _OBICO_APPRISE_CACHE
    cmd = (
        "docker exec obico-server_web_1 python manage.py shell -c "
        "\"import json; from app.models import NotificationSetting; "
        "s = NotificationSetting.objects.filter(name='apprise').first(); "
        "raw = s.config_json if s else {}; "
        "cfg = json.loads(raw) if isinstance(raw, str) and raw.strip() else (raw or {}); "
        "url = cfg.get('apprise_url', '') if isinstance(cfg, dict) else ''; "
        "print(json.dumps({'apprise_url': url}, indent=2))\""
    )
    out = run(cmd)
    for line in out.splitlines()[::-1]:
        if line.strip().startswith("{"):
            _OBICO_APPRISE_CACHE = out[out.rfind("{"):]
            return _OBICO_APPRISE_CACHE
    return '{\n  "apprise_url": ""\n}'

def set_obico_apprise(content):
    global _OBICO_APPRISE_CACHE
    try:
        data = json.loads(content)
        url = data.get("apprise_url", "").strip()
    except Exception:
        return False
    py = (
        "import json; from app.models import NotificationSetting; "
        "s = NotificationSetting.objects.filter(name='apprise').first(); "
        "raw = s.config_json if s else {}; "
        "was_str = isinstance(raw, str); "
        "cfg = json.loads(raw) if was_str and raw.strip() else (dict(raw or {}) if isinstance(raw, dict) else {}); "
        f"cfg['apprise_url'] = {url!r}; "
        "s.config_json = json.dumps(cfg) if was_str else cfg; "
        "s.save() if s else None; "
        "print('OK')"
    )
    cmd = f'docker exec obico-server_web_1 python manage.py shell -c "{py}"'
    ok = "OK" in run(cmd)
    if ok:
        _OBICO_APPRISE_CACHE = json.dumps({"apprise_url": url}, indent=2)
    return ok

def get_status():
    res = []
    for line in run("sudo docker ps -a --format '{{.Names}}|{{.State}}'").splitlines():
        if "|" in line:
            n, st = line.split("|", 1)
            rp = run(f"sudo docker inspect --format='{{{{.HostConfig.RestartPolicy.Name}}}}' {n} 2>/dev/null")
            res.append({"name": n, "type": "docker", "active": st == "running", "state": st, "enabled": rp != "no"})
    for s in SYSTEMD_SVCS:
        st = run(f"systemctl is-active {s}")
        en = run(f"systemctl is-enabled {s} 2>/dev/null")
        if (st and st != "inactive") or os.path.exists(f"/etc/systemd/system/{s}.service"):
            res.append({"name": s, "type": "systemd", "active": st == "active", "state": st or "inactive", "enabled": en == "enabled"})
    esp_cfg_p = f"{HOME}/companion-dashboard/esp32_rfid.json"
    if os.path.exists(esp_cfg_p):
        try:
            ec = json.load(open(esp_cfg_p))
            ehost = str(ec.get("host", "k1c-ext.local")).strip()
            import urllib.request
            ok = False
            lll_info = {}
            try:
                resp = urllib.request.urlopen(f"http://{ehost}/lll/status", timeout=1.2)
                lll_info = json.loads(resp.read().decode("utf-8"))
                ok = True
            except Exception:
                ok = False
            res.append({
                "name": "esp32-ext-rfid",
                "type": "esp32",
                "active": ok,
                "state": "online" if ok else "offline",
                "enabled": True,
                "host": ehost,
                "paths": ec,
                "lll": lll_info
            })
        except Exception:
            pass
    return res

MODULES_DB = f"{HOME}/companion-dashboard/modules.json"
DEFAULT_MODULES = {
    "printer_ip": "192.168.178.58",
    "printer_port": 7126,
    "printer_cam": 8082,
    "bridge_port": 8089,
    "esp32_host": "192.168.178.196",
    "spoolman_host": "192.168.178.191",
    "spoolman_port": 7912,
    "auto_push_ms": 30000,
    "cfs_enabled": True,
    "ext_spool_enabled": True,
    "lll_plus_enabled": True,
    "spoolman_enabled": True,
    "k1c_ssh_user": "root",
    "k1c_ssh_pass": "creality"
}

def load_modules():
    data = dict(DEFAULT_MODULES)
    if os.path.exists(MODULES_DB):
        try:
            data.update(json.load(open(MODULES_DB, encoding="utf-8")))
        except Exception:
            pass
    if not data.get("esp32_host"):
        try:
            sp_srv = f"{HOME}/cfs-material-editor/server.py"
            if os.path.exists(sp_srv):
                import re as _re
                m = _re.search(r'EXT_RFID_HOST\s*=\s*"([^"]+)"', open(sp_srv, encoding="utf-8").read())
                if m:
                    data["esp32_host"] = m.group(1)
        except Exception:
            pass
    return data

def save_modules_and_sync(new_data):
    cur = load_modules()
    cur.update(new_data or {})
    for bkey in ("cfs_enabled", "ext_spool_enabled", "lll_plus_enabled", "spoolman_enabled"):
        if bkey in cur:
            cur[bkey] = str(cur[bkey]).lower() not in ("false", "0", "no", "off", "")
    os.makedirs(os.path.dirname(MODULES_DB), exist_ok=True)
    json.dump(cur, open(MODULES_DB, "w", encoding="utf-8"), indent=2)
    synced = ["system-hub"]
    vm_ip = run("hostname -I | awk '{print $1}'") or "192.168.178.191"
    plst = printers.load_printers()
    prn_ip = str(cur.get("printer_ip") or (plst[0]["ip"] if plst else "")).strip()
    prn_port = str(cur.get("printer_port") or (plst[0]["port"] if plst else "7126")).strip()
    prn_cam = str(cur.get("printer_cam") or (plst[0]["cam"] if plst else "8082")).strip()
    if prn_ip and plst:
        plst[0]["ip"] = prn_ip
        plst[0]["port"] = prn_port
        plst[0]["cam"] = prn_cam
        printers.save_printers(plst)
        synced.append("printers")
    try:
        ed_prn = f"{HOME}/cfs-material-editor/printer.json"
        if prn_ip:
            json.dump({"printer_ip": prn_ip, "moonraker_port": int(prn_port or 7126), "bridge_port": int(cur.get("bridge_port") or 8089)}, open(ed_prn, "w", encoding="utf-8"), indent=2)
        ed_set = f"{HOME}/cfs-material-editor/settings.json"
        st = json.load(open(ed_set, encoding="utf-8")) if os.path.exists(ed_set) else {}
        if prn_ip:
            st["k1c_ip"] = prn_ip
        if cur.get("spoolman_enabled", True):
            st["spoolman_host"] = str(cur.get("spoolman_host") or st.get("spoolman_host") or vm_ip).strip()
            st["spoolman_port"] = int(cur.get("spoolman_port") or st.get("spoolman_port") or 7912)
        else:
            st["spoolman_host"] = ""
        if cur.get("esp32_host"):
            st["ext_rfid_host"] = str(cur["esp32_host"]).strip()
        json.dump(st, open(ed_set, "w", encoding="utf-8"), indent=2)
        run("sudo systemctl restart cfs-material-editor 2>/dev/null || true")
        synced.append("cfs-material-editor")
    except Exception:
        pass
    try:
        import re as _re
        mr_p = f"{HOME}/companions/mobileraker/mobileraker.conf"
        if prn_ip and os.path.exists(mr_p):
            mtxt = open(mr_p, encoding="utf-8").read()
            mtxt2 = _re.sub(r'(moonraker_uri:\s*ws://)[^:/\s]+(:\d+)?', f'\\g<1>{prn_ip}:{prn_port}', mtxt, count=1)
            mtxt2 = _re.sub(r'(snapshot_uri:\s*http://)[^:/\s]+(:\d+)?', f'\\g<1>{prn_ip}:{prn_cam}', mtxt2, count=1)
            if mtxt2 != mtxt:
                open(mr_p, "w", encoding="utf-8").write(mtxt2)
                run("sudo docker restart mobileraker_companion 2>/dev/null || true")
                synced.append("mobileraker")
        ob_p = f"{HOME}/moonraker-obico.cfg"
        if prn_ip and os.path.exists(ob_p):
            otxt = open(ob_p, encoding="utf-8").read()
            otxt2 = _re.sub(r'(?m)^(\s*host\s*=\s*)\S+', f'\\g<1>{prn_ip}', otxt)
            otxt2 = _re.sub(r'(?m)^(\s*port\s*=\s*)\d+', f'\\g<1>{prn_port}', otxt2)
            otxt2 = _re.sub(r'(snapshot_url\s*=\s*http://)[^:/\s]+(:\d+)?', f'\\g<1>{prn_ip}:{prn_cam}', otxt2)
            if otxt2 != otxt:
                open(ob_p, "w", encoding="utf-8").write(otxt2)
                run("sudo systemctl restart moonraker-obico 2>/dev/null || true")
                synced.append("obico")
        tg_p = f"{HOME}/companions/telegram-bot/config/telegram.conf"
        if prn_ip and os.path.exists(tg_p):
            ttxt = open(tg_p, encoding="utf-8").read()
            ttxt2 = _re.sub(r'(?m)^(\s*host\s*=\s*)\S+', f'\\g<1>{prn_ip}:{prn_port}', ttxt)
            ttxt2 = _re.sub(r'(snapshot_url\s*=\s*http://)[^:/\s]+(:\d+)?', f'\\g<1>{prn_ip}:{prn_cam}', ttxt2)
            if ttxt2 != ttxt:
                open(tg_p, "w", encoding="utf-8").write(ttxt2)
                run("sudo docker restart moonraker-telegram-bot 2>/dev/null || true")
                synced.append("telegram")
        oe_p = f"{HOME}/.octoeverywhere-companion/octoeverywhere.conf"
        if prn_ip and os.path.exists(oe_p):
            etxt = open(oe_p, encoding="utf-8").read()
            etxt2 = _re.sub(r'(?m)^(\s*ip_or_hostname\s*=\s*)\S+', f'\\g<1>{prn_ip}', etxt)
            etxt2 = _re.sub(r'(?m)^(\s*port\s*=\s*)\d+', f'\\g<1>{prn_port}', etxt2)
            if etxt2 != etxt:
                open(oe_p, "w", encoding="utf-8").write(etxt2)
                run("sudo systemctl restart octoeverywhere-companion 2>/dev/null || true")
                synced.append("octoeverywhere")
    except Exception:
        pass
    esp_ip = str(cur.get("esp32_host") or "").strip()
    try:
        esp_p = f"{HOME}/companion-dashboard/esp32_rfid.json"
        if esp_ip and os.path.exists(esp_p):
            ec = json.load(open(esp_p, encoding="utf-8"))
            if ec.get("host") != esp_ip:
                ec["host"] = esp_ip
                json.dump(ec, open(esp_p, "w", encoding="utf-8"), indent=2)
    except Exception:
        pass
    if prn_ip:
        try:
            import urllib.request as _ur
            m_payload = {k: bool(cur.get(k, True)) for k in ("cfs_enabled", "ext_spool_enabled", "lll_plus_enabled", "spoolman_enabled")}
            db_body = json.dumps({"namespace": "k1c_cluster", "key": "modules", "value": m_payload}).encode("utf-8")
            _ur.urlopen(_ur.Request(f"http://{prn_ip}:{prn_port}/server/database/item", data=db_body, headers={"Content-Type": "application/json"}, method="POST"), timeout=1.5)
            gcode = f"SET_GCODE_VARIABLE MACRO=CFS_LLL_SAFETY VARIABLE=ext_enabled VALUE={1 if m_payload['ext_spool_enabled'] else 0}\nSET_GCODE_VARIABLE MACRO=CFS_LLL_SAFETY VARIABLE=lll_enabled VALUE={1 if m_payload['lll_plus_enabled'] else 0}"
            _ur.urlopen(_ur.Request(f"http://{prn_ip}:{prn_port}/printer/gcode/script", data=json.dumps({"script": gcode}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"), timeout=1.5)
            synced.append("K1C")
        except Exception:
            pass
    if esp_ip:
        try:
            import urllib.request as _ur
            _ur.urlopen(_ur.Request(f"http://{esp_ip}/config/reload", data=b"{}", method="POST"), timeout=1.5)
            synced.append("ESP32")
        except Exception:
            pass
    cur["_synced"] = synced
    return cur



def restore_backup_tar(raw_bytes):
    import io, tarfile
    restored = []
    with tarfile.open(fileobj=io.BytesIO(raw_bytes), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            norm = os.path.normpath(member.name)
            if norm.startswith("..") or os.path.isabs(norm):
                continue
            target = os.path.abspath(os.path.join(HOME, norm))
            if not target.startswith(os.path.abspath(HOME) + os.sep):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            fobj = tf.extractfile(member)
            if fobj is not None:
                with open(target, "wb") as out:
                    out.write(fobj.read())
                restored.append(norm)
    return restored

def run_k1c_ssh(remote_cmd, timeout_s=45):
    import shlex
    m = load_modules()
    ip, user, pw = str(m.get("printer_ip") or "").strip(), str(m.get("k1c_ssh_user") or "root").strip(), str(m.get("k1c_ssh_pass") or "creality")
    if not ip: return False, "Keine Drucker-IP konfiguriert"
    cmd = f"sshpass -p {shlex.quote(pw)} ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=6 {shlex.quote(user + '@' + ip)} {shlex.quote(remote_cmd)}"
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout_s)
    return (p.returncode == 0), ((p.stdout or "").strip() or (p.stderr or "").strip())

def k1c_remote_action(action):
    if action == "ota_info":
        cmd = 'if [ -f /usr/data/helper-script-ota-backup/ota_state.env ]; then . /usr/data/helper-script-ota-backup/ota_state.env; TS=$(stat -c %Y /usr/data/helper-script-ota-backup/ota_state.env 2>/dev/null || echo 0); NOW=$(date +%s); AGE=$(( (NOW - TS) / 60 )); echo "FOUND|$BACKUP_DATE|$BACKUP_MODEL|$AGE"; else echo "NONE"; fi'
        return run_k1c_ssh(cmd, 20)
    if action == "ota_backup":
        return run_k1c_ssh("PATH=/opt/bin:/opt/sbin:$PATH sh /usr/data/helper-script/scripts/ota_state_backup.sh --auto >/tmp/ota_bak.log 2>&1 && tail -n 1 /tmp/ota_bak.log || tail -n 3 /tmp/ota_bak.log", 180)
    if action == "ota_restore":
        rcmd = "PATH=/opt/bin:/opt/sbin:$PATH; tar -czf /tmp/k1c-pre-restore.tar.gz /usr/data/printer_data/config >/dev/null 2>&1 || true; printf '1\ny\n1\n' | sh -c '. /usr/data/helper-script/scripts/menu/functions.sh 2>/dev/null; . /usr/data/helper-script/scripts/tools.sh 2>/dev/null; . /usr/data/helper-script/paths.sh 2>/dev/null; . /usr/data/helper-script/scripts/ota_state_backup.sh; restore_ota_state' >/tmp/ota_res.log 2>&1; sh /usr/data/helper-script/scripts/web_addon_guard.sh once; /usr/apps/etc/init.d/*nginx* reload >/dev/null 2>&1 || true; echo 'OTA-Snapshot im Safe-Merge-Modus wiederhergestellt (Vorab-Backup: /tmp/k1c-pre-restore.tar.gz)'"
        return run_k1c_ssh(rcmd, 180)
    if action == "repair":
        vm_ip = run("hostname -I | awk '{print $1}'") or "localhost"
        ng_fix = f"python3 -c 'import os; p=\"/usr/data/nginx/nginx/nginx.conf\"; t=open(p,encoding=\"utf-8\").read() if os.path.exists(p) else \"\"; anc=\"        location = /api/ext_spool {{\"; add=\"\";\nfor r in (\"/api/materials\",\"/api/spoolman_status\",\"/api/spoolman_slots\",\"/ext/retract\"):\n if f\"location = {{r}}\" not in t: add+=f\"        location = {{r}} {{{{\\n            proxy_pass http://{vm_ip}:8088{{r}};\\n            proxy_http_version 1.1;\\n            proxy_set_header Host $http_host;\\n            proxy_set_header X-Real-IP $remote_addr;\\n        }}}}\\n\"\nif \"location = /api/lll_clear_outlet\" not in t: add+=f\"        location = /api/lll_clear_outlet {{{{\\n            proxy_pass http://{vm_ip}:8080/api/lll_clear_outlet;\\n            proxy_http_version 1.1;\\n            proxy_set_header Host $http_host;\\n            proxy_set_header X-Real-IP $remote_addr;\\n        }}}}\\n\"\nif \"location /cfs-gate/\" not in t: add+=f\"        location /cfs-gate/ {{{{\\n            proxy_pass http://{vm_ip}:8088;\\n            proxy_http_version 1.1;\\n            proxy_set_header Host $http_host;\\n            proxy_set_header X-Real-IP $remote_addr;\\n        }}}}\\n\"\nif add and anc in t: open(p,\"w\",encoding=\"utf-8\").write(t.replace(anc, add+anc, 1))'"
        return run_k1c_ssh(f"cd /usr/data/helper-script && git pull -q || true; cp -f files/cfs_mainsail/static/k1c-cfs-panel.js /usr/data/mainsail/k1c-cfs-panel.js 2>/dev/null || true; cp -f files/cfs-lll-plus-safety/cfs_lll_safety.cfg /usr/data/printer_data/config/Helper-Script/cfs_lll_safety.cfg 2>/dev/null || true; {ng_fix}; sh /usr/data/helper-script/scripts/web_addon_guard.sh once; /usr/apps/etc/init.d/*nginx* reload >/dev/null 2>&1 || true; echo 'K1C-Integration & Nginx-Proxy synchronisiert'", 45)
    return False, "Unbekannte Aktion"

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=f"{HOME}/companion-dashboard", **kwargs)

    def send_json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    def do_GET(self):
        if self.path == "/api/hub_health":
            import urllib.request as _ur
            m = load_modules()
            prn_ip = str(m.get("printer_ip") or "").strip()
            prn_port = str(m.get("printer_port") or "7126").strip()
            esp_ip = str(m.get("esp32_host") or "").strip()
            sm_host = str(m.get("spoolman_host") or "").strip()
            sm_port = str(m.get("spoolman_port") or "7912").strip()
            sm_on = bool(m.get("spoolman_enabled", True))
            ext_on = bool(m.get("ext_spool_enabled", True))

            def _chk(url, post=False):
                try:
                    req = _ur.Request(url, data=(b"{}" if post else None), method=("POST" if post else "GET"))
                    with _ur.urlopen(req, timeout=1.3) as r:
                        return 200 <= r.status < 300
                except Exception:
                    return False

            checks = [
                {"id": "moonraker", "label": f"K1C Moonraker ({prn_ip}:{prn_port})", "ok": bool(prn_ip) and _chk(f"http://{prn_ip}:{prn_port}/server/info"), "enabled": True},
                {"id": "k1c_proxy", "label": f"K1C Proxy ({prn_ip}:8088)", "ok": bool(prn_ip) and _chk(f"http://{prn_ip}:8088/api/ext_spool"), "enabled": True},
                {"id": "editor", "label": f"Material-Editor ({sm_host or 'localhost'}:8088)", "ok": _chk("http://localhost:8088/api/ext_spool"), "enabled": True},
                {"id": "spoolman", "label": f"Spoolman ({sm_host}:{sm_port})", "ok": bool(sm_host) and _chk(f"http://{sm_host}:{sm_port}/api/v1/info"), "enabled": sm_on},
                {"id": "esp32", "label": f"ESP32-C3 ({esp_ip})", "ok": bool(esp_ip) and _chk(f"http://{esp_ip}/lll/status"), "enabled": ext_on}
            ]
            return self.send_json({"ok": True, "checks": checks})
        if self.path == "/api/modules":
            m = load_modules()
            esp_ip = str(m.get("esp32_host") or "").strip()
            esp_online = False
            esp_status = {}
            if esp_ip:
                try:
                    import urllib.request as _ur
                    r = _ur.urlopen(f"http://{esp_ip}/lll/status", timeout=1.0)
                    esp_status = json.loads(r.read().decode("utf-8", "ignore"))
                    esp_online = True
                except Exception:
                    pass
            m["esp32_online"] = esp_online
            m["esp32_status"] = esp_status
            return self.send_json(m)
        if self.path == "/api/printers":
            import urllib.request
            lst = printers.load_printers()
            for x in lst:
                x["online"] = printers.check_online(x["ip"], x["port"])
                x["bridge_ok"] = False
                x["ext_mode"] = None
                x["web_uis"] = []
                if x["online"]:
                    for ui_name, ui_port in [("Fluidd", 4408), ("Mainsail", 4409), ("WebUI", 80)]:
                        if printers.check_online(x["ip"], ui_port):
                            x["web_uis"].append({"name": ui_name, "port": ui_port})
                    try:
                        urllib.request.urlopen(f"http://{x['ip']}:8089/box_info", timeout=1.0)
                        x["bridge_ok"] = True
                    except Exception:
                        pass
                    try:
                        mr = urllib.request.urlopen(f"http://{x['ip']}:{x['port']}/printer/objects/query?gcode_macro%20_LLL_WATCHER_STATE", timeout=1.0)
                        st = json.loads(mr.read().decode("utf-8")).get("result", {}).get("status", {})
                        w = st.get("gcode_macro _LLL_WATCHER_STATE")
                        if isinstance(w, dict) and "nexusp_paused" in w:
                            x["ext_mode"] = (int(w.get("nexusp_paused", 0)) == 1)
                    except Exception:
                        pass
            return self.send_json({"printers": lst})
        if self.path.startswith("/api/logs/"):
            parts = self.path.split("/")
            return self.send_json({"logs": sysmon.get_logs(parts[-2], parts[-1])})
        if self.path == "/api/backup":
            tmp, fname = sysmon.make_backup()
            data = open(tmp, "rb").read()
            os.remove(tmp)
            self.send_response(200)
            self.send_header("Content-Type", "application/gzip")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            return self.wfile.write(data)
        if self.path == "/api/status":
            return self.send_json({"services": get_status(), "configs": {k: (True if v[0] == "__obico_apprise__" else os.path.exists(v[0])) for k, v in CONFIGS.items()}, "updates": updater.get_cached(), "update_cfg": updater.get_cfg(), "update_cfg": updater.get_cfg(), "sys": sysmon.get_stats()})
        if self.path == "/api/apt_check":
            return self.send_json(sysmon.check_apt_updates())
        if self.path == "/api/apt_status":
            return self.send_json(sysmon.get_apt_status())
        if self.path.startswith("/api/config/"):
            k = self.path.split("/")[-1]
            if k == "system-hub":
                return self.send_json({"key": k, "content": json.dumps(load_modules(), indent=2)})
            p = CONFIGS.get(k, ("",))[0]
            if p == "__obico_apprise__":
                return self.send_json({"key": k, "content": get_obico_apprise()})
            return self.send_json({"key": k, "content": open(p).read() if p and os.path.exists(p) else ""})
        return super().do_GET()
    def do_POST(self):
        clen = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(clen) if clen > 0 else b""
        if self.path == "/api/restore":
            try:
                files = restore_backup_tar(raw_body)
                run("sudo systemctl restart cfs-material-editor 2>/dev/null || true")
                self.send_json({"ok": True, "count": len(files), "files": files})
                import threading as _th, time as _tm
                _th.Thread(target=lambda: (_tm.sleep(0.6), run("sudo systemctl restart companion-dashboard")), daemon=True).start()
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, code=400)
            return
        d = json.loads(raw_body) if raw_body else {}
        if self.path in ("/api/lll_clear_outlet", "/api/lll_cmd"):
            try:
                m = load_modules()
                if not bool(m.get("lll_plus_enabled", True)):
                    return self.send_json({"ok": False, "reason": "lll_plus_disabled"})
                esp_ip = str(m.get("esp32_host") or "").strip().replace("http://", "").replace("https://", "").split("/")[0]
                if not esp_ip:
                    return self.send_json({"ok": False, "reason": "no_esp32_host"})
                cmd_val = "clear_outlet"
                if self.path == "/api/lll_cmd":
                    try:
                        ln = int(self.headers.get("Content-Length", "0"))
                        raw_b = self.rfile.read(ln).decode("utf-8", errors="ignore") if ln > 0 else "{}"
                        cmd_val = str(json.loads(raw_b).get("cmd") or "clear_outlet").strip()
                    except Exception:
                        cmd_val = "clear_outlet"
                import urllib.request as _ur, urllib.parse as _up
                payload = ("cmd=" + _up.quote(cmd_val)).encode("utf-8")
                req = _ur.Request(f"http://{esp_ip}/lll/cmd", data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
                with _ur.urlopen(req, timeout=8.0) as resp:
                    txt = resp.read().decode("utf-8", errors="ignore")
                return self.send_json({"ok": True, "esp32": esp_ip, "cmd": cmd_val, "resp": txt})
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)})
        if self.path == "/api/lll_clear_outlet_legacy":
            try:
                m = load_modules()
                if not bool(m.get("lll_plus_enabled", True)):
                    return self.send_json({"ok": False, "reason": "lll_plus_disabled"})
                esp_ip = str(m.get("esp32_host") or "").strip().replace("http://", "").replace("https://", "").split("/")[0]
                if not esp_ip:
                    return self.send_json({"ok": False, "reason": "no_esp32_host"})
                import urllib.request as _ur
                req = _ur.Request(f"http://{esp_ip}/lll/cmd", data=b"cmd=clear_outlet", headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
                with _ur.urlopen(req, timeout=8.0) as resp:
                    txt = resp.read().decode("utf-8", errors="ignore")
                return self.send_json({"ok": True, "esp32": esp_ip, "resp": txt})
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)})
        if self.path == "/api/k1c_sync":
            try:
                ok, out = k1c_remote_action(str(d.get("action") or ""))
                return self.send_json({"ok": ok, "output": out})
            except Exception as e:
                return self.send_json({"ok": False, "output": str(e)})
        if self.path == "/api/modules":
            res = save_modules_and_sync(d)
            return self.send_json({"ok": True, "modules": res})
        if self.path == "/api/printers":
            printers.add_printer(d["name"], d["ip"], d["port"], d["cam"])
            return self.send_json({"ok": True})
        if self.path == "/api/sys":
            sysmon.sys_action(d["action"])
            return self.send_json({"ok": True})
        if self.path == "/api/updates/cfg":
            return self.send_json({"update_cfg": updater.save_cfg(d["auto"], d["hours"])})
        if self.path == "/api/updates/check":
            return self.send_json({"updates": updater.check_all()})
        if self.path == "/api/updates/apply":
            updater.apply_update(d["name"])
            return self.send_json({"ok": True})
        if self.path == "/api/install":
            installer.install_service(d["service"], d)
            return self.send_json({"ok": True})
        if self.path == "/api/lll_cmd":
            cmd = str(d.get("cmd", "")).strip()
            if cmd not in ("push", "retract", "off", "hold", "regular"):
                return self.send_json({"ok": False, "error": "Invalid cmd"}, 400)
            ep = f"{HOME}/companion-dashboard/esp32_rfid.json"
            if not os.path.exists(ep):
                return self.send_json({"ok": False, "error": "ESP32 not configured"}, 404)
            ehost = str(json.load(open(ep)).get("host", "k1c-ext.local")).strip()
            try:
                import urllib.request, urllib.parse
                data = urllib.parse.urlencode({"cmd": cmd}).encode("utf-8")
                req = urllib.request.Request(f"http://{ehost}/lll/cmd", data=data, method="POST")
                res = urllib.request.urlopen(req, timeout=2.0).read().decode("utf-8", errors="ignore")
                return self.send_json({"ok": True, "reply": res})
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)}, 502)
        if self.path == "/api/action":
            t, n, a = d["type"], d["name"], d["action"]
            if t == "esp32" and a == "remove":
                ep = f"{HOME}/companion-dashboard/esp32_rfid.json"
                if os.path.exists(ep): os.remove(ep)
                return self.send_json({"ok": True})
            if a == "disable":
                run(f"sudo docker update --restart=no {n} && sudo docker stop {n}" if t == "docker" else f"sudo systemctl disable --now {n}")
            elif a == "enable":
                run(f"sudo docker update --restart=unless-stopped {n} && sudo docker start {n}" if t == "docker" else f"sudo systemctl enable --now {n}")
            else:
                run(f"sudo docker {a} {n}" if t == "docker" else f"sudo systemctl {a} {n}")
            return self.send_json({"ok": True})
        if self.path == "/api/download_link_bat":
            st_p = f"{HOME}/cfs-material-editor/settings.json"
            st = json.load(open(st_p)) if os.path.exists(st_p) else {}
            vm_ip = run("hostname -I | awk '{print $1}'") or "localhost"
            unc = st.get("orca_win_unc") or f"\\\\{vm_ip}\\orca_filaments"
            bat_lines = [
                "@echo off",
                "setlocal EnableDelayedExpansion",
                'net session >nul 2>&1 || (powershell -Command "Start-Process \'%~f0\' -Verb RunAs" & exit /b)',
                f'set "TARGET={unc}"',
                "echo ========================================================",
                "echo  OrcaSlicer Network Share Linker (CFS Material Editor)",
                "echo  Target: %TARGET%",
                "echo ========================================================",
                ":checkorca",
                'tasklist /FI "IMAGENAME eq orca-slicer.exe" 2>NUL | find /I "orca-slicer.exe" >NUL',
                "if %errorlevel%==0 (",
                "  echo [WARNUNG] OrcaSlicer laeuft noch! Bitte zuerst schliessen.",
                "  pause",
                "  goto checkorca",
                ")",
                'if not exist "%TARGET%" (',
                "  echo [FEHLER] Netzwerkordner %TARGET% ist nicht erreichbar!",
                "  echo Bitte zuerst im Windows Explorer einmal oeffnen / anmelden.",
                "  pause",
                "  exit /b 1",
                ")",
                r'set "BASE=%APPDATA%\OrcaSlicer\user"',
                'set "FOUND=0"',
                'for /d %%D in ("%BASE%\\*") do (',
                '  if /I not "%%~nxD"=="default" (',
                '    set "FOUND=1"',
                r'    set "FIL=%%D\filament"',
                '    if exist "!FIL!" (',
                '      fsutil reparsepoint query "!FIL!" >nul 2>&1',
                "      if errorlevel 1 (",
                "        echo Verschiebe vorhandene Profile nach %TARGET% ...",
                '        xcopy "!FIL!\\*" "%TARGET%\\" /E /I /Y /Q >nul',
                '        rmdir /S /Q "!FIL!"',
                "      ) else (",
                '        rmdir "!FIL!"',
                "      )",
                "    )",
                '    mklink /D "!FIL!" "%TARGET%"',
                "  )",
                ")",
                'if "%FOUND%"=="0" echo [HINWEIS] Kein OrcaSlicer-Benutzerordner unter %BASE% gefunden.',
                "echo.",
                "echo Fertig! OrcaSlicer nutzt jetzt direkt den Netzwerk-Ordner.",
                "pause",
                "",
            ]
            bat = "\r\n".join(bat_lines)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", "attachment; filename=Link_Orca_Network_Share.bat")
            self.end_headers()
            self.wfile.write(bat.encode("utf-8"))
            return
        if self.path == "/api/orca_net_setup":
            if not d:
                st_p = f"{HOME}/cfs-material-editor/settings.json"
                st = json.load(open(st_p)) if os.path.exists(st_p) else {}
                nd = st.get("orca_net_dir", "/mnt/omv_media/OrcaSlicer_Filaments")
                vm_ip = run("hostname -I | awk '{print $1}'") or "<VM-IP>"
                win_unc = st.get("orca_win_unc") or f"\\\\{vm_ip}\\orca_filaments"
                ok = bool(st.get("orca_sync_mode") == "network" and nd and os.path.isdir(nd) and os.access(nd, os.W_OK))
                cnt = len([f for f in os.listdir(nd) if f.lower().endswith(".json")]) if ok else 0
                return self.send_json({"ok": ok, "mode": st.get("orca_sync_mode", "local"), "dir": nd, "win_unc": win_unc, "count": cnt, "vm_ip": vm_ip})
            mode = d.get("mode", "local")
            st_p = f"{HOME}/cfs-material-editor/settings.json"
            os.makedirs(os.path.dirname(st_p), exist_ok=True)
            st = json.load(open(st_p)) if os.path.exists(st_p) else {}
            if mode == "local":
                st["orca_sync_mode"] = "local"
                json.dump(st, open(st_p, "w"), indent=2)
                run("sudo systemctl restart cfs-material-editor 2>/dev/null || true")
                return self.send_json({"ok": True, "mode": "local"})
            elif mode == "nas":
                share = str(d.get("share", "")).strip().replace("\\", "/")
                if not share.startswith("//"):
                    return self.send_json({"ok": False, "error": "Share must start with // (e.g. //192.168.178.40/Media)"})
                sub = str(d.get("subfolder", "OrcaSlicer_Filaments")).strip().strip("/\\")
                guest = bool(d.get("guest", False))
                usr = str(d.get("user", "")).strip()
                pwd = str(d.get("pass", "")).strip()
                mnt = "/mnt/orca_share"
                run("command -v mount.cifs >/dev/null || (sudo apt-get update && sudo apt-get install -y cifs-utils)")
                run(f"sudo mkdir -p {mnt} /etc/samba")
                if guest:
                    opt = f"guest,uid={os.getenv('USER','klipper')},gid={os.getenv('USER','klipper')},file_mode=0664,dir_mode=0775,iocharset=utf8,_netdev,nofail"
                else:
                    cred = "/etc/samba/orca-share-creds"
                    open("/tmp/orca_cred", "w").write(f"username={usr}\npassword={pwd}\n")
                    run(f"sudo mv /tmp/orca_cred {cred} && sudo chmod 600 {cred}")
                    opt = f"credentials={cred},uid={os.getenv('USER','klipper')},gid={os.getenv('USER','klipper')},file_mode=0664,dir_mode=0775,iocharset=utf8,_netdev,nofail"
                run(f"sudo sed -i '| {mnt} cifs |d' /etc/fstab")
                run(f"echo '{share} {mnt} cifs {opt} 0 0' | sudo tee -a /etc/fstab >/dev/null")
                run("sudo systemctl daemon-reload && sudo umount -l /mnt/orca_share 2>/dev/null || true")
                err = run("sudo mount -a 2>&1")
                target_dir = f"{mnt}/{sub}" if sub else mnt
                os.makedirs(target_dir, exist_ok=True)
                if not os.access(target_dir, os.W_OK):
                    return self.send_json({"ok": False, "error": err or "Mount failed or folder not writable"})
                win_unc = share.replace("/", "\\") + (f"\\{sub}" if sub else "")
                st["orca_sync_mode"] = "network"
                st["orca_net_dir"] = target_dir
                st["orca_win_unc"] = win_unc
                json.dump(st, open(st_p, "w"), indent=2)
                run("sudo systemctl restart cfs-material-editor 2>/dev/null || true")
                return self.send_json({"ok": True, "dir": target_dir, "win_unc": win_unc})
            elif mode == "vm_samba":
                u = os.getenv("USER", "klipper")
                target_dir = f"{HOME}/orca_filaments"
                os.makedirs(target_dir, exist_ok=True)
                run("command -v smbd >/dev/null || (sudo apt-get update && sudo apt-get install -y samba)")
                smb_blk = f"\n[orca_filaments]\n   path = {target_dir}\n   browseable = yes\n   read only = no\n   guest ok = yes\n   force user = {u}\n   create mask = 0664\n   directory mask = 0775\n"
                if "[orca_filaments]" not in open("/etc/samba/smb.conf").read():
                    open("/tmp/smb_orca", "w").write(smb_blk)
                    run("sudo bash -c 'cat /tmp/smb_orca >> /etc/samba/smb.conf' && rm -f /tmp/smb_orca")
                run("sudo systemctl restart smbd")
                vm_ip = run("hostname -I | awk '{print $1}'") or "<VM-IP>"
                win_unc = f"\\\\{vm_ip}\\orca_filaments"
                st["orca_sync_mode"] = "network"
                st["orca_net_dir"] = target_dir
                st["orca_win_unc"] = win_unc
                json.dump(st, open(st_p, "w"), indent=2)
                run("sudo systemctl restart cfs-material-editor 2>/dev/null || true")
                return self.send_json({"ok": True, "dir": target_dir, "win_unc": win_unc})
        if self.path == "/api/config":
            p, t, svc = CONFIGS.get(d["key"], ("", "", ""))
            if t == "system-hub":
                res = save_modules_and_sync(json.loads(d["content"]))
                return self.send_json({"ok": True, "synced": res.get("_synced", [])})
            if p == "__obico_apprise__":
                set_obico_apprise(d["content"])
            elif p:
                open(p, "w").write(d["content"])
                if d.get("restart") and svc:
                    if t == "docker-compose":
                        run(f"cd {os.path.dirname(p)} && sudo docker compose up -d")
                    elif t == "docker":
                        run(f"sudo docker restart {svc}")
                    else:
                        run(f"sudo systemctl restart {svc}")
            return self.send_json({"ok": True})

http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
