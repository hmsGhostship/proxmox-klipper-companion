const I18N = {
  en: {bDis:"Disable",bEn:"Enable",bPend:"⏳ Pending...",bSetup:"Setup",
    prn:"🖨️ Printer Management", svc:"⚙️ Services & Containers", inst:"➕ Install Additional Services", cfg:"🔧 Settings & Configuration",
    pname:"Printer Name", pip:"IP Address", mport:"Moonraker Port", cport:"Camera Port", add:"➕ Add Printer",
    open:"🔗 Open WebUI", install:"➕ Install", allinst:"✅ All available services are installed!",
    raw:"📝 Expert View (Raw Text)", saveR:"💾 Save & Restart Service", saveO:"Save Only",
    savedR:" ✅ Saved & restarted!", savedO:" ✅ Saved!", installing:"⏳ Installing in background (30–60s)...",
    f_pct:"Progress alert every (%) [0=Off]", f_time:"Progress alert every (sec) [0=Off]",
    f_sp:"Silent progress alerts", f_ss:"Silent status alerts", f_lap:"Send timelapse on print end",
    f_cam:"Camera Snapshot URL", f_ip:"Printer IP Address", f_mp:"Moonraker Port",
    f_novid:"Disable video streaming (saves CPU)", f_lang:"Language (de / en)", f_muri:"Moonraker WebSocket URI", f_suri:"Camera Snapshot URI"
  },
  de: {bDis:"Deaktivieren",bEn:"Aktivieren",bPend:"⏳ Läuft...",bSetup:"Setup",
    prn:"🖨️ Drucker-Verwaltung", svc:"⚙️ Dienste & Container", inst:"➕ Weitere Dienste nachinstallieren", cfg:"🔧 Einstellungen & Konfiguration",
    pname:"Drucker-Name", pip:"IP-Adresse", mport:"Moonraker Port", cport:"Kamera Port", add:"➕ Drucker anbinden",
    open:"🔗 Weboberfläche öffnen", install:"➕ Installieren", allinst:"✅ Alle verfügbaren Dienste sind installiert!",
    raw:"📝 Experten-Ansicht (Rohtext)", saveR:"💾 Speichern & Dienst neu starten", saveO:"Nur speichern",
    savedR:" ✅ Gespeichert & neu gestartet!", savedO:" ✅ Gespeichert!", installing:"⏳ Installation läuft im Hintergrund (30–60 Sek.)...",
    f_pct:"Fortschritts-Info alle (%) [0=Aus]", f_time:"Fortschritts-Info alle (Sek.) [0=Aus]",
    f_sp:"Lautlose Fortschrittsmeldungen", f_ss:"Lautlose Statusmeldungen", f_lap:"Zeitraffer nach Druckende senden",
    f_cam:"Kamera Snapshot URL", f_ip:"Drucker IP-Adresse", f_mp:"Moonraker Port",
    f_novid:"Video-Streaming deaktivieren (schont CPU)", f_lang:"Sprache (de / en)", f_muri:"Moonraker WebSocket URI", f_suri:"Kamera Snapshot URI"
  },
  fr: {bDis:"Désactiver",bEn:"Activer",bPend:"⏳ En cours...",bSetup:"Config",
    prn:"🖨️ Gestion des imprimantes", svc:"⚙️ Services et conteneurs", inst:"➕ Installer d'autres services", cfg:"🔧 Paramètres et configuration",
    pname:"Nom de l'imprimante", pip:"Adresse IP", mport:"Port Moonraker", cport:"Port Caméra", add:"➕ Ajouter",
    open:"🔗 Ouvrir l'interface", install:"➕ Installer", allinst:"✅ Tous les services disponibles sont installés !",
    raw:"📝 Mode expert (texte brut)", saveR:"💾 Enregistrer et redémarrer", saveO:"Enregistrer",
    savedR:" ✅ Enregistré et redémarré !", savedO:" ✅ Enregistré !", installing:"⏳ Installation en cours (30–60s)...",
    f_pct:"Alerte progression tous les (%) [0=Off]", f_time:"Alerte progression (sec) [0=Off]",
    f_sp:"Notifications de progression silencieuses", f_ss:"Notifications d'état silencieuses", f_lap:"Envoyer le timelapse en fin d'impression",
    f_cam:"URL Snapshot Caméra", f_ip:"Adresse IP imprimante", f_mp:"Port Moonraker",
    f_novid:"Désactiver le flux vidéo (économise le CPU)", f_lang:"Langue (fr / en / de)", f_muri:"URI WebSocket Moonraker", f_suri:"URI Snapshot Caméra"
  }
};
I18N.es = {
  prn:"🖨️ Gestión de impresoras", svc:"⚙️ Servicios y contenedores", inst:"➕ Instalar servicios adicionales", cfg:"🔧 Ajustes y configuración",
  pname:"Nombre de impresora", pip:"Dirección IP", mport:"Puerto Moonraker", cport:"Puerto Cámara", add:"➕ Añadir impresora",
  open:"🔗 Abrir interfaz web", install:"➕ Instalar", allinst:"✅ ¡Todos los servicios disponibles están instalados!",
  raw:"📝 Vista experta (texto sin formato)", saveR:"💾 Guardar y reiniciar", saveO:"Solo guardar",
  savedR:" ✅ ¡Guardado y reiniciado!", savedO:" ✅ ¡Guardado!", installing:"⏳ Instalando en segundo plano (30–60s)...",
  f_pct:"Aviso de progreso cada (%) [0=Off]", f_time:"Aviso de progreso cada (seg) [0=Off]",
  f_sp:"Notificaciones de progreso silenciosas", f_ss:"Notificaciones de estado silenciosas", f_lap:"Enviar timelapse al finalizar",
  f_cam:"URL Snapshot Cámara", f_ip:"IP de la impresora", f_mp:"Puerto Moonraker",
  f_novid:"Desactivar transmisión de video (ahorra CPU)", f_lang:"Idioma (es / en / de)", f_muri:"URI WebSocket Moonraker", f_suri:"URI Snapshot Cámara"
};
I18N.it = {
  prn:"🖨️ Gestione stampanti", svc:"⚙️ Servizi e container", inst:"➕ Installa servizi aggiuntivi", cfg:"🔧 Impostazioni e configurazione",
  pname:"Nome stampante", pip:"Indirizzo IP", mport:"Porta Moonraker", cport:"Porta Fotocamera", add:"➕ Aggiungi stampante",
  open:"🔗 Apri interfaccia web", install:"➕ Installa", allinst:"✅ Tutti i servizi disponibili sono installati!",
  raw:"📝 Vista esperta (testo grezzo)", saveR:"💾 Salva e riavvia", saveO:"Salva solo",
  savedR:" ✅ Salvato e riavviato!", savedO:" ✅ Salvato!", installing:"⏳ Installazione in corso (30–60s)...",
  f_pct:"Avviso avanzamento ogni (%) [0=Off]", f_time:"Avviso avanzamento ogni (sec) [0=Off]",
  f_sp:"Notifiche di avanzamento silenziose", f_ss:"Notifiche di stato silenziose", f_lap:"Invia timelapse a fine stampa",
  f_cam:"URL Snapshot Fotocamera", f_ip:"IP Stampante", f_mp:"Porta Moonraker",
  f_novid:"Disattiva streaming video (risparmia CPU)", f_lang:"Lingua (it / en / de)", f_muri:"URI WebSocket Moonraker", f_suri:"URI Snapshot Fotocamera"
};
I18N.pl = {
  prn:"🖨️ Zarządzanie drukarkami", svc:"⚙️ Usługi i kontenery", inst:"➕ Zainstaluj dodatkowe usługi", cfg:"🔧 Ustawienia i konfiguracja",
  pname:"Nazwa drukarki", pip:"Adres IP", mport:"Port Moonraker", cport:"Port Kamery", add:"➕ Dodaj drukarkę",
  open:"🔗 Otwórz interfejs", install:"➕ Zainstaluj", allinst:"✅ Wszystkie dostępne usługi są zainstalowane!",
  raw:"📝 Widok eksperta (czysty tekst)", saveR:"💾 Zapisz i uruchom ponownie", saveO:"Tylko zapisz",
  savedR:" ✅ Zapisano i zrestartowano!", savedO:" ✅ Zapisano!", installing:"⏳ Instalacja w tle (30–60s)...",
  f_pct:"Powiadomienie o postępie co (%) [0=Wył]", f_time:"Powiadomienie co (sek) [0=Wył]",
  f_sp:"Ciche powiadomienia o postępie", f_ss:"Ciche powiadomienia o statusie", f_lap:"Wyślij timelapse po zakończeniu",
  f_cam:"URL migawki kamery", f_ip:"Adres IP drukarki", f_mp:"Port Moonraker",
  f_novid:"Wyłącz strumień wideo (oszczędza CPU)", f_lang:"Język (pl / en / de)", f_muri:"URI WebSocket Moonraker", f_suri:"URI migawki kamery"
};
let curLang = localStorage.getItem("lang") || (I18N[navigator.language.slice(0,2)] ? navigator.language.slice(0,2) : "en");
function t(k) { return (I18N[curLang] && I18N[curLang][k]) || I18N.en[k] || k; }

