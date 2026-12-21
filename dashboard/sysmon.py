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

def sys_action(act):
    if act == "apt":
        subprocess.Popen("sudo apt-get update && sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y", shell=True)
    elif act == "reboot":
        subprocess.Popen("sleep 2 && sudo reboot", shell=True)

import datetime, tarfile, tempfile

def make_backup():
    home = os.path.expanduser("~")
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".tar.gz").name
    items = [
        f"{home}/companion-dashboard/printers.json",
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
