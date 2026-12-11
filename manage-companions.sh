#!/usr/bin/env bash
set -e

ACTION=$(whiptail --title "Klipper Companion Manager" --menu "Choose an action:" 14 68 2 \
"1" "Install missing central services (Spoolman, Manyfold, Diun...)" \
"2" "Add another 3D printer (Obico, OctoApp, Mobileraker, Telegram)" 3>&1 1>&2 2>&3) || exit 0

mkdir -p "$HOME/companions/printers"
cd "$HOME/companions"

if [ "$ACTION" == "1" ]; then
    FREE_RAM=$(free -m | awk '/^Mem:/{print $2}')
    FREE_DISK=$(df -BG "$HOME" | awk 'NR==2 {print $4}' | tr -d 'G')
    
    SERVICES=$(whiptail --title "Central Services" --checklist \
    "Detected: ${FREE_RAM}MB Total RAM | ${FREE_DISK}GB Free Disk" 16 76 5 \
    "OBICO_SERVER" "Local Obico Server (needs >= 4GB RAM)" OFF \
    "SPOOLMAN"     "Spoolman (Filament Tracking)" OFF \
    "MANYFOLD"     "Manyfold (3D Model Library, needs >= 20GB Disk)" OFF \
    "DIUN"         "Diun (Docker Update Alerts via Telegram)" OFF \
    "TAILSCALE"    "Tailscale VPN (Subnet Router)" OFF 3>&1 1>&2 2>&3) || exit 0
    if [[ "$SERVICES" == *"OBICO_SERVER"* ]] && [ "$FREE_RAM" -lt 3500 ]; then
        whiptail --msgbox "Not enough RAM (${FREE_RAM}MB). Please increase VM RAM to at least 4096MB in Proxmox first!" 9 65
        exit 1
    fi

    if [[ "$SERVICES" == *"MANYFOLD"* ]] && [ "$FREE_DISK" -lt 20 ]; then
        whiptail --msgbox "Not enough free disk space (${FREE_DISK}GB). Please resize the VM disk in Proxmox first!" 9 65
        exit 1
    fi
    if [[ "$SERVICES" == *"OBICO_SERVER"* ]]; then
        OBICO_EMAIL=$(whiptail --inputbox "Admin E-Mail for Obico WebUI:" 8 60 "admin@local.lan" 3>&1 1>&2 2>&3) || exit 0
        OBICO_PASS=$(whiptail --passwordbox "Admin Password for Obico WebUI:" 8 60 3>&1 1>&2 2>&3) || exit 0
    fi

    if [[ "$SERVICES" == *"DIUN"* ]]; then
        TG_TOKEN=$(whiptail --inputbox "Telegram Bot Token for Diun:" 8 60 "" 3>&1 1>&2 2>&3) || exit 0
        TG_CHATID=$(whiptail --inputbox "Telegram Chat ID for Diun:" 8 60 "" 3>&1 1>&2 2>&3) || exit 0
    fi
if [[ "$SERVICES" == *"OBICO_SERVER"* ]]; then
    git clone -b release "https://\${GH_HOST}/TheSpaghettiDetective/obico-server.git"
    cd obico-server
    docker-compose up -d
    sleep 15
    docker-compose exec -T web python manage.py shell -c "from django.contrib.sites.models import Site; s = Site.objects.get_or_create(id=1)[0]; s.domain = '\${VM_IP}:3334'; s.name = 'Obico Local'; s.save()"
    docker-compose exec -T -e DJANGO_SUPERUSER_PASSWORD="${VMPASS}" web python manage.py createsuperuser --noinput --email "${OBICO_EMAIL}" || true
    cd /home/${VMUSER}/companions
fi

if [[ "$SERVICES" == *"OBICO_CLIENT"* ]]; then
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

if [[ "$SERVICES" == *"MOBILERAKER"* ]]; then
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

if [[ "$SERVICES" == *"OCTOAPP"* ]]; then
    mkdir -p octoapp && cd octoapp
    cat << EOD > docker-compose.yml
services:
  octoapp_companion:
    image: crysxd/octoapp-companion:latest
    container_name: octoapp_companion
    restart: unless-stopped
    environment:
      - MOONRAKER_HOST=${PRINTER_IP}
      - MOONRAKER_PORT=${MOONRAKER_PORT}
    volumes:
      - ./data:/data
EOD
    docker-compose up -d
    cd /home/${VMUSER}/companions
fi
if [[ "$SERVICES" == *"SPOOLMAN"* ]]; then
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