Object.assign(I18N.en, {chkUpd:"🔄 Check Updates", checking:"⏳ Checking...", updAvail:"⬆️ Update available", updBtn:"⬆️ Update", upToDate:"✅ Up to date"});
Object.assign(I18N.de, {chkUpd:"🔄 Nach Updates suchen", checking:"⏳ Prüfe Updates...", updAvail:"⬆️ Update verfügbar", updBtn:"⬆️ Aktualisieren", upToDate:"✅ Aktuell"});
Object.assign(I18N.fr, {chkUpd:"🔄 Vérifier les mises à jour", checking:"⏳ Vérification...", updAvail:"⬆️ Mise à jour dispo", updBtn:"⬆️ Mettre à jour", upToDate:"✅ À jour"});
Object.assign(I18N.es, {chkUpd:"🔄 Buscar actualizaciones", checking:"⏳ Comprobando...", updAvail:"⬆️ Actualización disp.", updBtn:"⬆️ Actualizar", upToDate:"✅ Actualizado"});
Object.assign(I18N.it, {chkUpd:"🔄 Cerca aggiornamenti", checking:"⏳ Controllo...", updAvail:"⬆️ Aggiornamento disp.", updBtn:"⬆️ Aggiorna", upToDate:"✅ Aggiornato"});
Object.assign(I18N.pl, {chkUpd:"🔄 Sprawdź aktualizacje", checking:"⏳ Sprawdzanie...", updAvail:"⬆️ Dostępna aktualizacja", updBtn:"⬆️ Aktualizuj", upToDate:"✅ Aktualne"});

