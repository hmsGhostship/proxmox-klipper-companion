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
    "Detected: ${FREE_RAM}MB Total RAM | ${FREE_DISK}GB Free Disk" 17 76 6 \
    "OBICO_SERVER" "Local Obico Server (needs >= 4GB RAM)" OFF \
    "SPOOLMAN"     "Spoolman (Filament Tracking)" OFF \
    "CFS_EDITOR"   "CFS Material Editor (Creality K1C / CFS-C)" OFF \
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
    git clone -b release "https://github.com/TheSpaghettiDetective/obico-server.git"
    cd obico-server
    sudo docker-compose up -d
    sleep 15
    sudo docker-compose exec -T web python manage.py shell -c "from django.contrib.sites.models import Site; s = Site.objects.get_or_create(id=1)[0]; s.domain = '$(hostname -I | cut -d' ' -f1):3334'; s.name = 'Obico Local'; s.save()"
    sudo docker-compose exec -T -e DJANGO_SUPERUSER_PASSWORD="${OBICO_PASS}" web python manage.py createsuperuser --noinput --email "${OBICO_EMAIL}" || true
    cd $HOME/companions
fi

if [[ "$SERVICES" == *"SPOOLMAN"* ]]; then
    mkdir -p spoolman/data && cd spoolman
    sudo chown -R 1000:1000 data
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
    sudo docker-compose up -d
    cd $HOME/companions
fi

if [[ "$SERVICES" == *"MANYFOLD"* ]]; then
    mkdir -p manyfold/config manyfold/libraries && cd manyfold
    SECRET_KEY=$(openssl rand -hex 64)
    cat << EOD > docker-compose.yml
services:
  manyfold:
    image: ghcr.io/manyfold3d/manyfold-solo:latest
    container_name: manyfold
    restart: unless-stopped
    ports:
      - "3214:3214"
    environment:
      - SECRET_KEY_BASE=${SECRET_KEY}
      - DATABASE_ADAPTER=sqlite3
      - MULTIUSER=false
      - PUID=1000
      - PGID=1000
    volumes:
      - ./config:/config
      - ./libraries:/libraries
EOD
    sudo docker-compose up -d
    cd $HOME/companions
fi

if [[ "$SERVICES" == *"DIUN"* ]]; then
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
    sudo docker-compose up -d
    cd $HOME/companions
fi

if [[ "$SERVICES" == *"TAILSCALE"* ]]; then
    curl -fsSL "https://tailscale.com/install.sh" | sudo sh
    echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf >/dev/null
    sudo /usr/sbin/sysctl -p /etc/sysctl.d/99-tailscale.conf
