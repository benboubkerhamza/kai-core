"""Sonde micro (jetable) : la page accède-t-elle au micro selon la façon de la charger ?"""

import json
import sys
import threading
from pathlib import Path

import webview

HERE = Path(__file__).parent
PAGE = HERE / "mic.html"
PAGE.write_text(
    """<!DOCTYPE html><html><body><p id="s">test micro</p><script>
window.addEventListener('pywebviewready', async () => {
  let r;
  if (!window.isSecureContext) r = 'contexte non sûr';
  else if (!navigator.mediaDevices) r = 'mediaDevices absent';
  else { try { const s = await navigator.mediaDevices.getUserMedia({audio:true});
         r = 'accessible'; s.getTracks().forEach(t => t.stop()); }
         catch (e) { r = 'refusé : ' + e.name; } }
  await pywebview.api.report(r);
});
</script></body></html>""",
    encoding="utf-8",
)
mode = sys.argv[1]


class Api:
    def report(self, result: str) -> None:
        print(json.dumps({"mode": mode, "micro": result}, ensure_ascii=False), flush=True)
        threading.Timer(0.5, lambda: window.destroy()).start()


window = webview.create_window("sonde micro", url=str(PAGE), js_api=Api())
webview.start(http_server=(mode == "serveur-local"), private_mode=True)