Object.assign(I18N.en, {aptUpd:"📦 OS Upgrade", reboot:"🔁 Reboot VM", logs:"📋 Logs", close:"✖ Close", sysRun:"⏳ Running in background...", rebConf:"Really reboot the VM?"});
Object.assign(I18N.de, {aptUpd:"📦 System-Updates", reboot:"🔁 VM Neustart", logs:"📋 Logs", close:"✖ Schließen", sysRun:"⏳ Läuft im Hintergrund...", rebConf:"VM wirklich neu starten?"});
Object.assign(I18N.fr, {aptUpd:"📦 Mises à jour OS", reboot:"🔁 Redémarrer VM", logs:"📋 Journaux", close:"✖ Fermer", sysRun:"⏳ En cours...", rebConf:"Redémarrer la VM ?"});
Object.assign(I18N.es, {aptUpd:"📦 Actualizar OS", reboot:"🔁 Reiniciar VM", logs:"📋 Registros", close:"✖ Cerrar", sysRun:"⏳ Ejecutando...", rebConf:"¿Reiniciar la VM?"});
Object.assign(I18N.it, {aptUpd:"📦 Aggiorna OS", reboot:"🔁 Riavvia VM", logs:"📋 Log", close:"✖ Chiudi", sysRun:"⏳ In esecuzione...", rebConf:"Riavviare la VM?"});
Object.assign(I18N.pl, {aptUpd:"📦 Aktualizacja OS", reboot:"🔁 Restart VM", logs:"📋 Logi", close:"✖ Zamknij", sysRun:"⏳ Trwa...", rebConf:"Zrestartować VM?"});

Object.assign(I18N.en, {bakBtn:"💾 Download Backup"});
Object.assign(I18N.de, {bakBtn:"💾 Backup herunterladen"});
Object.assign(I18N.fr, {bakBtn:"💾 Télécharger sauvegarde"});
Object.assign(I18N.es, {bakBtn:"💾 Descargar copia"});
Object.assign(I18N.it, {bakBtn:"💾 Scarica backup"});
Object.assign(I18N.pl, {bakBtn:"💾 Pobierz kopię"});

Object.assign(I18N.en, {phName:"e.g. Voron", bStart:"Start", bStop:"Stop", bRest:"Restart"});
Object.assign(I18N.de, {phName:"z.B. Voron", bStart:"Start", bStop:"Stopp", bRest:"Neustart"});
Object.assign(I18N.fr, {phName:"ex. Voron", bStart:"Démarrer", bStop:"Arrêter", bRest:"Redémarrer"});
Object.assign(I18N.es, {phName:"ej. Voron", bStart:"Iniciar", bStop:"Detener", bRest:"Reiniciar"});
Object.assign(I18N.it, {phName:"es. Voron", bStart:"Avvia", bStop:"Ferma", bRest:"Riavvia"});
Object.assign(I18N.pl, {phName:"np. Voron", bStart:"Start", bStop:"Stop", bRest:"Restart"});

