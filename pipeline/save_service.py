"""
pipeline/save_service.py - saves a What-If scenario from the report's Save link (stand-in for the APEX page)
==========================================================================================================
Power BI cannot write data. The What-If page's "Save as scenario" button opens a link ([WI Save Link]) with the
slider values; this small web service shows them with a Name box (the default name already typed) and a Note box.
Save checks the values with the same rules as step 27, adds the row to dbo.Scenarios (or
<data>/scenarios_saved.csv without [results_db]), rewrites dim_scenario.csv and shows "Scenario saved"; the name
becomes the Scenario slicer's label ("Growth plan (#15, draft)"). Refresh the report (or use DirectQuery on dim_scenario) and the scenario is in the Scenario slicer.
When the APEX page exists, point [scenarios] save_url at it instead: nothing in the report changes.

Start it (leave the window open; Ctrl+C stops it):
    $env:AMAN_SOURCE = "oracle"; .venv\\Scripts\\python.exe pipeline\\save_service.py
and set, per machine, in config.local.toml:
    [scenarios]
    save_url = "http://localhost:8050/save"
then run step 27 once (python pipeline\\27_scenarios.py) so the report's link uses it.

Link: GET /save?p_name=..&p_price=0.05&p_comm=0&p_admin=0&p_nb=0.1&p_freq=0&p_infl=0&p_case=base&p_scope=..
Values are shares (0.05 = +5%). GET /health answers "ok".

Who saved: the header named in [scenarios] user_header when a front server with Windows sign-in (IIS) sets it,
else the Windows account running this service. By default it listens on this computer only (service_host).
The link carries slider values and the selection only, never customer data.
"""
from __future__ import annotations

import getpass
import html
import importlib
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import S  # noqa: E402

scenarios = importlib.import_module("27_scenarios")
CFG = S.config.get("scenarios", {})
HOST = CFG.get("service_host", "127.0.0.1")
PORT = int(CFG.get("service_port", 8050))
USER_HEADER = CFG.get("user_header", "")
DUPLICATE_SECONDS = float(CFG.get("duplicate_seconds", 10))
REFRESH_DESKTOP = bool(CFG.get("refresh_desktop", False))
REFRESH_SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "refresh_scenarios_desktop.ps1"


def refresh_desktop() -> None:
    """Reloads only dim_scenario in the open Power BI Desktop, so the new scenario shows on the next click."""
    import subprocess
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(REFRESH_SCRIPT)],
                             capture_output=True, text=True, timeout=120)
        print("  " + (out.stdout.strip() or out.stderr.strip() or "refresh: no output").replace("\n", "\n  "),
              flush=True)
    except Exception as e:
        print(f"  refresh of the open report failed: {e}", flush=True)

# link parameter -> scenario column, and how to read it
NUMBERS = {"p_price": "PRICE_CHANGE", "p_comm": "COMMISSION_CHANGE", "p_admin": "ADMIN_CHANGE", "p_nb": "NB_GROWTH",
           "p_freq": "FREQUENCY_TREND", "p_infl": "CLAIMS_INFLATION"}
TEXTS = {"p_name": "SCENARIO_NAME", "p_case": "PRICE_CASE", "p_scope": "SCOPE", "p_note": "NOTE"}
MAX_TEXT = {"SCENARIO_NAME": 100, "PRICE_CASE": 20, "SCOPE": 400, "NOTE": 400}

_recent: dict[tuple, float] = {}       # (user, values) -> time saved: a double click is ignored
_lock = threading.Lock()               # one save at a time (the CSV fallback and dim_scenario.csv are files)


def read_values(query: dict) -> tuple[dict, list[str]]:
    values, bad = {}, []
    for key, col in NUMBERS.items():
        raw = (query.get(key) or ["0"])[0].strip() or "0"
        try:
            values[col] = round(float(raw), 4)
        except ValueError:
            bad.append(f"{key} = '{raw}' is not a number")
    for key, col in TEXTS.items():
        text = (query.get(key) or [""])[0].strip()
        values[col] = text[:MAX_TEXT[col]] or None
    values["PRICE_CASE"] = values["PRICE_CASE"] or "base"
    values["STATUS"] = "draft"
    return values, bad


STYLE = """body{font:15px 'Segoe UI',Arial,sans-serif;color:#1A1A1A;margin:0;background:#F2F2F2}
.top{background:#1A1A1A;color:#fff;padding:18px 28px;display:flex;gap:14px;align-items:center}
.top i{width:12px;height:40px;border-radius:6px;background:#DB0032}.top b{font-size:22px}
.card{background:#fff;border-radius:16px;margin:24px 28px;padding:22px 26px;max-width:640px}
h1{font-size:20px;margin:0 0 10px}h1.ok{color:#067647}h1.no{color:#B42318}
table{border-collapse:collapse;margin:6px 0 4px}td{padding:4px 18px 4px 0}td:first-child{color:#666}
p{color:#475467}label{display:block;font-weight:600;margin:16px 0 6px}
input[type=text],textarea{width:100%;box-sizing:border-box;border:1px solid #BDBDBD;border-radius:8px;padding:9px 11px;
font:15px 'Segoe UI',Arial,sans-serif}textarea{height:64px;resize:vertical}
.btns{margin-top:18px;display:flex;gap:10px}
button{height:38px;padding:0 22px;border-radius:19px;border:0;font:600 14px 'Segoe UI',Arial,sans-serif;cursor:pointer}
.save{background:#DB0032;color:#fff}.cancel{background:#E6E6E6;color:#333}"""


