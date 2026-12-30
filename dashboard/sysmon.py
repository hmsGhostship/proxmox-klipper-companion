import os, shutil, subprocess

def get_stats():
    mem = {}
    for l in open("/proc/meminfo"):
        k, v = l.split(":", 1)
        mem[k] = int(v.strip().split()[0])
    ram_tot = round(mem["MemTotal"] / 1048576, 1)
    ram_used = round((mem["MemTotal"] - mem.get("MemAvailable", mem["MemFree"])) / 1048576, 1)
    ram_pct = round((ram_used / ram_tot) * 100) if ram_tot else 0

    du = shutil.disk_usage("/")
    disk_tot = round(du.total / (1024**3), 1)
    disk_used = round(du.used / (1024**3), 1)
    disk_pct = round((du.used / du.total) * 100) if du.total else 0

    load1 = os.getloadavg()[0]
    cpus = os.cpu_count() or 1
    cpu_pct = min(100, round((load1 / cpus) * 100))
    return {"cpu": cpu_pct, "load": round(load1, 2), "ram_used": ram_used, "ram_tot": ram_tot, "ram_pct": ram_pct, "disk_used": disk_used, "disk_tot": disk_tot, "disk_pct": disk_pct}

def get_logs(stype, name):
    cmd = f"sudo docker logs --tail 60 {name} 2>&1" if stype == "docker" else f"sudo journalctl -u {name} -n 60 --no-pager 2>&1"
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout or "Keine Logs vorhanden."

import json, threading, time

APT_STATE_FILE = "/tmp/apt_progress.json"

def _write_apt_state(state):
    try:
        with open(APT_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass

def check_apt_updates():
    try:
        out = subprocess.run(["apt-get", "-s", "upgrade"], capture_output=True, text=True, timeout=8).stdout
        pkgs = [l.split()[1] for l in out.splitlines() if l.startswith("Inst ")]
        return {"count": len(pkgs), "packages": pkgs[:15]}
    except Exception:
        return {"count": -1, "packages": []}

def get_apt_status():
    try:
        if os.path.exists(APT_STATE_FILE):
            with open(APT_STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {"running": False, "pct": 0, "phase": "", "detail": "", "done": False, "error": False}

def _run_apt_worker():
    st = {"running": True, "pct": 5, "phase_key": "apt_upd", "phase": "Paketlisten werden aktualisiert (apt-get update)...", "detail": "Starte apt-get update...", "done": False, "error": False, "updated_at": time.time()}
    _write_apt_state(st)
    try:
        p1 = subprocess.Popen(["sudo", "apt-get", "update"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        hits = 0
        for line in p1.stdout:
            ln = line.strip()
            if not ln: continue
            hits += 1
            st["pct"] = min(35, 5 + hits)
            st["detail"] = ln[:120]
            st["updated_at"] = time.time()
            _write_apt_state(st)
        rc1 = p1.wait()
        if rc1 != 0:
            st.update({"running": False, "done": True, "error": True, "phase_key": "apt_err", "phase": "Fehler bei apt-get update", "updated_at": time.time()})
            _write_apt_state(st)
            return

        st.update({"pct": 38, "phase_key": "apt_dl", "phase": "Pakete werden heruntergeladen & installiert (apt-get upgrade)...", "detail": "Prüfe aktualisierbare Pakete...", "updated_at": time.time()})
        _write_apt_state(st)
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        p2 = subprocess.Popen(["sudo", "apt-get", "upgrade", "-y"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, env=env)
        steps = 0
        for line in p2.stdout:
            ln = line.strip()
            if not ln: continue
            steps += 1
            if ln.startswith(("Get:", "Hol:")):
                st["phase_key"] = "apt_dl"; st["phase"] = "Pakete werden heruntergeladen..."
                st["pct"] = min(65, 38 + steps // 2)
            elif any(k in ln for k in ("Unpacking", "Entpacken", "Preparing to unpack", "Vorbereitung zum Entpacken")):
                st["phase_key"] = "apt_unp"; st["phase"] = "Pakete werden entpackt..."
                st["pct"] = min(82, max(st["pct"], 65 + steps // 3))
            elif any(k in ln for k in ("Setting up", "Einrichten von", "Processing triggers", "Trigger für")):
                st["phase_key"] = "apt_cfg"; st["phase"] = "Pakete werden eingerichtet..."
                st["pct"] = min(97, max(st["pct"], 82 + steps // 3))
            else:
                st["pct"] = min(97, max(st["pct"], 40 + steps // 4))
            st["detail"] = ln[:120]
            st["updated_at"] = time.time()
            _write_apt_state(st)
        rc2 = p2.wait()
        if rc2 != 0:
            st.update({"running": False, "done": True, "error": True, "phase_key": "apt_err", "phase": "Fehler bei apt-get upgrade", "updated_at": time.time()})
        else:
            st.update({"running": False, "pct": 100, "done": True, "error": False, "phase_key": "apt_done", "phase": "✅ System-Updates erfolgreich abgeschlossen!", "detail": st.get("detail") or "Alle Pakete sind auf dem neuesten Stand.", "updated_at": time.time()})
        _write_apt_state(st)
    except Exception as e:
        st.update({"running": False, "done": True, "error": True, "phase_key": "apt_err", "phase": "Update-Fehler", "detail": str(e)[:120], "updated_at": time.time()})
        _write_apt_state(st)

def sys_action(act):
    if act == "apt":
        cur = get_apt_status()
        if cur.get("running") and (time.time() - float(cur.get("updated_at", 0))) < 300:
            return
        threading.Thread(target=_run_apt_worker, daemon=True).start()
    elif act == "reboot":
        subprocess.Popen("sleep 2 && sudo reboot", shell=True)

import datetime, tarfile, tempfile

def make_backup():
    home = os.path.expanduser("~")
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".tar.gz").name
    items = [
        f"{home}/companion-dashboard/printers.json",
        f"{home}/companion-dashboard/modules.json",
        f"{home}/companion-dashboard/esp32_rfid.json",
        f"{home}/companion-dashboard/updates.json",
        f"{home}/companions/telegram-bot/config",
        f"{home}/companions/mobileraker/mobileraker.conf",
        f"{home}/companions/spoolman/data",
        f"{home}/spoolman.db",
        f"{home}/companions/manyfold/config",
        f"{home}/cfs-material-editor/material_database.json",
        f"{home}/cfs-material-editor/settings.json",
        f"{home}/cfs-material-editor/printer.json",
        f"{home}/cfs-material-editor/orca_profiles.json",
        f"{home}/cfs-material-editor/cfs_gate_state.json",
        f"{home}/cfs-material-editor/ext_spool_state.json"
    ]
    for fn in os.listdir(home):
        if fn.startswith("moonraker-obico") and fn.endswith(".cfg"):
            items.append(f"{home}/{fn}")
    with tarfile.open(tmp, "w:gz") as tar:
        for p in items:
            if os.path.exists(p):
                tar.add(p, arcname=os.path.relpath(p, home))
    return tmp, f"klipper-companion-backup-{datetime.date.today()}.tar.gz"
