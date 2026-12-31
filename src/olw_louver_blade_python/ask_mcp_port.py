import json
from pathlib import Path
import urllib.error
import urllib.request
import os
from pathlib import Path

DIR = Path(os.environ["APPDATA"]) / "Skraft" / "control"
PORT = (DIR / "current.port").read_text().strip()
TOKEN = (DIR / f"{PORT}.token").read_text().strip()



def skraft(method, **params):
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/call",
        data=json.dumps({"method": method, "params": params}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "X-Skraft": "1",
            "X-Skraft-Client": "mon-script",  # nom affiché dans le journal
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req) as r:
            body = r.read()
            content_type = r.headers.get_content_type()

        if content_type == "image/png":
            return body  # captures d'écran

        return json.loads(body)["result"]

    except urllib.error.HTTPError as e:
        raise RuntimeError(json.loads(e.read())["error"]) from None


# Un panneau de 600 × 400 × 18 mm
skraft(
    "tool.input",
    inputs=[
        {"tool": "cuboid"},
        {"click": {"at": [0, 0, 0]}},
        {"click": {"at": [600, 400, 0]}},
        {"vcb": "18"},
    ],
)
skraft("app.wait", idle=True)  # attendre la fin du calcul
print(skraft("model.geometry"))
