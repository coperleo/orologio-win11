# Orologio Desktop Always-on-Top per Windows 11

Un orologio digitale sempre in sovraimpressione (*Always-on-Top*) progettato specificamente per **Windows 11**, dal design **moderno, minimalista e sobrio**, sviluppato in Python (`PySide6-Essentials`) con rendering vettoriale HiDPI, consumi prossimi allo zero e funzionamento **100% offline**.

---

## Caratteristiche Principali

### Design, Finestra e Multi-Monitor
- **Finestra frameless stile Windows 11**: angoli arrotondati con bordo bianco nitido (`1,5 px`, separa nettamente l'orologio sugli sfondi scuri lasciando risaltare il corpo scuro sulle pagine bianche), sfondo scuro elegante con opacità regolabile (`60%`–`100%`) e zero ingombro a riposo.
- **Due modalità di posizionamento selezionabili dalla System Tray** (*Posizionamento*):
  - **Manuale (trascinamento)**: trascinabile liberamente con il mouse tra due o più schermi, incluse coordinate negative (monitor secondari a sinistra o in alto) e DPI scaling misto di Windows 11.
  - **Automatico (4 angoli — sfugge al cursore)**: si posiziona nell'angolo in alto a destra del monitor su cui si trova e, ad ogni passaggio del cursore sopra l'orologio, si sposta istantaneamente lungo il ciclo **Alto-Destra → Alto-Sinistra → Basso-Sinistra → Basso-Destra → Alto-Destra** sullo stesso schermo (rispettando la barra delle applicazioni).
- **Persistenza automatica**: posizione, stile, dimensione, opacità, tinta e visibilità dei secondi vengono salvati localmente in `config.json`. All'avvio verifica che le coordinate rientrino in uno schermo attivo; in caso contrario riposiziona automaticamente sul monitor principale.
- **Always-on-Top affidabile**: combina `Qt.WindowStaysOnTopHint` con il rinforzo Win32 `SetWindowPos(HWND_TOPMOST)` + `SWP_NOACTIVATE` (non ruba mai il focus e **non impedisce** lo spegnimento dello schermo né la sospensione di Windows).
- **Controlli discreti**:
  - A riposo mostra **solo** l'orologio.
  - Al passaggio del mouse compaiono due micro-pulsanti discreti in alto a destra (*Cambia stile* e *Nascondi*).
  - Click destro sull'orologio o sull'icona in System Tray apre la plancia di comando completa.
  - Click sinistro sull'icona in System Tray (o scorciatoia `Ctrl+Alt+Shift+O`) mostra/nasconde istantaneamente l'orologio riportandolo sopra a tutto.

### Tre Stili Grafici HiDPI (Leggeri e Vettoriali)
1. **Split-Flap (Stazione / Aeroporto)**:
   - Palette antracite/nero opaco con linea centrale e micro-cerniere.
   - Animazione reale del flip (~210 ms a ~30 FPS) con cache HiDPI (`QPixmap`) delle singole metà cifra per un consumo CPU vicino allo **0%**.
2. **7-Segmenti (Minimal)**:
   - Poligoni vettoriali geometrici smussati, segmenti inattivi appena percettibili e leggero glow sobrio.
   - Tre tinte selezionabili: **Bianco Ghiaccio**, **Ambra Tenue** e **Verde Smeraldo**.
3. **Matrix (Sobrio)**:
   - Pioggia digitale verde animata (~15 FPS) sullo sfondo con cifre tabellari smeraldo ad alto contrasto in cache HiDPI (ridisegnate 1 volta al secondo) e alone scuro localizzato per la massima leggibilità.

---

## Sicurezza, Privacy e Coesistenza di Sistema

Il progetto nasce con **privacy e isolamento by design**:
- **100% Offline**: zero connessioni di rete, zero socket o porte TCP/UDP (nemmeno su `localhost`), zero telemetria, zero download a runtime di font o asset esterni.
- **Zero hook invasivi da tastiera**: nessuna libreria tipo `keyboard` o `pynput`. La scorciatoia `Ctrl+Alt+Shift+O` usa esclusivamente la Win32 API nativa `RegisterHotKey`.
- **Singola istanza senza porte di rete**: basata su Named Mutex Win32 dedicato (`CreateMutexW`) e messaggi finestra registrati (`RegisterWindowMessageW`). Se l'orologio è già aperto, un secondo avvio lo riporta semplicemente in primo piano.
- **Coesistenza sicura con altri processi Python**:
  - Usa esclusivamente una `.venv` locale isolata senza toccare Python globale.
  - Non usa mai `taskkill /im python*` né `Stop-Process -Name python*`.
  - Lo spegnimento chirurgico (`2_Spegni_Orologio.bat`) legge `clock.pid` e verifica in modo incrociato **PID + timestamp di creazione immutabile 64-bit (`FILETIME`) + percorso eseguibile/launcher `.venv` + `HWND` con titolo univoco** prima di inviare il segnale di chiusura pulita (protezione anti-PID-reuse).

---

## Struttura del Progetto

```text
orologio_win11/
├── main.py                           # Entry point, singola istanza e modalità --shutdown
├── clock_window.py                   # Finestra frameless Always-on-Top e gestione multi-monitor
├── tray.py                           # Icona System Tray vettoriale e menu di comando
├── config.py                         # Persistenza atomica di config.json (solo impostazioni grafiche)
├── win32_utils.py                    # API Win32 pure (ctypes): Mutex, HWND_TOPMOST, RegisterHotKey, anti-PID-reuse
├── styles/
│   ├── __init__.py
│   ├── base.py                       # Interfaccia comune dei renderer
│   ├── split_flap.py                 # Stile Split-Flap con cache HiDPI e flip animato
│   ├── seven_segment.py              # Stile 7-Segmenti vettoriale con 3 tinte sobrie
│   └── matrix.py                     # Stile Matrix sobrio con pioggia e cache cifre HiDPI
├── requirements.txt                  # Dipendenze minime fissate (PySide6-Essentials)
├── 1_Avvia_Orologio.vbs              # Avvio silenzioso tramite .venv locale (senza console)
├── 2_Spegni_Orologio.bat             # Chiusura pulita e chirurgica (anti-PID-reuse)
├── 3_Abilita_Avvio_Automatico.bat    # Crea il solo collegamento DesktopClockOverlay.lnk in Startup
└── 4_Disabilita_Avvio_Automatico.bat # Rimuove il solo collegamento DesktopClockOverlay.lnk da Startup
```

---

## Installazione e Utilizzo (Windows 11)

### Requisiti
- Windows 11
- Python 3.10+ (testato su Python 3.12)

### Setup della `.venv` locale
Apri PowerShell nella cartella del progetto ed esegui:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Comandi rapidi (doppio clic)
1. **`1_Avvia_Orologio.vbs`**: avvia l'orologio in background senza finestre del terminale.
2. **`2_Spegni_Orologio.bat`**: chiude in modo pulito e sicuro esclusivamente questo orologio.
3. **`3_Abilita_Avvio_Automatico.bat`**: aggiunge solo `DesktopClockOverlay.lnk` nella cartella `Startup` utente (senza toccare altri collegamenti).
4. **`4_Disabilita_Avvio_Automatico.bat`**: rimuove solo `DesktopClockOverlay.lnk` dalla cartella `Startup` utente.

### Scorciatoie e Controlli
- **Trascina con click sinistro**: sposta liberamente tra uno o più monitor.
- **Click sinistro sull'icona in System Tray** oppure **`Ctrl+Alt+Shift+O`**: mostra / nasconde immediatamente l'orologio.
- **Click destro** (sull'orologio o sulla System Tray): cambia stile, tinta, dimensione, opacità, secondi, riporta sul monitor principale o chiudi.
