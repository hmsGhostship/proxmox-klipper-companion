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
        if self.path == "/api/config":
            p, t, svc = CONFIGS.get(d["key"], ("", "", ""))
            if p:
                open(p, "w").write(d["content"])
                if d.get("restart") and svc:
                    run(f"sudo docker restart {svc}" if t == "docker" else f"sudo systemctl restart {svc}")
            return self.send_json({"ok": True})

http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
