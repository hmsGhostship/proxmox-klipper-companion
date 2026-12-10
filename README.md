# Proxmox Klipper Companion Installer

An interactive installation script for **Proxmox VE** that automatically creates a lightweight Debian VM and offloads popular Klipper/Moonraker companion services to your server.

## Why Use This?
Many 3D printers with built-in Klipper hosts (such as the **Creality K1 / K1C / K1 Max**, Sonic Pad, or older Raspberry Pis) suffer from very limited RAM. Running AI failure detection, push notification companions, or filament management tools directly on the printer often causes crashes (*"Timer too close"*) or system slowdowns.

This script moves all companion services onto a dedicated Proxmox VM — **resulting in 0 MB of additional RAM usage on your 3D printer.**

---

## Included Services (Selectable via Menu)

- **Local Obico Server:** Full, self-hosted AI spaghetti & failure detection in your local network (no cloud limits or hourly restrictions)
- **Moonraker-Obico Client:** Pre-configured network client (fetches periodic snapshots only, avoiding heavy video transcoding on the printer)
- **Mobileraker Companion:** Reliable push notifications for the Mobileraker mobile app (iOS/Android)
- **OctoApp Companion:** Background service for live widgets and notifications in OctoApp
- **Spoolman:** Centralized filament spool and usage tracking
- **OctoEverywhere Companion:** Network bridge for OctoEverywhere without installing anything on the printer
- **Tailscale VPN:** Optional subnet router for secure remote access to your entire home network
- **Manyfold:** Self-hosted 3D model library for organizing `.stl`, `.3mf`, and G-code files with browser 3D preview
  
---

## Quick Start (Run on Your Proxmox Host)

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

## Post-Installation Steps

After the VM finishes installing the background services (`tail -f /var/log/companion-setup.log`), complete these final steps for your selected tools:

1. **Link Obico Client:**
   - Open `http://<VM-IP>:3334`, create your local admin account, and click **Add Printer > Generic Klipper** to get your 6-digit code.
   - Run on the VM:
     ```bash
     ~/moonraker-obico-env/bin/python -m moonraker_obico.app -c ~/moonraker-obico.cfg
     ```
   - Enter the 6-digit code, press `Ctrl+C`, and start the background service: `sudo systemctl restart moonraker-obico`.
   - **Direct-Drive Tip:** In Obico's *AI Failure Detection* settings, lower **Retract filament** from `6.5 mm` to **`1.5 - 2.0 mm`** to prevent heat-creep clogs on Direct-Drive extruders (like the Creality K1 series), and keep **Turn off bed heater** unchecked.

2. **Link OctoEverywhere Companion (if selected):**
   - Run `./oe-install.sh -companion` in your VM home directory, choose **`m`** for manual setup, enter your printer IP and Moonraker port, and enter the linking code at `https://octoeverywhere.com`.
   - *Note:* If running Obico and OctoEverywhere simultaneously, set one of them to **Alert Only** to avoid conflicting pause commands.

3. **Activate Tailscale Subnet Router (if selected):**
   - Run `sudo tailscale up --advertise-routes=192.168.178.0/24` (adjust to your local subnet) on the VM and approve the subnet route in your Tailscale Admin Console.

4. **Spoolman Integration (if selected):**
   - Add your Spoolman URL (`http://<VM-IP>:7912`) to your printer's `moonraker.conf` under `[spoolman]` to enable automatic filament tracking.

---

## Important Notes
- **Moonraker Permissions:** Make sure your printer's `moonraker.conf` allows your local subnet (e.g., `192.168.178.0/24`) under `[authorization]` -> `trusted_clients:` so the VM can read printer states and trigger emergency pauses.
- **Check Setup Progress:** You can monitor the background installation inside the newly created VM at any time:
  ```bash
  tail -f /var/log/companion-setup.log
  ```

