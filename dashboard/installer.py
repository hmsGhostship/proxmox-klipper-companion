import os, re, subprocess

HOME = os.path.expanduser("~")
BASE = f"{HOME}/companions"

def detect_printer():
    ip, mport, cport = "192.168.178.58", "7126", "8082"
    pj = f"{HOME}/companion-dashboard/printers.json"
    if os.path.exists(pj):
        try:
            import json
            lst = json.load(open(pj))
            if lst: return lst[0]["ip"], str(lst[0].get("port", "7126")), str(lst[0].get("cam", "8082"))
        except Exception: pass

    for f in [f"{BASE}/telegram-bot/config/telegram.conf", f"{HOME}/moonraker-obico.cfg"]:
        if os.path.exists(f):
            txt = open(f).read()
            m = re.search(r'(\d+\.\d+\.\d+\.\d+):(\d+)', txt)
            if m and m.group(2) != "3334": ip, mport = m.group(1), m.group(2)
            c = re.search(r':(\d+)/\?action=snapshot', txt)
            if c: cport = c.group(1)
    return ip, mport, cport

def run_bg(cmd):
    subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def install_service(svc, extra=None):
    extra = extra or {}
    ip, mp, cp = detect_printer()
    if svc == "spoolman":
        os.makedirs(f"{BASE}/spoolman/data", exist_ok=True)
        yml = "services:\n  spoolman:\n    image: ghcr.io/donkie/spoolman:latest\n    container_name: spoolman\n    restart: unless-stopped\n    volumes: [./data:/home/app/.local/share/spoolman]\n    ports: ['7912:8000']\n"
        open(f"{BASE}/spoolman/docker-compose.yml", "w").write(yml)
        run_bg(f"cd {BASE}/spoolman && sudo docker-compose up -d")
    elif svc == "manyfold":
        os.makedirs(f"{BASE}/manyfold/config", exist_ok=True)
        os.makedirs(f"{BASE}/manyfold/libraries", exist_ok=True)
        key = os.urandom(32).hex()
        yml = f"services:\n  manyfold:\n    image: ghcr.io/manyfold3d/manyfold-solo:latest\n    container_name: manyfold\n    restart: unless-stopped\n    ports: ['3214:3214']\n    environment: [SECRET_KEY_BASE={key}, DATABASE_ADAPTER=sqlite3, MULTIUSER=false]\n    volumes: [./config:/config, ./libraries:/libraries]\n"
        open(f"{BASE}/manyfold/docker-compose.yml", "w").write(yml)
        run_bg(f"cd {BASE}/manyfold && sudo docker-compose up -d")
    elif svc == "octoapp":
        os.makedirs(f"{BASE}/octoapp/data", exist_ok=True)
        yml = f"services:\n  octoapp:\n    image: ghcr.io/crysxd/octoapp-plugin:latest\n    container_name: octoapp_companion\n    restart: unless-stopped\n    environment: [COMPANION_MODE=klipper, PRINTER_IP={ip}, MOONRAKER_PORT={mp}]\n    volumes: [./data:/data]\n"
        open(f"{BASE}/octoapp/docker-compose.yml", "w").write(yml)
        run_bg(f"cd {BASE}/octoapp && sudo docker-compose up -d")
    elif svc == "mobileraker":
        os.makedirs(f"{BASE}/mobileraker", exist_ok=True)
        open(f"{BASE}/mobileraker/mobileraker.conf", "w").write(f"[general]\nlanguage: de\ntimezone: Europe/Berlin\n[printer Printer]\nmoonraker_uri: ws://{ip}:{mp}/websocket\nsnapshot_uri: http://{ip}:{cp}/?action=snapshot\n")
        yml = "services:\n  mobileraker:\n    image: ghcr.io/clon1998/mobileraker_companion:latest\n    container_name: mobileraker_companion\n    restart: unless-stopped\n    volumes: [./mobileraker.conf:/opt/mobileraker.conf]\n"
        open(f"{BASE}/mobileraker/docker-compose.yml", "w").write(yml)
        run_bg(f"cd {BASE}/mobileraker && sudo docker-compose up -d")
    elif svc == "telegram":
        os.makedirs(f"{BASE}/telegram-bot/config", exist_ok=True)
        open(f"{BASE}/telegram-bot/config/telegram.conf", "w").write(f"[bot]\nserver: {ip}:{mp}\nbot_token: {extra.get('token','')}\nchat_id: {extra.get('chatid','')}\n[camera]\nhost: http://{ip}:{cp}/?action=snapshot\n[progress_notification]\npercent: 10\ntime: 0\n")
        yml = "services:\n  telegram-bot:\n    image: lefskiy/moonraker-telegram-bot:latest\n    container_name: moonraker-telegram-bot\n    restart: unless-stopped\n    volumes: [./config:/opt/printer_data/config, ./logs:/opt/printer_data/logs, ./timelapse:/opt/printer_data/timelapse]\n"
        open(f"{BASE}/telegram-bot/docker-compose.yml", "w").write(yml)
        run_bg(f"cd {BASE}/telegram-bot && sudo docker-compose up -d")
    elif svc == "cfs-material-editor":
        d = f"{HOME}/cfs-material-editor"
        os.makedirs(f"{d}/material_database", exist_ok=True)
        base_url = "https://githubusercontent.com/server.py"
        files = ["orca_defaults.py", "server.py", "index.html", "i18n.js", "orca_sync.js", "Get_Orca_Filaments.bat", "Send_Filament_to_K1C.bat", "material_database/K1C_CFS-C.json"]
        cmds = [f"curl -fsSL {base_url}/{fn} -o {d}/{fn}" for fn in files]
        open(f"{d}/printer.json", "w").write(f'{{"printer_ip": "{ip}", "moonraker_port": {mp}, "bridge_port": 8089}}\n')
        cmds.append(f"python3 -c \"import urllib.request,json; r=urllib.request.urlopen('http://{ip}:8089/pull_db',timeout=4); d=json.loads(r.read()); open('{d}/material_database.json','w').write(json.dumps(d['db']))\" || cp {d}/material_database/K1C_CFS-C.json {d}/material_database.json")
        unit = f"[Unit]\nDescription=CFS Material Database Editor (VM)\nAfter=network.target\n[Service]\nType=simple\nUser={os.getenv('USER','klipper')}\nWorkingDirectory={d}\nExecStart=/usr/bin/python3 {d}/server.py\nRestart=always\nRestartSec=3\n[Install]\nWantedBy=multi-user.target\n"
        open("/tmp/cfs-material-editor.service", "w").write(unit)
        cmds += ["sudo mv /tmp/cfs-material-editor.service /etc/systemd/system/cfs-material-editor.service", "sudo systemctl daemon-reload", "sudo systemctl enable --now cfs-material-editor"]
        run_bg(" && ".join(cmds))
    elif svc == "esp32-ext-rfid":
        import json
        host = str(extra.get("host", "k1c-ext.local")).strip() or "k1c-ext.local"
        host = host.replace("http://", "").replace("https://", "").rstrip("/")
        cfg = {
            "host": host,
            "path_home": "/",
            "path_config": "/?open=config",
            "path_lll": "/?open=lll",
            "path_update": "/?open=db",
            "path_log": "/log"
        }
        open(f"{HOME}/companion-dashboard/esp32_rfid.json", "w").write(json.dumps(cfg, indent=2) + "\n")
