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

Link: GET /save?p_name=..&p_price=0.05&p_comm=0&p_admin=0&p_nb=0.1&p_freq=0&p_infl=0&p_case=base&p_scope=..[&p_plan=24]
Values are shares (0.05 = +5%). GET /health answers "ok".

Plans (2026-12-03): the form asks where the save goes: into an existing plan (preselected when the page was changing
plan p_plan) or a new plan with the typed name. Saved plans reach the published report with one refresh: the
report's "Update report" button opens GET /update, which starts the refresh (one at a time; clicks during a refresh
are covered by one more) and shows when it is ready (press F5). Several saves need one update.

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
LIST_URL = CFG.get("list_url", "")   # the Saved Scenarios paginated report: the saved page links to it
REFRESH_SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "refresh_scenarios_desktop.ps1"
REFRESH_SERVER = bool(CFG.get("refresh_report_server", False))
SERVER_SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "refresh_scenarios_server.ps1"


class ServerRefresh:
    """Refreshes the published report on Report Server after a save (whole model, so it takes a while).
    One refresh at a time: saves made while one runs are covered by one more refresh when it ends. The save page asks
    /refresh-status whether a refresh that started after its save has finished."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.running = self.pending = False
        self.ok_started = 0.0                 # start time of the last refresh that finished well
        self.fail_started, self.fail_msg = 0.0, ""

    def request(self) -> None:
        with self.lock:
            if self.running:
                self.pending = True
                return
            self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        import subprocess
        retried = False
        while True:
            started = time.time()
            try:
                out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                      str(SERVER_SCRIPT)], capture_output=True, text=True, timeout=1200)
                lines = (out.stdout.strip() or out.stderr.strip() or "failed: no output").splitlines()
                last, ok = lines[-1], out.returncode == 0
            except Exception as e:
                last, ok = f"failed: {e}", False
            print(f"  Report Server refresh: {last}", flush=True)
            if not ok and not retried:
                # Report Server's first refresh after the report is uploaded again often stops with an internal error
                # (seen 2026-12-03, twice); the next one works. So one failure is retried once before it is reported.
                retried = True
                print("  Report Server refresh: trying once more", flush=True)
                continue
            with self.lock:
                if ok:
                    self.ok_started = started
                else:
                    self.fail_started, self.fail_msg = started, last
                if self.pending:
                    self.pending = False
                    continue
                self.running = False
                return

    def status(self, saved_at: float) -> dict:
        with self.lock:
            if self.ok_started >= saved_at:
                return {"state": "ready"}
            if self.fail_started >= saved_at and not self.running:
                return {"state": "failed", "message": self.fail_msg}
            return {"state": "updating"}


server_refresh = ServerRefresh()

STATUS_SCRIPT = """<p id='rs'><b>Updating the report on Report Server&hellip;</b> This takes a minute or two.</p>
<script>
(function poll(){fetch('/refresh-status?after=%s').then(function(r){return r.json()}).then(function(s){
var el=document.getElementById('rs');
if(s.state==='ready'){el.innerHTML="<b style='color:#067647'>Ready.</b> Press F5 on the report: the saved plans are in the Scenario list. You can close this tab.";}
else if(s.state==='failed'){el.innerHTML="<b style='color:#B42318'>The report could not be refreshed.</b> Your saves are kept; they show after the next scheduled refresh. ("+s.message.replace(/</g,'&lt;')+")";}
else{setTimeout(poll,4000);}}).catch(function(){setTimeout(poll,8000);});})();
</script>"""
UPDATE_NOTE = ("<p>Saved changes reach the report when it is updated: click <b>Update report</b> on the What-If page "
               "(or <a href='/update'>update it now</a>) after your last save. Several saves need one update.</p>")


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
    """A slider the link leaves out (or sends empty) is not set by this save: with a plan picked, the What-If page
    sends only the sliders the user moved, and the others keep the plan's values (SET_FIELDS)."""
    values, bad, sets = {}, [], []
    for key, col in NUMBERS.items():
        raw = (query.get(key) or [""])[0].strip()
        if raw:
            sets.append(col)
        try:
            values[col] = round(float(raw or "0"), 4)
        except ValueError:
            bad.append(f"{key} = '{raw}' is not a number")
    for key, col in TEXTS.items():
        text = (query.get(key) or [""])[0].strip()
        values[col] = text[:MAX_TEXT[col]] or None
    if values["PRICE_CASE"]:
        sets.append("PRICE_CASE")
    values["PRICE_CASE"] = values["PRICE_CASE"] or "base"
    values["SET_FIELDS"] = ",".join(sets)
    if not sets:
        bad.append("no slider was changed: move a slider before saving")
    values["STATUS"] = "draft"
    # where the save goes: p_target "plan" + p_plan (an existing plan's #id), else a new plan named p_name
    plan = (query.get("p_plan") or [""])[0].strip()
    target = (query.get("p_target") or ["plan" if plan else "new"])[0]
    values["PLAN_ID"] = values["BASE_PLAN_ID"] = None
    if plan and not plan.isdigit():
        bad.append(f"p_plan = '{plan}' is not a plan number")
    elif target == "plan" and plan:
        values["PLAN_ID"] = int(plan)
    # a new plan may start from the plan the page showed (p_base, the "Start from" tick box)
    base = (query.get("p_base") or [""])[0].strip()
    if target != "plan" and base:
        if base.isdigit():
            values["BASE_PLAN_ID"] = int(base)
        else:
            bad.append(f"p_base = '{base}' is not a plan number")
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
    sets = set(filter(None, (v.get("SET_FIELDS") or "").split(","))) or None
    keep = "not changed (kept from the plan)" if v.get("PLAN_ID") or v.get("BASE_PLAN_ID") else "not changed"
    show = lambda c, x: x if sets is None or c in sets else keep   # noqa: E731
    pct = lambda c: show(c, f"{v[c]:+.2%}")   # noqa: E731
    rows = ([("Name", v["SCENARIO_NAME"])] if with_name else []) + [
            ("Price change", pct("PRICE_CHANGE")), ("Commission change", pct("COMMISSION_CHANGE")),
            ("Admin change", pct("ADMIN_CHANGE")), ("New business growth", pct("NB_GROWTH")),
            ("Claim frequency trend", pct("FREQUENCY_TREND")), ("Claims inflation", pct("CLAIMS_INFLATION")),
            ("Price reaction", show("PRICE_CASE", v["PRICE_CASE"])), ("Selection", v.get("SCOPE") or "")]
    return "<table>" + "".join(f"<tr><td>{a}</td><td>{html.escape(str(b))}</td></tr>" for a, b in rows) + "</table>"


