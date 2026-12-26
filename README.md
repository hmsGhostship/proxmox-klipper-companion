# Proxmox Klipper Companion Installer

An interactive installation script for **Proxmox VE** that automatically creates a lightweight Debian VM and offloads popular Klipper/Moonraker companion services to your server.

## 📖 Overview
Many 3D printers with built-in Klipper hosts (such as the **Creality K1 / K1C / K1 Max**, Sonic Pad, or older Raspberry Pis) suffer from very limited RAM. Running AI failure detection, push notification companions, or filament management tools directly on the printer often causes crashes (*"Timer too close"*) or system slowdowns.

This script moves all companion services onto a dedicated Proxmox VM — **resulting in 0 MB of additional RAM usage on your 3D printer.**

---

## ✨ Features & Included Services

| Service | Description |
| :--- | :--- |
| 🖥️ **Companion Web Dashboard** | Browser-based control center on port `8080` to manage printers, start/stop services, install missing companions, and edit settings |
| 🤖 **Local Obico Server** | Full, self-hosted AI spaghetti & failure detection in your local network (no cloud limits or hourly restrictions) |
| 🔗 **Moonraker-Obico Client** | Pre-configured network client (fetches periodic snapshots only, avoiding heavy video transcoding on the printer) |
| 📱 **Mobileraker Companion** | Reliable push notifications for the Mobileraker mobile app (iOS/Android) |
| 📲 **OctoApp Companion** | Background service for live widgets and notifications in OctoApp |
| 🧵 **Spoolman** | Centralized filament spool and usage tracking |
| 🎨 **CFS Material Editor** | Full OrcaSlicer filament profile editor (all 4 tabs, 6 build plates, automatic defaults, live diff viewer), Spoolman sync & RFID slot matcher for Creality K1C / CFS-C (port `8088`, 21 languages) |
| 📡 **OctoEverywhere + Remote Power Agent** | Network bridge for OctoEverywhere with pre-configured HTTP webhook agent (`oe-remote-agent.service`, port `8089`) to toggle it on/off natively from Mainsail/Fluidd |
| 🔔 **Diun (Update Notifier)** | Monitors your installed Docker containers daily and sends Telegram notifications whenever new updates are available |
| 🔒 **Tailscale VPN** | Optional subnet router for secure remote access to your entire home network |
| 🗂️ **Manyfold** | Self-hosted 3D model library for organizing `.stl`, `.3mf`, and G-code files with browser 3D preview |
| 📸 **Moonraker Telegram Bot** | Sends real-time print progress photos, timelapses, and lets you monitor or pause prints directly via Telegram commands (`/status`, `/photo`, `/pause`) |
| 🏷 **ESP32-C3 RFID & FLY-LLL Plus** | Live filament sensor status (`/lll/status`), Spoolman ID badge, and 1-click deep-links (`Setup`, `FLY-LLL Plus`, `DB-Updater`, `Console`) for the **[ESP32-C3 External Spool & Buffer Hardware](https://github.com/hmsGhostship/esp32-c3-filamentalist-rfid)** |

  
---

## 🖨 Printer Prerequisites & OrcaSlicer Connection

### 1. Printer Setup (Root & Creality Helper Script)
To connect a **Creality K1 / K1C / K1 Max (2025 Series)** to these companion services (CFS Material Editor bridge, Map & Print upload gate, Remote OctoEverywhere, Moonraker/Spoolman tracking), your printer must have **root access** enabled and the printer-side modules installed via **[Creality-Helper-Script-2025]([https://github.com](https://github.com/hmsGhostship/Creality-Helper-Script-2025))**.

### 2. OrcaSlicer Fast-Upload Setup (Offloaded Material Editor)
Instead of sending large G-code files through the printer's Wi-Fi twice (`PC -> Printer :4409 -> VM :8088 -> Printer :7126`), point OrcaSlicer's upload host directly to the Companion VM while keeping the printer's web UI in the Device tab:

1. Open the **Wi-Fi / Connection** settings next to your printer profile in **OrcaSlicer**.
2. Set **Host Type** to **`Octo/Klipper`**.
3. Under **Hostname, IP or URL**, enter your Companion VM IP and port **`8088`**:
   - `<VM-IP>:8088` (e.g., `192.168.178.191:8088`)
4. Under **Device** (Device UI URL), enter your printer's frontend URL so the Device tab and **Map & Print** dialog work seamlessly:
   - **Mainsail:** `http://<Printer-IP>:4409`
   - **Fluidd:** `http://<Printer-IP>:4408`
5. Leave **API Key** empty and click **Test** -> **OK**.

## 🚀 Quick Start (Run on Your Proxmox Host)

Run this command as `root` in the shell of your Proxmox VE host:

```bash
bash -c "$(curl -fsSL "https://raw.githubusercontent.com/hmsGhostship/proxmox-klipper-companion/main/create-klipper-companion.sh")"
```

### How It Works
1. **Enter VM Details:** Set the VM ID, VM name, Linux username, and password.
2. **Enter Printer Details:** Provide your printer's IP address, Moonraker port (e.g., `7125` or `7126` for Creality dual-Moonraker setups), and webcam snapshot port (e.g., `8080` or `8082`).
3. **Select Services:** Use the **Spacebar** to select the desired services and press **Enter** to start.
4. **Done:** The script downloads an official Debian cloud image, configures the VM, and installs all selected services automatically in the background.

---

## 🔧 Post-Installation Steps

After the VM finishes installing the background services (`tail -f /var/log/companion-setup.log` via SSH inside the new VM), complete these final steps for your selected tools:

1. **Link Obico Client (if selected):**
   - Open `http://<VM-IP>:3334` and log in using the admin e-mail you entered during setup and your VM password.
   - Run the linking tool on the VM to generate a 6-digit verification code:
     ```bash
     cd ~/companions/moonraker-obico
     ~/moonraker-obico-env/bin/python -m moonraker_obico.link -c ~/moonraker-obico.cfg
     ```
   - In the Obico WebUI, click **Add Printer > Generic Klipper > Switch to Manual Linking** and enter the 6-digit code displayed in your terminal.
   - Start the background service on the VM:
     ```bash
     sudo systemctl start moonraker-obico
     ```
   - **Direct-Drive Tip:** In Obico's *AI Failure Detection* settings, lower **Retract filament** from `6.5 mm` to **`1.5 - 2.0 mm`** to prevent heat-creep clogs on Direct-Drive extruders (like the Creality K1 series), and keep **Turn off bed heater** unchecked.

2. **Link OctoEverywhere Companion (if selected):**
   - Run the companion installer directly from the cloned repository on the VM:
     ```bash
     ~/octoeverywhere/install.sh -companion
     ```
   - Follow the interactive prompts:
     1. **Enter the IP or Hostname:** Enter your printer's IP address (e.g., `192.168.178.58`).
     2. **Enter Moonraker Port:** Enter `7125` (or `7126` for Creality dual-Moonraker setups).
     3. **Select Web Interface:** Choose your preferred web UI from the detected list (e.g., `1` for Fluidd or `2` for Mainsail).
   - Once the setup finishes, enter the displayed linking code at `https://octoeverywhere.com` and confirm with `y` in your terminal.
   - *Note:* If running Obico and OctoEverywhere simultaneously, set one of them to **Alert Only** to avoid conflicting pause commands.
   - **Remote Power Switch (Mainsail / Fluidd):** The lightweight webhook agent (oe-remote-agent.service`, port `8089`) is pre-installed and started automatically. Pair it with your printer (e.g., via Creality-Helper-Script-2025 -> `Install OctoEverywhere` -> `2) Remote`) using your VM IP, port `8089`, and the API Token printed at the end of the installer.`

3. **Activate Tailscale Subnet Router (if selected):**
   - Start Tailscale on the VM (adjust the subnet to match your local network):
     ```bash
     sudo tailscale up --advertise-routes=192.168.178.0/24
     ```
   - Open the authentication URL shown in your terminal to link the VM to your Tailscale account.
   - **Important:** In the **Tailscale Admin Console** (`Machines`), click the **`...`** menu next to your new VM -> **Edit route settings...**, check the box for your local subnet (`192.168.178.0/24`), and click **Save** (also optionally select **Disable key expiry**).

4. **Spoolman Integration (if selected):**
   - Add your Spoolman URL (`http://<VM-IP>:7912`) to your printer's `moonraker.conf` under `[spoolman]` to enable automatic filament tracking.

5. **Diun Update Notifications (if selected):**
   - Diun automatically checks your running Docker containers daily at `09:00` and notifies you via Telegram. You can trigger an immediate test notification on the VM with:
     ```bash
     sudo docker exec diun diun notif test
     ```
6. **Moonraker Telegram Bot (if selected):**
   - The bot is pre-configured using your printer IP, webcam snapshot URL, and Telegram credentials.
   - Open your Telegram bot chat and send `/status` or `/photo` to verify the live connection and camera snapshot.
   - Optional: Customize notification intervals (default: every `10%` progress) or timelapse settings in `~/companions/telegram-bot/config/telegram.conf` and restart the container (`sudo docker-compose restart`).

---

## 📂 Direct OrcaSlicer Network Share Sync (Zero-Click Workflow)

Instead of manually exporting `.json` files or running `.bat` scripts after every edit, **CFS Material Editor** can read and write your OrcaSlicer user filament folder directly over the network (NAS / OpenMediaVault or a built-in Samba share on the Companion VM):

1. **Configure on the VM (Dashboard Port `8080`):**
   - Open **📂 OrcaSlicer Netzlaufwerk-Sync (SMB / NAS)** on the Companion Web Dashboard (`http://<VM-IP>:8080`).
   - Choose either **External NAS / SMB Share** (e.g., `//192.168.178.40/Media` + subfolder `OrcaSlicer_Filaments`) or **Built-in Samba Share on this VM** (no NAS required) and click **Einbinden & Aktivieren**.
2. **Link on Your Windows PC (1-Click `.bat`):**
   - Close OrcaSlicer, click **⬇ Windows-Einrichtungs-Skript (.bat) herunterladen** inside the Dashboard modal, and run `Link_Orca_Network_Share.bat`.
   - The script automatically requests Admin rights, locates your `%APPDATA%\OrcaSlicer\user\<UUID>\filament` folder, migrates existing profiles to the network share, and creates a directory symlink (`mklink /D`).
3. **Done:**
   - Opening the CFS Material Editor (`http://<VM-IP>:8088`) now automatically checks live differences on page load and writes `← Orca` changes directly into your OrcaSlicer profile folder. *(Tip: Restart OrcaSlicer after syncing changes to it so it reloads the updated `.json` files.)*

## 🖥️ Companion Web Dashboard (`http://<VM-IP>:8080`)

If **Companion Web Dashboard** is selected (enabled by default), a lightweight multi-language web interface (**EN, DE, FR, ES, IT, PL**) runs automatically on port **`8080`** (`companion-dashboard.service`):

- **System Monitor & VM Controls:** Live CPU load, RAM, and disk usage bars, plus 1-click **OS System Updates**, **VM Reboot**, and **Configuration/Database Backup Download** (`.tar.gz`).
- **Multi-Printer Management:** View live online/offline status for all configured Klipper printers and bind additional printers to Mobileraker and Obico with one click.
- **Service Control & Live Logs:** Start, stop, restart, or inspect live logs (`docker logs` / `journalctl`) for every container and `systemd` service directly in your browser.
- **Built-in Update Manager:** Check all installed Docker containers and Git clients for new releases and apply updates with a single click.
- **1-Click Service Installer:** Install missing companion services (Spoolman, Manyfold, CFS Material Editor, OctoApp, Mobileraker, Telegram Bot) later without using the terminal.
- **ESP32-C3 & FLY-LLL Plus Hub:** Live status polling (`/lll/status`) and deep-link management for the **[ESP32-C3 RFID & FLY-LLL Plus External Spool Controller]([https://github.com](https://github.com/hmsGhostship/esp32-c3-filamentalist-rfid))** (including firmware, KiCad PCB, and 3D-printable rewinder mounts).

- **Visual Settings Editor:** Configure Telegram notifications, Obico camera settings, Mobileraker options, and CFS Material Editor printer settings (`printer.json`) using checkboxes and form fields (plus a raw text editor).

<img width="1000" height="490" alt="grafik" src="https://github.com/user-attachments/assets/a59a899c-f3ee-4171-8c6b-5d88a50277db" />

<img width="1000" height="860" alt="grafik" src="https://github.com/user-attachments/assets/8f34ae99-117e-4f9c-9654-b33c413edc00" />

<img width="984" height="187" alt="grafik" src="https://github.com/user-attachments/assets/79535101-19ab-45b0-9390-e2725c6eb35a" />

<img width="491" height="236" alt="grafik" src="https://github.com/user-attachments/assets/dd6c6ca6-7895-4c31-9ffd-e8bd165513ed" />

## 🛠️ Managing Services & Adding Additional Printers (CLI)

Run this command inside your existing Companion VM (via SSH) for both installing missing core services (including RAM/disk checks) and integrating additional 3D printers:

```bash
~/manage-companions.sh
```

## ⚙️ Printer Configuration & Notes
- **Moonraker Permissions:** Make sure your printer's `moonraker.conf` allows your local subnet (e.g., `192.168.178.0/24`) under `[authorization]` -> `trusted_clients:` so the VM can read printer states and trigger emergency pauses.
- **Check Setup Progress:** You can monitor the background installation inside the newly created VM at any time:
  ```bash
  tail -f /var/log/companion-setup.log
  ```
---

## 🙏 Upstream Projects & Credits

This installer automates the deployment of third-party open-source tools. Full credit goes to their respective developers and maintainers:

- **Obico** (`TheSpaghettiDetective/obico-server` & `moonraker-obico`)
- **Spoolman** (`Donkie/Spoolman`)
- **Manyfold** (`manyfold3d/manyfold`)
- **OctoEverywhere** (`QuinnDamerell/OctoPrint-OctoEverywhere`)
- **Mobileraker Companion** (`Clon1998/mobileraker_companion`)
- **OctoApp Companion** (`crysxd/octoapp-companion`)
- **Moonraker Telegram Bot** (`nlef/moonraker-telegram-bot`)
- **Diun** (`crazy-max/diun`)
- **Tailscale** (`tailscale/tailscale`)

---

## 📄 License

The original scripts and documentation in this repository are released under the **MIT License**. All deployed third-party containers and tools remain subject to their respective upstream licenses.
