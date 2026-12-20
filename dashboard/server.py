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
    "cfs-editor": (f"{HOME}/cfs-material-editor/printer.json", "systemd", "cfs-material-editor")
}
SYSTEMD_SVCS = ["moonraker-obico", "octoeverywhere-companion", "oe-remote-agent", "tailscaled", "cfs-material-editor"]

def run(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()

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
            lst = printers.load_printers()
            for x in lst: x["online"] = printers.check_online(x["ip"], x["port"])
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
            return self.send_json({"services": get_status(), "configs": {k: os.path.exists(v[0]) for k, v in CONFIGS.items()}, "updates": updater.get_cached(), "update_cfg": updater.get_cfg(), "update_cfg": updater.get_cfg(), "sys": sysmon.get_stats()})
        if self.path.startswith("/api/config/"):
            k = self.path.split("/")[-1]
            p = CONFIGS.get(k, ("",))[0]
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
        if self.path == "/api/action":
            t, n, a = d["type"], d["name"], d["action"]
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
            vm_ip = run("hostname -I | awk '{print $1}'") or "192.168.178.191"
            unc = st.get("orca_win_unc") or f"\\\\{vm_ip}\\orca_filaments"
            bat = (
                "@echo off\r\n"
                "setlocal EnableDelayedExpansion\r\n"
                "net session >nul 2>&1 || (powershell -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)\r\n"
                f"set "TARGET={unc}"\r\n"
                "echo ========================================================\r\n"
                "echo  OrcaSlicer Network Share Linker (CFS Material Editor)\r\n"
                "echo  Target: %TARGET%\r\n"
                "echo ========================================================\r\n"
                ":checkorca\r\n"
                "tasklist /FI "IMAGENAME eq orca-slicer.exe" 2>NUL | find /I "orca-slicer.exe" >NUL\r\n"
                "if %errorlevel%==0 (\r\n"
                "  echo [WARNUNG] OrcaSlicer laeuft noch! Bitte zuerst schliessen.\r\n"
                "  pause\r\n"
                "  goto checkorca\r\n"
                ")\r\n"
                "if not exist "%TARGET%" (\r\n"
                "  echo [FEHLER] Netzwerkordner %TARGET% ist nicht erreichbar!\r\n"
                "  echo Bitte zuerst im Windows Explorer einmal oeffnen / anmelden.\r\n"
                "  pause\r\n"
                "  exit /b 1\r\n"
                ")\r\n"
                "set "BASE=%APPDATA%\OrcaSlicer\user"\r\n"
                "set "FOUND=0"\r\n"
                "for /d %%D in ("%BASE%\*") do (\r\n"
                "  if /I not "%%~nxD"=="default" (\r\n"
                "    set "FOUND=1"\r\n"
                "    set "FIL=%%D\filament"\r\n"
                "    if exist "!FIL!" (\r\n"
                "      fsutil reparsepoint query "!FIL!" >nul 2>&1\r\n"
                "      if errorlevel 1 (\r\n"
                "        echo Verschiebe vorhandene Profile nach %TARGET% ...\r\n"
                "        xcopy "!FIL!\*" "%TARGET%\" /E /I /Y /Q >nul\r\n"
                "        rmdir /S /Q "!FIL!"\r\n"
                "      ) else (\r\n"
                "        rmdir "!FIL!"\r\n"
                "      )\r\n"
                "    )\r\n"
                "    mklink /D "!FIL!" "%TARGET%"\r\n"
                "  )\r\n"
                ")\r\n"
                "if "%FOUND%"=="0" echo [HINWEIS] Kein OrcaSlicer-Benutzerordner unter %BASE% gefunden.\r\n"
                "echo.\r\n"
                "echo Fertig! OrcaSlicer nutzt jetzt direkt den Netzwerk-Ordner.\r\n"
                "pause\r\n"
            )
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
            if p:
                open(p, "w").write(d["content"])
                if d.get("restart") and svc:
                    run(f"sudo docker restart {svc}" if t == "docker" else f"sudo systemctl restart {svc}")
            return self.send_json({"ok": True})

http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
