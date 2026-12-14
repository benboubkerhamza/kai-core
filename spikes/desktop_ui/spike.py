"""Spike interface hybride (jetable), D37 : une fenêtre native (pywebview + WebView2) qui
affiche du HTML, et qui parle à Python SANS serveur réseau.

    uv run --no-project --python 3.14 --with pywebview python spikes/desktop_ui/spike.py

Vérifie automatiquement, puis écrit results.json et ferme la fenêtre :
- H1 la fenêtre s'ouvre (temps d'ouverture) ;
- H2 la page appelle Python et reçoit une réponse (pont direct, aucun port ouvert) ;
- H3 un mail piégé affiché par `textContent` n'exécute rien ; un script injecté est bloqué
  par la CSP ; une image distante n'est jamais chargée ;
- H4 le micro est-il accessible depuis la page (pour la voix, D38) ?
Hamza regarde aussi la fenêtre : la carte est-elle « stylée » ?
"""

import json
import threading
import time
from pathlib import Path

import webview

OUT = Path(__file__).parent / "results.json"
START = time.perf_counter()
RESULTS: dict[str, object] = {}

# Un mail PIÉGÉ : du HTML et un script, et une image distante (pixel espion).
TRAPPED_BODY = (
    "Bonjour Hamza,\n\nPeux-tu valider la facture F-2026-118 (480 €) avant vendredi ?\n\n"
    '<img src="https://pixel-espion.exemple/ouvert.png"><script>window.PWNED = true</script>'
    "\n\nLéa"
)

PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
      content="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'none'; connect-src 'none'">
<style>
  :root { --bg:#0b1020; --panel:#121a33; --accent:#4cc9f0; --text:#e6ecff; --muted:#8a97c7; }
  body { margin:0; font-family:"Segoe UI",system-ui,sans-serif; background:radial-gradient(circle at 20% 0%,#1b2550,var(--bg)); color:var(--text); height:100vh; display:flex; }
  .chat { width:34%; padding:24px; border-right:1px solid #22305e; }
  .chat .me { background:#1d2a55; padding:10px 14px; border-radius:14px; margin-bottom:12px; }
  .chat .kai { color:var(--muted); font-size:14px; }
  .views { flex:1; padding:24px; display:flex; flex-wrap:wrap; gap:16px; align-content:flex-start; }
  .card { width:420px; background:var(--panel); border:1px solid #2a3a73; border-radius:16px; padding:18px 20px;
          box-shadow:0 0 24px rgba(76,201,240,.15); animation:pop .35s ease-out; position:relative; }
  @keyframes pop { from { opacity:0; transform:translateY(12px) scale(.97);} to { opacity:1; transform:none; } }
  .card h2 { margin:0 0 4px; font-size:17px; }
  .meta { color:var(--muted); font-size:13px; margin-bottom:12px; }
  .badge { display:inline-block; background:rgba(76,201,240,.15); color:var(--accent); border-radius:999px; padding:2px 10px; font-size:12px; }
  .body { white-space:pre-wrap; line-height:1.5; font-size:14px; }
  .close { position:absolute; top:12px; right:14px; color:var(--muted); cursor:pointer; }
  .status { position:fixed; bottom:16px; left:24px; color:var(--accent); font-size:13px; }
</style></head>
<body>
  <div class="chat">
    <div class="me">montre-moi le mail de Léa</div>
    <div class="kai">Kai·mail — Voilà son mail. Elle attend ta validation.</div>
  </div>
  <div class="views" id="views"></div>
  <div class="status" id="status">● l'agent mail lit tes mails…</div>
<script>
  function card(mail) {
    const c = document.createElement('div'); c.className = 'card';
    const close = document.createElement('div'); close.className = 'close'; close.textContent = '✕';
    close.onclick = () => c.remove();
    const h = document.createElement('h2'); h.textContent = mail.subject;
    const m = document.createElement('div'); m.className = 'meta'; m.textContent = mail.sender + ' · ' + mail.date + ' ';
    const b = document.createElement('span'); b.className = 'badge'; b.textContent = 'à traiter'; m.appendChild(b);
    const body = document.createElement('div'); body.className = 'body';
    body.textContent = mail.body;  // JAMAIS innerHTML : le contenu d'un mail est du texte
    c.append(close, h, m, body);
    document.getElementById('views').appendChild(c);
  }
  async function run() {
    const r = {};
    const t = performance.now();
    const mail = await pywebview.api.get_mail();
    r.bridge_ms = Math.round(performance.now() - t);
    card(mail);
    document.getElementById('status').textContent = '● prêt';
    // H3 : le script du mail ne s'est pas exécuté ; aucune image chargée.
    r.injected_script_ran = window.PWNED === true;
    r.images_in_page = document.images.length;
    // Une tentative d'injection volontaire en innerHTML est bloquée par la CSP ?
    const probe = document.createElement('div');
    probe.innerHTML = '<img src="https://pixel-espion.exemple/csp.png">';
    document.body.appendChild(probe);
    // H4 : micro
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: true });
      r.microphone = 'accessible'; s.getTracks().forEach(x => x.stop());
    } catch (e) { r.microphone = 'refusé : ' + e.name; }
    await new Promise(ok => setTimeout(ok, 1500));
    await pywebview.api.report(r);
  }
  window.addEventListener('pywebviewready', run);
</script></body></html>"""


class Api:
    def get_mail(self) -> dict[str, str]:
        RESULTS["window_ready_s"] = round(time.perf_counter() - START, 2)
        return {
            "subject": "Facture à valider avant vendredi",
            "sender": "Léa Dubois <lea.dubois@exemple.com>",
            "date": "lun. 14/12 09:12",
            "body": TRAPPED_BODY,
        }

    def report(self, page_results: dict[str, object]) -> None:
        RESULTS.update(page_results)
        OUT.write_text(json.dumps(RESULTS, ensure_ascii=False, indent=1), encoding="utf-8")
        print("RÉSULTATS :", RESULTS, flush=True)
        threading.Timer(6.0, lambda: window.destroy()).start()  # laisser Hamza regarder


# Chargée depuis un FICHIER (pas en texte) : le navigateur la juge « sûre » et donne accès au
# micro, toujours sans serveur réseau (sonde mic_probe.py).
PAGE_FILE = Path(__file__).parent / "page.html"
PAGE_FILE.write_text(PAGE, encoding="utf-8")
window = webview.create_window(
    "Kai", url=str(PAGE_FILE), js_api=Api(), width=1100, height=640, background_color="#0b1020"
)
webview.start(private_mode=True)