def page(title: str, body: str, ok: bool | None, close: bool = False) -> bytes:
    kind = "" if ok is None else ("ok" if ok else "no")
    shut = "<script>setTimeout(function(){window.close()},2500)</script>" if close else ""
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{STYLE}"
            f"</style></head><body><div class='top'><i></i><b>What-If scenario</b></div><div class='card'>"
            f"<h1 class='{kind}'>{html.escape(title)}</h1>{body}</div>{shut}</body></html>").encode("utf-8")


def summary(v: dict, with_name: bool = True) -> str:
    pct = lambda x: f"{x:+.2%}"   # noqa: E731
    rows = ([("Name", v["SCENARIO_NAME"])] if with_name else []) + [
            ("Price change", pct(v["PRICE_CHANGE"])), ("Commission change", pct(v["COMMISSION_CHANGE"])),
            ("Admin change", pct(v["ADMIN_CHANGE"])), ("New business growth", pct(v["NB_GROWTH"])),
            ("Claim frequency trend", pct(v["FREQUENCY_TREND"])), ("Claims inflation", pct(v["CLAIMS_INFLATION"])),
            ("Price reaction", v["PRICE_CASE"]), ("Selection", v.get("SCOPE") or "")]
    return "<table>" + "".join(f"<tr><td>{a}</td><td>{html.escape(str(b))}</td></tr>" for a, b in rows) + "</table>"


def form(query: dict, values: dict) -> str:
    """The page the Save button opens: the values from the link (carried on in hidden fields), a name and a note."""
    keep = "".join(f"<input type='hidden' name='{k}' value='{html.escape((query.get(k) or [''])[0], quote=True)}'>"
                   for k in list(NUMBERS) + ["p_case", "p_scope"])
    name = html.escape(values.get("SCENARIO_NAME") or "", quote=True)
    return ("<form method='post' action='/save'>" + keep +
            f"<label for='n'>Name</label><input type='text' id='n' name='p_name' value='{name}' maxlength='100' "
            "required autofocus onfocus='this.select()'>"
            "<label for='t'>Note (optional)</label><textarea id='t' name='p_note' maxlength='400'></textarea>"
            "<div class='btns'><button class='save' type='submit'>Save</button>"
            "<button class='cancel' type='button' onclick='window.close()'>Cancel</button></div></form>"
            "<label>Values being saved (from the What-If page)</label>" + summary(values, with_name=False) +
            "<p>Saved as a draft. Close this tab to cancel.</p>")


class Handler(BaseHTTPRequestHandler):
    server_version = "AmanScenarioSave/1"

    def send(self, code: int, body: bytes, kind: str = "text/html; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def user(self) -> str:
        if USER_HEADER and self.headers.get(USER_HEADER):
            return self.headers[USER_HEADER][:200]
        return f"{getpass.getuser()} (save service)"

    def refuse(self, problems: list[str]) -> None:
        self.send(400, page("Scenario not saved", "<p>" + "<br>".join(map(html.escape, problems)) + "</p>", False))

    def do_GET(self) -> None:  # noqa: N802
        """The Save button's link: show the values and ask for a name (nothing is saved yet)."""
        url = urlparse(self.path)
        if url.path == "/health":
            return self.send(200, b"ok", "text/plain")
        if url.path != "/save":
            return self.send(404, page("Not found", "<p>Use the Save button on the What-If page.</p>", False))
        query = parse_qs(url.query)
        values, bad = read_values(query)
        if not bad:   # check before the user types a name
            bad = scenarios.problems(values, scenarios.price_grid(), scenarios.cases())
        if bad:
            return self.refuse(bad)
        self.send(200, page("Save as scenario", form(query, values), None))

    def do_POST(self) -> None:  # noqa: N802
        """The form's Save: check again and save."""
        if urlparse(self.path).path != "/save":
            return self.send(404, page("Not found", "<p>Use the Save button on the What-If page.</p>", False))
        length = min(int(self.headers.get("Content-Length") or 0), 20000)
        query = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
        values, bad = read_values(query)
        if bad:
            return self.refuse(bad)
        who = self.user()
        values["SAVED_BY"] = who
        key = (who, tuple(sorted((k, str(v)) for k, v in values.items() if k != "SAVED_BY")))
        with _lock:
            now = time.time()
            for k in [k for k, t in _recent.items() if now - t > DUPLICATE_SECONDS]:
                del _recent[k]
            if key in _recent:
                return self.send(200, page("Already saved", "<p>These values were saved a moment ago; not saved "
                                           "twice. You can close this tab.</p>" + summary(values), True, close=True))
            try:
                new_id, problems = scenarios.save(values)
            except Exception as e:   # database down, file locked: say so, keep running
                return self.send(500, page("Scenario not saved", f"<p>Could not save: {html.escape(str(e))}</p>",
                                           False))
            if problems:
                return self.refuse(problems)
            _recent[key] = now
        print(f"  saved #{new_id} '{values['SCENARIO_NAME']}' by {who}", flush=True)
        where = ("It is in the Scenario list in a few seconds: go back to the report and click it."
                 if REFRESH_DESKTOP else "Refresh the report to see it in the Scenario list.")
        self.send(200, page(f"Scenario #{new_id} saved", summary(values) + f"<p>Saved as a draft. {where} "
                            "This tab closes by itself; if it stays open, you can close it.</p>", True, close=True))
        if REFRESH_DESKTOP:
            threading.Thread(target=refresh_desktop, daemon=True).start()

    def log_message(self, fmt: str, *args) -> None:   # keep the window quiet: one line per save is printed above
        pass


def main() -> None:
    where = "results database (dbo.Scenarios)" if scenarios.settings_db.configured() else scenarios.LOCAL_FILE
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Scenario save service on http://{HOST}:{PORT}/save  ->  {where}  (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
