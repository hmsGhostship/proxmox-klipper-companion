import sysmon
import updater
import printers
import installer
#!/usr/bin/env python3
import http.server, json, os, subprocess

PORT = 8080
HOME = os.path.expanduser("~")
CONFIGS = {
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

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=f"{HOME}/companion-dashboard", **kwargs)
    def send_json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    def do_GET(self):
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
            p = CONFIGS.get(k, ("",))[0]
            if p == "__obico_apprise__":
                return self.send_json({"key": k, "content": get_obico_apprise()})
            return self.send_json({"key": k, "content": open(p).read() if p and os.path.exists(p) else ""})
        return super().do_GET()
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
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