if [[ "$SERVICES" == *"MANYFOLD"* ]]; then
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

if [[ "$SERVICES" == *"TAILSCALE"* ]]; then
    curl -fsSL "https://\${TS_HOST}/install.sh" | sh
    echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/99-tailscale.conf
    /usr/sbin/sysctl -p /etc/sysctl.d/99-tailscale.conf
fi
elif [ "$ACTION" == "2" ]; then
PRINTER_NAME=$(whiptail --inputbox "Printer Name (no spaces, e.g. ender3):" 8 55 "printer2" 3>&1 1>&2 2>&3) || exit 0
SLUG=$(echo "$PRINTER_NAME" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-')
PRINTER_IP=$(whiptail --inputbox "Printer IP Address:" 8 55 "192.168.178.60" 3>&1 1>&2 2>&3) || exit 0
MOON_PORT=$(whiptail --inputbox "Moonraker Port:" 8 50 "7125" 3>&1 1>&2 2>&3) || exit 0
CAM_PORT=$(whiptail --inputbox "Webcam Snapshot Port:" 8 50 "8080" 3>&1 1>&2 2>&3) || exit 0

BASE_DIR="$HOME/companions/printers/$SLUG"
mkdir -p "$BASE_DIR"
CHOICES=$(whiptail --title "Add Printer: $SLUG" --checklist "Select services:" 15 70 4 \
"OBICO" "Moonraker-Obico Client" ON \
"OCTOAPP" "OctoApp Companion" OFF \
"MOBILERAKER" "Add to Mobileraker" OFF \
"TELEGRAM" "Moonraker Telegram Bot" OFF 3>&1 1>&2 2>&3) || exit 0

if [[ "$CHOICES" == *"MOBILERAKER"* ]] && [ -f "$HOME/companions/mobileraker/mobileraker.conf" ]; then
    printf "\n[printer %s]\nmoonraker_uri: ws://%s:%s/websocket\nsnapshot_uri: http://%s:%s/?action=snapshot\n" \
    "$PRINTER_NAME" "$PRINTER_IP" "$MOON_PORT" "$PRINTER_IP" "$CAM_PORT" >> "$HOME/companions/mobileraker/mobileraker.conf"
    sudo docker restart mobileraker_companion
fi
if [[ "$CHOICES" == *"OCTOAPP"* ]]; then
    mkdir -p "$BASE_DIR/octoapp/data"
    sudo docker run -d --name "octoapp-${SLUG}" --restart unless-stopped \
        -e MOONRAKER_HOST="$PRINTER_IP" -e MOONRAKER_PORT="$MOON_PORT" \
        -v "$BASE_DIR/octoapp/data:/data" crysxd/octoapp-companion:latest
fi
if [[ "$CHOICES" == *"OBICO"* ]]; then
  cat << EOB > "$BASE_DIR/obico.cfg"
[server]
url = http://127.0.0.1:3334
[moonraker]
host = $PRINTER_IP
port = $MOON_PORT
[webcam]
disable_video_streaming = True
snapshot_url = http://$PRINTER_IP:$CAM_PORT/?action=snapshot
EOB
  echo "Link via: ~/moonraker-obico-env/bin/python -m moonraker_obico.link -c $BASE_DIR/obico.cfg"
fi
if [[ "$CHOICES" == *"TELEGRAM"* ]]; then
  TG_T=$(whiptail --inputbox "Bot Token for $SLUG:" 8 60 "" 3>&1 1>&2 2>&3) || exit 0
  TG_C=$(whiptail --inputbox "Chat ID for $SLUG:" 8 60 "" 3>&1 1>&2 2>&3) || exit 0
  mkdir -p "$BASE_DIR/tg/"{config,logs,timelapse}
  printf "[bot]\nserver: %s:%s\nbot_token: %s\nchat_id: %s\n[camera]\nhost: http://%s:%s/?action=snapshot\n" \
    "$PRINTER_IP" "$MOON_PORT" "$TG_T" "$TG_C" "$PRINTER_IP" "$CAM_PORT" > "$BASE_DIR/tg/config/telegram.conf"
  sudo docker run -d --name "tg-${SLUG}" --restart unless-stopped \
    -v "$BASE_DIR/tg/config:/opt/printer_data/config" -v "$BASE_DIR/tg/logs:/opt/printer_data/logs" \
    -v "$BASE_DIR/tg/timelapse:/opt/printer_data/timelapse" lefskiy/moonraker-telegram-bot:latest
fi
