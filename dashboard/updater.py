import datetime, json, os, subprocess, threading, time

HOME = os.path.expanduser("~")
BASE = f"{HOME}/companions"
CACHE = f"{HOME}/companion-dashboard/updates.json"
CFG = f"{HOME}/companion-dashboard/update_cfg.json"

COMPOSE_DIRS = {
    "spoolman": f"{BASE}/spoolman",
    "manyfold": f"{BASE}/manyfold",
    "mobileraker_companion": f"{BASE}/mobileraker",
    "octoapp_companion": f"{BASE}/octoapp",
    "moonraker-telegram-bot": f"{BASE}/telegram-bot",
    "diun": f"{BASE}/diun",
    "obico-server_web_1": f"{BASE}/obico-server"
}

def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()

def get_cfg():
    return json.load(open(CFG)) if os.path.exists(CFG) else {"auto": False, "hours": 24, "last": ""}

def save_cfg(auto, hours):
    c = get_cfg()
    c["auto"] = bool(auto)
    c["hours"] = max(1, int(hours))
    json.dump(c, open(CFG, "w"))
    return c

def get_cached():
    return json.load(open(CACHE)) if os.path.exists(CACHE) else {}

def check_all():
    res = {}
    for cname, d in COMPOSE_DIRS.items():
        if not os.path.isdir(d): continue
        old_id = sh(f"sudo docker inspect --format='{{{{.Image}}}}' {cname} 2>/dev/null")
        img = sh(f"sudo docker inspect --format='{{{{.Config.Image}}}}' {cname} 2>/dev/null")
        if img:
            sh(f"sudo docker pull -q {img}")
            new_id = sh(f"sudo docker inspect --format='{{{{.Id}}}}' {img} 2>/dev/null")
            res[cname] = bool(old_id and new_id and old_id != new_id)
    if os.path.isdir(f"{BASE}/moonraker-obico/.git"):
        cnt = sh(f"cd {BASE}/moonraker-obico && git fetch -q && git rev-list HEAD..@{{u}} --count 2>/dev/null")
        res["moonraker-obico"] = cnt.isdigit() and int(cnt) > 0
    if os.path.isfile(f"{HOME}/cfs-material-editor/server.py"):
        import hashlib, urllib.request
        try:
            res["cfs-material-editor"] = any(hashlib.sha256(open(f"{HOME}/cfs-material-editor/{fn}", "rb").read()).hexdigest() != hashlib.sha256(urllib.request.urlopen(f"https://githubusercontent.com/{fn}", timeout=5).read()).hexdigest() for fn in ["orca_defaults.py", "server.py", "index.html", "i18n.js", "orca_sync.js"] if os.path.exists(f"{HOME}/cfs-material-editor/{fn}"))
        except Exception: res["cfs-material-editor"] = False
    json.dump(res, open(CACHE, "w"))
    c = get_cfg()
    c["last"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    json.dump(c, open(CFG, "w"))
    return res

def apply_update(cname):
    if cname in COMPOSE_DIRS:
        d = COMPOSE_DIRS[cname]
        subprocess.Popen(f"cd {d} && sudo docker-compose up -d && sudo docker image prune -f", shell=True)
    elif cname == "moonraker-obico":
        subprocess.Popen(f"cd {BASE}/moonraker-obico && git pull && sudo systemctl restart moonraker-obico", shell=True)
    elif cname == "cfs-material-editor":
        d = f"{HOME}/cfs-material-editor"
        base = "https://githubusercontent.com/server.py"
        files = ["orca_defaults.py", "server.py", "index.html", "i18n.js", "orca_sync.js", "Get_Orca_Filaments.bat", "Send_Filament_to_K1C.bat", "material_database/K1C_CFS-C.json"]
        cmd = " && ".join([f"curl -fsSL {base}/{fn} -o {d}/{fn}" for fn in files]) + " && sudo systemctl restart cfs-material-editor"
        subprocess.Popen(cmd, shell=True)
    c = get_cached()
    c[cname] = False
    json.dump(c, open(CACHE, "w"))

def _bg_loop():
    last_ts = 0
    while True:
        time.sleep(60)
        c = get_cfg()
        if c.get("auto") and (time.time() - last_ts) >= c.get("hours", 24) * 3600:
            try: check_all()
            except Exception: pass
            last_ts = time.time()

threading.Thread(target=_bg_loop, daemon=True).start()