def form(query: dict, values: dict) -> str:
    """The page the Save button opens: the values from the link (carried on in hidden fields), where they go (an
    existing plan or a new one with a name) and a note."""
    keep = "".join(f"<input type='hidden' name='{k}' value='{html.escape((query.get(k) or [''])[0], quote=True)}'>"
                   for k in list(NUMBERS) + ["p_case", "p_scope"])
    shown = values.get("PLAN_ID")          # the plan the What-If page showed (the link's p_plan)
    names = dict(scenarios.plans_list())
    # a test of the plan on segments it does not cover (p_test): the new plan holds only the tested selection
    test = (query.get("p_test") or [""])[0] == "1"
    name = html.escape(values.get("SCENARIO_NAME") or "", quote=True)
    plans = scenarios.plans_list()
    pick = values.get("PLAN_ID")
    into = pick is not None and any(p == pick for p, _ in plans)
    options = "".join(f"<option value='{p}'{' selected' if p == pick else ''}>{html.escape(n)} (#{p})</option>"
                      for p, n in plans)
    where = ("<label>Save into</label>"
             f"<div><input type='radio' id='tp' name='p_target' value='plan'{' checked' if into else ''}"
             f"{'' if plans else ' disabled'} onclick=\"document.getElementById('n').required=false\"> "
             f"<label for='tp' style='display:inline;font-weight:400'>an existing plan</label> "
             f"<select name='p_plan' onfocus=\"document.getElementById('tp').checked=true;"
             f"document.getElementById('n').required=false\">{options}</select></div>"
             f"<div style='margin-top:8px'><input type='radio' id='tn' name='p_target' value='new'"
             f"{'' if into else ' checked'} onclick=\"document.getElementById('n').required=true\"> "
             "<label for='tn' style='display:inline;font-weight:400'>a new plan named</label></div>"
             f"<input type='text' id='n' name='p_name' value='{name}' maxlength='100'{'' if into else ' required'} "
             "onfocus=\"this.select();document.getElementById('tn').checked=true;this.required=true\">"
             + (f"<div style='margin-top:8px'><input type='checkbox' id='b' name='p_base' value='{shown}'{'' if test else ' checked'}> "
                f"<label for='b' style='display:inline;font-weight:400'>New plan starts from "
                f"{html.escape(names[shown])} (#{shown}): its segments and values, plus this save</label></div>"
                if shown in names else "")
             + "<p style='margin:6px 0 0'>The values apply to the selection below. In a plan, a later save of the same "
             "slider for the same segment replaces the earlier one; sliders not changed keep the plan's values, and "
             "segments the plan does not cover stay at no change.</p>")
    return ("<form method='post' action='/save'>" + keep + where +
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
        if url.path == "/refresh-status":
            import json
            try:
                after = float((parse_qs(url.query).get("after") or ["0"])[0])
            except ValueError:
                after = 0.0
            return self.send(200, json.dumps(server_refresh.status(after)).encode(), "application/json")
        if url.path == "/update":
            # the report's "Update report" button: one refresh of the published report brings in every save so far
            if not CFG.get("report_portal_url") or not CFG.get("report_path"):
                return self.send(200, page("Update report", "<p>Not set up on this machine: [scenarios] "
                                           "report_portal_url and report_path in config.local.toml.</p>", False))
            now = time.time()
            server_refresh.request()
            print(f"  update requested by {self.user()}", flush=True)
            return self.send(200, page("Updating the report", "<p>Every plan saved so far is brought into the "
                                       "report.</p>" + STATUS_SCRIPT % now, None))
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
        plan = values.get("PLAN_ID")
        title = f"Saved into plan #{plan}" if plan is not None else f"Saved as new plan #{new_id}" + (
            f" (starts from plan #{values['BASE_PLAN_ID']})" if values.get("BASE_PLAN_ID") else "")
        print(f"  saved #{new_id} ({'plan #' + str(plan) if plan is not None else 'new plan'}) by {who}", flush=True)
        if CFG.get("update_mode", "") == "manual":   # the chosen way (2026-12-03): one Update report after the saves
            self.send(200, page(title, summary(values, with_name=plan is None) + UPDATE_NOTE, True))
        elif REFRESH_SERVER:   # the published report: the page follows the refresh and says when to press F5
            server_refresh.request()
            desktop = " In Power BI Desktop it is in the Scenario list in a few seconds." if REFRESH_DESKTOP else ""
            self.send(200, page(f"Scenario #{new_id} saved", summary(values) + f"<p>Saved as a draft.{desktop}</p>"
                                + STATUS_SCRIPT % now, True))
        elif LIST_URL:   # the chosen way: the live list opens the report on the scenario, no refresh needed
            self.send(200, page(f"Scenario #{new_id} saved", summary(values) +
                                "<p>Saved as a draft. It is already in the <a href='" + html.escape(LIST_URL, quote=True)
                                + "'>Saved Scenarios list</a>: click its name there to open the report on it. "
                                "You can close this tab.</p>", True))
        else:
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