Object.assign(I18N.en, {autoUpd:"Auto-check every", hrs:"hrs", lastChk:"Last check:"});
Object.assign(I18N.de, {autoUpd:"Auto-Suche alle", hrs:"Std.", lastChk:"Zuletzt geprüft:"});
Object.assign(I18N.fr, {autoUpd:"Vérif. auto toutes les", hrs:"h", lastChk:"Dernière vérif. :"});
Object.assign(I18N.es, {autoUpd:"Búsqueda auto cada", hrs:"h", lastChk:"Última rev.:"});
Object.assign(I18N.it, {autoUpd:"Ricerca auto ogni", hrs:"ore", lastChk:"Ultimo contr.:"});
Object.assign(I18N.pl, {autoUpd:"Auto-sprawdzanie co", hrs:"godz.", lastChk:"Ostatnio:"});

Object.assign(I18N.en, {mainPrn:"Main Printer"});
Object.assign(I18N.de, {mainPrn:"Hauptdrucker"});
Object.assign(I18N.fr, {mainPrn:"Imprimante principale"});
Object.assign(I18N.es, {mainPrn:"Impresora principal"});
Object.assign(I18N.it, {mainPrn:"Stampante principale"});
Object.assign(I18N.pl, {mainPrn:"Główna drukarka"});


const _APT_I18N = {
  en: {sysUpToDate:"✅ System up to date", sysUpdAvail:"🟡 {n} system update(s) available", apt_run:"System updates running...", apt_upd:"Updating package lists (apt-get update)...", apt_dl:"Downloading packages...", apt_unp:"Unpacking packages...", apt_cfg:"Configuring packages...", apt_done:"✅ System updates completed!", apt_err:"System update error", rebConfirm:"Really reboot VM?", rebMsg:"⏳ Rebooting VM..."},
  de: {sysUpToDate:"✅ System auf aktuellem Stand", sysUpdAvail:"🟡 {n} System-Update(s) verfügbar", apt_run:"System-Updates laufen...", apt_upd:"Paketlisten werden aktualisiert (apt-get update)...", apt_dl:"Pakete werden heruntergeladen...", apt_unp:"Pakete werden entpackt...", apt_cfg:"Pakete werden eingerichtet...", apt_done:"✅ System-Updates erfolgreich abgeschlossen!", apt_err:"Fehler beim System-Update", rebConfirm:"VM wirklich neu starten?", rebMsg:"⏳ VM startet neu..."},
  fr: {sysUpToDate:"✅ Système à jour", sysUpdAvail:"🟡 {n} mise(s) à jour système disponible(s)", apt_run:"Mises à jour système en cours...", apt_upd:"Mise à jour des listes de paquets (apt-get update)...", apt_dl:"Téléchargement des paquets...", apt_unp:"Extraction des paquets...", apt_cfg:"Configuration des paquets...", apt_done:"✅ Mises à jour système terminées !", apt_err:"Erreur lors de la mise à jour", rebConfirm:"Redémarrer vraiment la VM ?", rebMsg:"⏳ Redémarrage de la VM..."},
  es: {sysUpToDate:"✅ Sistema actualizado", sysUpdAvail:"🟡 {n} actualización(es) del sistema disponible(s)", apt_run:"Actualizaciones del sistema en curso...", apt_upd:"Actualizando listas de paquetes (apt-get update)...", apt_dl:"Descargando paquetes...", apt_unp:"Desempaquetando paquetes...", apt_cfg:"Configurando paquetes...", apt_done:"✅ ¡Actualizaciones del sistema completadas!", apt_err:"Error en la actualización", rebConfirm:"¿Reiniciar realmente la VM?", rebMsg:"⏳ Reiniciando VM..."},
  it: {sysUpToDate:"✅ Sistema aggiornato", sysUpdAvail:"🟡 {n} aggiornamento/i di sistema disponibile/i", apt_run:"Aggiornamenti di sistema in corso...", apt_upd:"Aggiornamento elenco pacchetti (apt-get update)...", apt_dl:"Download dei pacchetti...", apt_unp:"Estrazione dei pacchetti...", apt_cfg:"Configurazione dei pacchetti...", apt_done:"✅ Aggiornamenti di sistema completati!", apt_err:"Errore durante l'aggiornamento", rebConfirm:"Riavviare davvero la VM?", rebMsg:"⏳ Riavvio della VM..."},
  pl: {sysUpToDate:"✅ System jest aktualny", sysUpdAvail:"🟡 Dostępne aktualizacje systemu: {n}", apt_run:"Trwa aktualizacja systemu...", apt_upd:"Aktualizacja list pakietów (apt-get update)...", apt_dl:"Pobieranie pakietów...", apt_unp:"Rozpakowywanie pakietów...", apt_cfg:"Konfigurowanie pakietów...", apt_done:"✅ Aktualizacja systemu zakończona!", apt_err:"Błąd aktualizacji systemu", rebConfirm:"Na pewno uruchomić ponownie VM?", rebMsg:"⏳ Ponowne uruchamianie VM..."}
};
Object.keys(_APT_I18N).forEach(k => { if (I18N[k]) Object.assign(I18N[k], _APT_I18N[k]); });
