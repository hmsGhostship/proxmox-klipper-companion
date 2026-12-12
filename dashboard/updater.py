import json, os, subprocess

HOME = os.path.expanduser("~")
BASE = f"{HOME}/companions"
CACHE = f"{HOME}/companion-dashboard/updates.json"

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
    json.dump(res, open(CACHE, "w"))
    return res

def apply_update(cname):
    if cname in COMPOSE_DIRS:
        d = COMPOSE_DIRS[cname]
        subprocess.Popen(f"cd {d} && sudo docker-compose up -d && sudo docker image prune -f", shell=True)
    elif cname == "moonraker-obico":
        subprocess.Popen(f"cd {BASE}/moonraker-obico && git pull && sudo systemctl restart moonraker-obico", shell=True)
    c = get_cached()
    c[cname] = False
    json.dump(c, open(CACHE, "w"))
