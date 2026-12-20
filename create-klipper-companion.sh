#!/usr/bin/env bash
set -e

if ! command -v whiptail &> /dev/null; then
    apt-get update && apt-get install -y whiptail curl
fi

NEXT_ID=$(pvesh get /cluster/nextid)

VMID=$(whiptail --inputbox "VM ID for the Companion VM:" 8 50 "$NEXT_ID" 3>&1 1>&2 2>&3) || exit 0
VMNAME=$(whiptail --inputbox "VM Name:" 8 50 "klipper-companion" 3>&1 1>&2 2>&3) || exit 0
STORAGE_LIST=()
while read -r name type status total used avail perc; do
    if [[ "$status" == "active" ]] && pvesm status --storage "$name" --content images &>/dev/null; then
        STORAGE_LIST+=("$name" "$type (${avail} free)")
    fi
done < <(pvesm status --content images | tail -n +2)

if [ ${#STORAGE_LIST[@]} -eq 2 ]; then
    STORAGE="${STORAGE_LIST[0]}"
else
    STORAGE=$(whiptail --title "Select Storage" --menu "Choose Proxmox Storage for VM Disk:" 15 60 5 "${STORAGE_LIST[@]}" 3>&1 1>&2 2>&3) || exit 0
fi
VMUSER=$(whiptail --inputbox "Linux Username inside the VM:" 8 50 "klipper" 3>&1 1>&2 2>&3) || exit 0
VMPASS=$(whiptail --passwordbox "Password for $VMUSER:" 8 50 3>&1 1>&2 2>&3) || exit 0

PRINTER_IP=$(whiptail --inputbox "3D Printer IP Address:" 8 55 "192.168.178.58" 3>&1 1>&2 2>&3) || exit 0
MOONRAKER_PORT=$(whiptail --inputbox "Moonraker Port (7126 for Creality dual-setup, else 7125):" 8 65 "7126" 3>&1 1>&2 2>&3) || exit 0
CAM_PORT=$(whiptail --inputbox "Webcam Snapshot Port (e.g. 8080 or 8082):" 8 60 "8082" 3>&1 1>&2 2>&3) || exit 0

CHOICES=$(whiptail --title "Klipper Companion Selection" --checklist \
"Select services with SPACEBAR (press ENTER to continue):" 22 82 11 \
"OBICO_SERVER" "Local Obico Server (AI Failure Detection)" ON \
"OBICO_CLIENT" "Moonraker-Obico Client (links printer to Obico)" ON \
"MOBILERAKER"  "Mobileraker Companion (Push Notifications)" OFF \
"OCTOAPP"      "OctoApp Companion (Push Notifications)" OFF \
"SPOOLMAN"     "Spoolman (Filament Spool Management)" OFF \
"CFS_EDITOR"   "CFS Material Editor (Creality K1C / CFS-C)" OFF \
"MANYFOLD"     "Manyfold (Self-Hosted 3D Model Library)" OFF \
"OE_COMP"      "OctoEverywhere Companion (requires interactive link)" OFF \
"TAILSCALE"    "Tailscale VPN (Home Network Subnet Router)" OFF \
"DIUN"         "Diun (Docker Image Update Notifier via Telegram)" OFF \
"TELEGRAM_BOT" "Moonraker Telegram Bot (Print Photos & Control)" OFF \
3>&1 1>&2 2>&3) || exit 0

OBICO_EMAIL=""
if [[ "$CHOICES" == *"OBICO_SERVER"* ]]; then
    OBICO_EMAIL=$(whiptail --inputbox "Admin E-Mail for Local Obico WebUI (uses VM password):" 8 65 "admin@local.lan" 3>&1 1>&2 2>&3) || exit 0
fi

TG_TOKEN=""
TG_CHATID=""
if [[ "$CHOICES" == *"DIUN"* ]] || [[ "$CHOICES" == *"TELEGRAM_BOT"* ]]; then
    TG_TOKEN=$(whiptail --inputbox "Telegram Bot Token (for Diun / Klipper Bot):" 8 65 "" 3>&1 1>&2 2>&3) || exit 0
    TG_CHATID=$(whiptail --inputbox "Telegram Chat ID (for Diun / Klipper Bot):" 8 65 "" 3>&1 1>&2 2>&3) || exit 0
fi

OE_AGENT_TOKEN=""
if [[ "$CHOICES" == *"OE_COMP"* ]]; then
  OE_AGENT_TOKEN=$(openssl rand -hex 8)
fi

DEF_CORES="2"
DEF_RAM="2048"
DEF_DISK="32"

if [[ "$CHOICES" == *"OBICO_SERVER"* ]]; then
    DEF_CORES="4"
    DEF_RAM="4096"
fi

if [[ "$CHOICES" == *"MANYFOLD"* ]]; then
    DEF_DISK="64"
fi

CORES=$(whiptail --inputbox "CPU Cores (4 recommended for Local Obico AI):" 8 60 "$DEF_CORES" 3>&1 1>&2 2>&3) || exit 0
RAM=$(whiptail --inputbox "RAM in MB (4096 recommended for Obico AI):" 8 60 "$DEF_RAM" 3>&1 1>&2 2>&3) || exit 0
DISK=$(whiptail --inputbox "Disk Size in GB (64 recommended for Manyfold):" 8 60 "$DEF_DISK" 3>&1 1>&2 2>&3) || exit 0

DEB_HOST="cloud.debian.org"
DEB_PATH="images/cloud/bookworm/latest/debian-12-genericcloud-amd64.qcow2"
IMG_FILE="/tmp/debian-12-genericcloud-amd64.qcow2"

echo ">>> Downloading Debian Cloud Image..."
[ ! -f "$IMG_FILE" ] && curl -fSL "https://${DEB_HOST}/${DEB_PATH}" -o "$IMG_FILE"

mkdir -p /var/lib/vz/snippets

cat << EOF > "/var/lib/vz/snippets/user-${VMID}.yml"
#cloud-config
hostname: ${VMNAME}
manage_etc_hosts: true
user: ${VMUSER}
password: ${VMPASS}
chpasswd: { expire: False }
ssh_pwauth: True
package_update: true
packages:
  - qemu-guest-agent
runcmd:
  - [ systemctl, enable, --now, qemu-guest-agent ]
EOF

pvesm set local --content backup,iso,vztmpl,snippets 2>/dev/null || true

echo ">>> Creating VM $VMID ($VMNAME) with ${CORES} Cores, ${RAM}MB RAM, ${DISK}GB Disk..."
qm create "$VMID" --name "$VMNAME" --memory "$RAM" --cores "$CORES" --cpu host --net0 virtio,bridge=vmbr0 --ostype l26
qm set "$VMID" --scsihw virtio-scsi-single --scsi0 "${STORAGE}:0,import-from=${IMG_FILE},discard=on"
qm resize "$VMID" scsi0 "${DISK}G"
qm set "$VMID" --ide2 "${STORAGE}:cloudinit" --boot order=scsi0 --serial0 socket --vga serial0
qm set "$VMID" --agent enabled=1 --onboot 1
qm set "$VMID" --cicustom "user=local:snippets/user-${VMID}.yml" --ipconfig0 ip=dhcp

cat << EOF > "/var/lib/vz/snippets/setup-${VMID}.sh"
#!/bin/bash
exec > /var/log/companion-setup.log 2>&1
set -x

timedatectl set-timezone Europe/Berlin
apt-get update
apt-get install -y git docker.io docker-compose python3-venv python3-pip curl jq openssl
systemctl enable --now docker
usermod -aG docker ${VMUSER}

VM_IP=\$(hostname -I | awk '{print \$1}')
GH_HOST="github.com"
TS_HOST="tailscale.com"
OE_HOST="octoeverywhere.com"
PROTO="http"

mkdir -p /home/${VMUSER}/companions
cd /home/${VMUSER}/companions

if [[ "$CHOICES" == *"OBICO_SERVER"* ]]; then
    git clone -b release "https://\${GH_HOST}/TheSpaghettiDetective/obico-server.git"
    cd obico-server
    docker-compose up -d
    sleep 15
    docker-compose exec -T web python manage.py shell -c "from django.contrib.sites.models import Site; s = Site.objects.get_or_create(id=1)[0]; s.domain = '\${VM_IP}:3334'; s.name = 'Obico Local'; s.save()"
    docker-compose exec -T -e DJANGO_SUPERUSER_PASSWORD="${VMPASS}" web python manage.py createsuperuser --noinput --email "${OBICO_EMAIL}" || true
    cd /home/${VMUSER}/companions
fi

if [[ "$CHOICES" == *"OBICO_CLIENT"* ]]; then
    git clone "https://\${GH_HOST}/TheSpaghettiDetective/moonraker-obico.git"
    python3 -m venv /home/${VMUSER}/moonraker-obico-env
    /home/${VMUSER}/moonraker-obico-env/bin/pip install -r moonraker-obico/requirements.txt
    cat << EOB > /home/${VMUSER}/moonraker-obico.cfg
[server]
url = \${PROTO}://127.0.0.1:3334

[moonraker]
host = ${PRINTER_IP}
port = ${MOONRAKER_PORT}

[webcam]
disable_video_streaming = True
snapshot_url = \${PROTO}://${PRINTER_IP}:${CAM_PORT}/?action=snapshot
EOB
    cat << EOD > /etc/systemd/system/moonraker-obico.service
[Unit]
Description=Moonraker Obico Client
After=network.target docker.service

[Service]
User=${VMUSER}
WorkingDirectory=/home/${VMUSER}/companions/moonraker-obico
ExecStart=/home/${VMUSER}/moonraker-obico-env/bin/python -m moonraker_obico.app -c /home/${VMUSER}/moonraker-obico.cfg
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOD
    systemctl daemon-reload
    systemctl enable moonraker-obico
fi

if [[ "$CHOICES" == *"MOBILERAKER"* ]]; then
    mkdir -p mobileraker && cd mobileraker
    cat << EOM > mobileraker.conf
[general]
language: en
timezone: Europe/Berlin

[printer Printer]
moonraker_uri: ws://${PRINTER_IP}:${MOONRAKER_PORT}/websocket
snapshot_uri: \${PROTO}://${PRINTER_IP}:${CAM_PORT}/?action=snapshot
EOM
    cat << EOD > docker-compose.yml
services:
  mobileraker_companion:
    image: ghcr.io/clon1998/mobileraker_companion:latest
    container_name: mobileraker_companion
    restart: unless-stopped
    volumes:
      - ./mobileraker.conf:/opt/mobileraker.conf
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi

if [[ "$CHOICES" == *"OCTOAPP"* ]]; then
    mkdir -p octoapp && cd octoapp
    cat << EOD > docker-compose.yml
services:
  octoapp_companion:
    image: ghcr.io/crysxd/octoapp-plugin:latest
    container_name: octoapp_companion
    restart: unless-stopped
    environment:
      - COMPANION_MODE=klipper
      - PRINTER_IP=${PRINTER_IP}
      - MOONRAKER_PORT=${MOONRAKER_PORT}
    volumes:
      - ./data:/data
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi
if [[ "$CHOICES" == *"SPOOLMAN"* ]]; then
    mkdir -p spoolman/data && cd spoolman
    chown -R 1000:1000 data
    cat << EOD > docker-compose.yml
services:
  spoolman:
    image: ghcr.io/donkie/spoolman:latest
    container_name: spoolman
    restart: unless-stopped
    volumes:
      - ./data:/home/app/.local/share/spoolman
    ports:
      - "7912:8000"
    environment:
      - TZ=Europe/Berlin
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi

if [[ "$CHOICES" == *"MANYFOLD"* ]]; then
    mkdir -p manyfold/config manyfold/libraries && cd manyfold
    SECRET_KEY=\$(openssl rand -hex 64)
    cat << EOD > docker-compose.yml
services:
  manyfold:
    image: ghcr.io/manyfold3d/manyfold-solo:latest
    container_name: manyfold
    restart: unless-stopped
    ports:
      - "3214:3214"
    environment:
      - SECRET_KEY_BASE=\${SECRET_KEY}
      - DATABASE_ADAPTER=sqlite3
      - MULTIUSER=false
      - PUID=1000
      - PGID=1000
    volumes:
      - ./config:/config
      - ./libraries:/libraries
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi

if [[ "$CHOICES" == *"TAILSCALE"* ]]; then
    curl -fsSL "https://\${TS_HOST}/install.sh" | sh
    echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/99-tailscale.conf
    /usr/sbin/sysctl -p /etc/sysctl.d/99-tailscale.conf
fi

if [[ "$CHOICES" == *"OE_COMP"* ]]; then
    su - ${VMUSER} -c "git clone https://\${GH_HOST}/QuinnDamerell/OctoPrint-OctoEverywhere.git /home/${VMUSER}/octoeverywhere"
    mkdir -p "/home/${VMUSER}/oe-remote-agent"
    RAW_HOST="raw.github""usercontent.com"
    curl -fsSL "https://${RAW_HOST}/hmsGhostship/proxmox-klipper-companion/main/oe_remote_agent.py" -o "/home/${VMUSER}/oe-remote-agent/oe_remote_agent.py"
    chmod +x "/home/${VMUSER}/oe-remote-agent/oe_remote_agent.py"
    cat << EOD > /etc/systemd/system/oe-remote-agent.service
    [Unit]
    Description=OctoEverywhere Remote Power Switch Agent
    After=network.target docker.service

    [Service]
    Type=simple
    Environment="OE_AGENT_PORT=8089"
    Environment="OE_TOKEN=${OE_AGENT_TOKEN}"
    ExecStart=/usr/bin/python3 /home/${VMUSER}/oe-remote-agent/oe_remote_agent.py
    Restart=always
    RestartSec=3

    [Install]
    WantedBy=multi-user.target
EOD
    systemctl daemon-reload && systemctl enable --now oe-remote-agent
fi

if [[ "$CHOICES" == *"TELEGRAM_BOT"* ]]; then
    mkdir -p telegram-bot/config telegram-bot/logs telegram-bot/timelapse && cd telegram-bot
    cat << EOM > config/telegram.conf
[bot]
server: ${PRINTER_IP}:${MOONRAKER_PORT}
bot_token: ${TG_TOKEN}
chat_id: ${TG_CHATID}

[camera]
host: http://${PRINTER_IP}:${CAM_PORT}/?action=snapshot

[progress_notification]
percent: 10
height: 0
time: 0

[timelapse]
basedir: /opt/printer_data/timelapse
cleanup: true
EOM
    cat << EOD > docker-compose.yml
services:
  telegram-bot:
    image: lefskiy/moonraker-telegram-bot:latest
    container_name: moonraker-telegram-bot
    restart: unless-stopped
    volumes:
      - ./config:/opt/printer_data/config
      - ./logs:/opt/printer_data/logs
      - ./timelapse:/opt/printer_data/timelapse
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi

if [[ "$CHOICES" == *"DIUN"* ]]; then
    mkdir -p diun/data && cd diun
    cat << EOD > docker-compose.yml
services:
  diun:
    image: crazymax/diun:latest
    container_name: diun
    command: serve
    restart: unless-stopped
    volumes:
      - ./data:/data
      - /var/run/docker.sock:/var/run/docker.sock
    environment:
      - TZ=Europe/Berlin
      - DIUN_WATCH_WORKERS=20
      - DIUN_WATCH_SCHEDULE=0 9 * * *
      - DIUN_PROVIDERS_DOCKER=true
      - DIUN_PROVIDERS_DOCKER_WATCHBYDEFAULT=true
      - DIUN_NOTIF_TELEGRAM_TOKEN=${TG_TOKEN}
      - DIUN_NOTIF_TELEGRAM_CHATIDS=${TG_CHATID}
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi

curl -fsSL "https://raw.githubusercontent.com/hmsGhostship/proxmox-klipper-companion/main/manage-companions.sh" -o /home/${VMUSER}/manage-companions.sh && chmod +x /home/${VMUSER}/manage-companions.sh || true
if [[ "$CHOICES" == *"DASHBOARD"* ]]; then
mkdir -p /home/${VMUSER}/companion-dashboard
curl -fsSL "https://githubusercontent.com/dashboard/server.py" -o /home/${VMUSER}/companion-dashboard/server.py
curl -fsSL "https://githubusercontent.com/dashboard/installer.py" -o /home/${VMUSER}/companion-dashboard/installer.py
curl -fsSL "https://githubusercontent.com/dashboard/printers.py" -o /home/${VMUSER}/companion-dashboard/printers.py
curl -fsSL "https://githubusercontent.com/dashboard/index.html" -o /home/${VMUSER}/companion-dashboard/index.html
curl -fsSL "https://githubusercontent.com/dashboard/lang.js" -o /home/${VMUSER}/companion-dashboard/lang.js
curl -fsSL "https://githubusercontent.com/dashboard/updater.py" -o /home/${VMUSER}/companion-dashboard/updater.py
curl -fsSL "https://githubusercontent.com/dashboard/sysmon.py" -o /home/${VMUSER}/companion-dashboard/sysmon.py
cat << EOD > /etc/systemd/system/companion-dashboard.service
[Unit]
Description=Klipper Companion Web Dashboard
After=network.target docker.service
[Service]
User=${VMUSER}
WorkingDirectory=/home/${VMUSER}/companion-dashboard
ExecStart=/usr/bin/python3 /home/${VMUSER}/companion-dashboard/server.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOD
systemctl daemon-reload && systemctl enable --now companion-dashboard
fi
if [[ "$CHOICES" == *"CFS_EDITOR"* ]]; then
    mkdir -p /home/${VMUSER}/cfs-material-editor/material_database
    BASE_URL="https://githubusercontent.com"
    for fn in orca_defaults.py server.py index.html i18n.js orca_sync.js Get_Orca_Filaments.bat Send_Filament_to_K1C.bat material_database/K1C_CFS-C.json; do
        curl -fsSL "$BASE_URL/$fn" -o "/home/${VMUSER}/cfs-material-editor/$fn"
    done
    cat << EOP > /home/${VMUSER}/cfs-material-editor/printer.json
{"printer_ip": "${PRINTER_IP}", "moonraker_port": ${MOONRAKER_PORT}, "bridge_port": 8089}
EOP
    python3 -c "import urllib.request,json; r=urllib.request.urlopen('http://${PRINTER_IP}:8089/pull_db',timeout=4); d=json.loads(r.read()); open('/home/${VMUSER}/cfs-material-editor/material_database.json','w').write(json.dumps(d['db']))" 2>/dev/null || cp /home/${VMUSER}/cfs-material-editor/material_database/K1C_CFS-C.json /home/${VMUSER}/cfs-material-editor/material_database.json
    cat << EOS > /etc/systemd/system/cfs-material-editor.service
[Unit]
Description=CFS Material Database Editor (VM)
After=network.target
[Service]
Type=simple
User=${VMUSER}
WorkingDirectory=/home/${VMUSER}/cfs-material-editor
ExecStart=/usr/bin/python3 /home/${VMUSER}/cfs-material-editor/server.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOS
    systemctl daemon-reload && systemctl enable --now cfs-material-editor
fi
chown -R ${VMUSER}:${VMUSER} /home/${VMUSER}

echo "=================================================================="
echo " ALL SELECTED SERVICES HAVE BEEN INSTALLED! (Press Ctrl+C to exit)"
echo "=================================================================="
EOF

chmod +x "/var/lib/vz/snippets/setup-${VMID}.sh"

echo ">>> Starting VM $VMID..."
qm start "$VMID"

echo ">>> Waiting for QEMU Guest Agent inside VM (takes ~30-60s on first boot)..."
until qm guest exec "$VMID" -- true >/dev/null 2>&1; do sleep 4; done

echo ">>> Uploading and launching setup script inside VM..."
B64_SCRIPT=$(base64 -w0 "/var/lib/vz/snippets/setup-${VMID}.sh")
qm guest exec "$VMID" -- bash -c "echo '$B64_SCRIPT' | base64 -d > /root/setup.sh"
qm guest exec "$VMID" -- chmod +x /root/setup.sh
qm guest exec "$VMID" -- nohup /root/setup.sh >/dev/null 2>&1 &
VM_IP=$(qm guest cmd "$VMID" network-get-interfaces | grep -oE '[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | grep -v '^127\.' | head -n1)

SUBNET=$(echo "$VM_IP" | awk -F. '{print $1"."$2"."$3".0/24"}')

echo "=================================================================="
echo " VM $VMID ($VMNAME) successfully created and started!"
echo " VM IP Address: $VM_IP"
echo "------------------------------------------------------------------"
echo " Selected services are now installing in the background (~5-15 min depending on selection)."
echo " Connect via SSH to the new VM first to monitor the progress:"
echo "   ssh ${VMUSER}@${VM_IP}"
echo "   tail -f /var/log/companion-setup.log"
echo "------------------------------------------------------------------"
echo " Web Interfaces & Setup Commands after completion:"
echo " - Obico WebUI:      http://${VM_IP}:3334"
echo " - Spoolman:         http://${VM_IP}:7912"
echo " - CFS Material DB:  http://${VM_IP}:8088"
echo " - Manyfold 3D:      http://${VM_IP}:3214"
echo " - OctoEverywhere:   ~/octoeverywhere/install.sh -companion"
if [ -n "$OE_AGENT_TOKEN" ]; then
  echo " - OctoEverywhere Remote Switch: Port 8089 | API Token: ${OE_AGENT_TOKEN}"
fi
echo " - Tailscale VPN:    sudo tailscale up --advertise-routes=${SUBNET}"
echo "=================================================================="