fi
if [[ "$SERVICES" == *"CFS_EDITOR"* ]]; then
    K1C_IP=$(whiptail --inputbox "Creality K1C IP Address:" 8 55 "192.168.178.58" 3>&1 1>&2 2>&3) || exit 0
    K1C_MP=$(whiptail --inputbox "K1C Moonraker Port:" 8 50 "7126" 3>&1 1>&2 2>&3) || exit 0
    mkdir -p "$HOME/cfs-material-editor/material_database"
    BASE_URL="https://githubusercontent.com"
    for fn in orca_defaults.py server.py index.html i18n.js orca_sync.js Get_Orca_Filaments.bat Send_Filament_to_K1C.bat material_database/K1C_CFS-C.json; do
        curl -fsSL "$BASE_URL/$fn" -o "$HOME/cfs-material-editor/$fn"
    done
    printf '{"printer_ip": "%s", "moonraker_port": %s, "bridge_port": 8089}\n' "$K1C_IP" "$K1C_MP" > "$HOME/cfs-material-editor/printer.json"
    python3 -c "import urllib.request,json; r=urllib.request.urlopen('http://$K1C_IP:8089/pull_db',timeout=4); d=json.loads(r.read()); open('$HOME/cfs-material-editor/material_database.json','w').write(json.dumps(d['db']))" 2>/dev/null || cp "$HOME/cfs-material-editor/material_database/K1C_CFS-C.json" "$HOME/cfs-material-editor/material_database.json"
    
    ORCA_NET_CHOICE=$(whiptail --title "OrcaSlicer Sync Mode" --menu "How should CFS Material Editor sync with OrcaSlicer?" 13 68 3 \
      "1" "Local Mode (Browser dialog / .bat scripts)" \
      "2" "External NAS / OpenMediaVault / SMB Share (Direct sync)" \
      "3" "Built-in Samba Share on this VM (Direct sync, no NAS needed)" 3>&1 1>&2 2>&3) || ORCA_NET_CHOICE="1"
    if [ "$ORCA_NET_CHOICE" = "2" ]; then
        SMB_SHARE=$(whiptail --inputbox "SMB Share path (e.g. //192.168.178.40/Media):" 8 60 "//192.168.178.40/Media" 3>&1 1>&2 2>&3) || SMB_SHARE=""
        SMB_SUB=$(whiptail --inputbox "Subfolder for OrcaSlicer filaments:" 8 55 "OrcaSlicer_Filaments" 3>&1 1>&2 2>&3) || SMB_SUB="OrcaSlicer_Filaments"
        SMB_USER=$(whiptail --inputbox "SMB Username (leave empty for guest access):" 8 55 "" 3>&1 1>&2 2>&3) || SMB_USER=""
        if [ -n "$SMB_SHARE" ]; then
            sudo apt-get update && sudo apt-get install -y cifs-utils
            sudo mkdir -p /mnt/orca_share /etc/samba
            if [ -z "$SMB_USER" ]; then
                OPT="guest,uid=$USER,gid=$USER,file_mode=0664,dir_mode=0775,iocharset=utf8,_netdev,nofail"
            else
                SMB_PASS=$(whiptail --passwordbox "SMB Password for $SMB_USER:" 8 55 3>&1 1>&2 2>&3) || SMB_PASS=""
                printf "username=%s\npassword=%s\n" "$SMB_USER" "$SMB_PASS" | sudo tee /etc/samba/orca-share-creds >/dev/null
                sudo chmod 600 /etc/samba/orca-share-creds
                OPT="credentials=/etc/samba/orca-share-creds,uid=$USER,gid=$USER,file_mode=0664,dir_mode=0775,iocharset=utf8,_netdev,nofail"
            fi
            echo "$SMB_SHARE /mnt/orca_share cifs $OPT 0 0" | sudo tee -a /etc/fstab >/dev/null
            sudo systemctl daemon-reload && sudo mount -a || true
            mkdir -p "/mnt/orca_share/$SMB_SUB"
            WIN_UNC=$(echo "${SMB_SHARE}/${SMB_SUB}" | sed 's|/|\\|g')
            python3 -c "import json,os; p='$HOME/cfs-material-editor/settings.json'; d=json.load(open(p)) if os.path.exists(p) else {}; d.update({'orca_sync_mode':'network','orca_net_dir':'/mnt/orca_share/$SMB_SUB','orca_win_unc':r'$WIN_UNC'}); json.dump(d,open(p,'w'),indent=2)"
        fi
    elif [ "$ORCA_NET_CHOICE" = "3" ]; then
        sudo apt-get update && sudo apt-get install -y samba
        mkdir -p "$HOME/orca_filaments"
        if ! grep -q "\[orca_filaments\]" /etc/samba/smb.conf 2>/dev/null; then
            printf "\n[orca_filaments]\n   path = %s/orca_filaments\n   browseable = yes\n   read only = no\n   guest ok = yes\n   force user = %s\n   create mask = 0664\n   directory mask = 0775\n" "$HOME" "$USER" | sudo tee -a /etc/samba/smb.conf >/dev/null
        fi
        sudo systemctl restart smbd
        VM_IP=$(hostname -I | awk '{print $1}')
        python3 -c "import json,os; p='$HOME/cfs-material-editor/settings.json'; d=json.load(open(p)) if os.path.exists(p) else {}; d.update({'orca_sync_mode':'network','orca_net_dir':'$HOME/orca_filaments','orca_win_unc':'\\\\' + '$VM_IP' + '\\orca_filaments'}); json.dump(d,open(p,'w'),indent=2)"
    fi

    sudo tee /etc/systemd/system/cfs-material-editor.service >/dev/null << EOS
[Unit]
Description=CFS Material Database Editor (VM)
After=network.target
[Service]
Type=simple
User=$USER
WorkingDirectory=$HOME/cfs-material-editor
ExecStart=/usr/bin/python3 $HOME/cfs-material-editor/server.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOS
    sudo systemctl daemon-reload && sudo systemctl enable --now cfs-material-editor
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
  if [ ! -d "$HOME/moonraker-obico-env" ]; then
    sudo apt-get update && sudo apt-get install -y python3-venv git
    git clone https://github.com/TheSpaghettiDetective/moonraker-obico.git "$HOME/companions/moonraker-obico"
    python3 -m venv "$HOME/moonraker-obico-env"
    "$HOME/moonraker-obico-env/bin/pip" install -r "$HOME/companions/moonraker-obico/scripts/requirements.txt"
  fi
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
fi
