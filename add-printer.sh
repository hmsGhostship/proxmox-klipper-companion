#!/usr/bin/env bash
set -e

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

