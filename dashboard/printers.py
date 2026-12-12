import json, os, re, subprocess, urllib.request
import installer

HOME = os.path.expanduser("~")
DB = f"{HOME}/companion-dashboard/printers.json"

def load_printers():
    if not os.path.exists(DB):
        ip, mp, cp = installer.detect_printer()
        save_printers([{"name": "Hauptdrucker", "ip": ip, "port": mp, "cam": cp}])
    return json.load(open(DB))

def save_printers(lst):
    json.dump(lst, open(DB, "w"), indent=2)

def check_online(ip, port):
    try:
        urllib.request.urlopen(f"http://{ip}:{port}/server/info", timeout=1.2)
        return True
    except Exception:
        return False

def add_printer(name, ip, port, cam):
    slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or "printer"
    lst = [p for p in load_printers() if p["name"] != name]
    lst.append({"name": name, "ip": ip, "port": str(port), "cam": str(cam)})
    save_printers(lst)
    mr = f"{HOME}/companions/mobileraker/mobileraker.conf"
    if os.path.exists(mr) and f"[printer {name}]" not in open(mr).read():
        with open(mr, "a") as f:
            f.write(f"\n[printer {name}]\nmoonraker_uri: ws://{ip}:{port}/websocket\nsnapshot_uri: http://{ip}:{cam}/?action=snapshot\n")
        subprocess.run("sudo docker restart mobileraker_companion", shell=True)
    if os.path.exists(f"{HOME}/moonraker-obico-env"):
        cfg = f"{HOME}/moonraker-obico-{slug}.cfg"
        open(cfg, "w").write(f"[server]\nurl = http://127.0.0[moonraker]\nhost = {ip}\nport = {port}\n[webcam]\ndisable_video_streaming = True\nsnapshot_url = http://{ip}:{cam}/?action=snapshot\n")
        svc = f"/etc/systemd/system/moonraker-obico-{slug}.service"
        unit = f"[Unit]\nDescription=Obico {name}\nAfter=network.target docker.service\n[Service]\nUser=klipper\nWorkingDirectory={HOME}/companions/moonraker-obico\nExecStart={HOME}/moonraker-obico-env/bin/python -m moonraker_obico.app -c {cfg}\nRestart=always\nRestartSec=10\n[Install]\nWantedBy=multi-user.target\n"
        subprocess.run(f"echo '{unit}' | sudo tee {svc} >/dev/null && sudo systemctl daemon-reload && sudo systemctl enable --now moonraker-obico-{slug}", shell=True)
