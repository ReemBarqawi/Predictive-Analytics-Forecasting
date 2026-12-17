"""Builds powerbi/deneb/segment_picker.vega.json (Vega, for Deneb).

Run: .venv/Scripts/python.exe powerbi/deneb/segment_picker_gen.py powerbi/deneb/segment_picker.vega.json
Edit this file, not the JSON: the long click expressions are put together here."""
import json, sys

OUT = sys.argv[1]
FONT = "Segoe UI"


def S(x):
    return {"signal": x}


def V(x):
    return {"value": x}


def E(x):
    """number/bool -> value, '=expr' -> signal, other str -> value"""
    if isinstance(x, str) and x.startswith("="):
        return S(x[1:])
    return V(x)


def text(x, y, t, size=11, weight=400, fill="#1B1F24", align="left", limit=None, frm=None, name=None,
         baseline="alphabetic", extra=None, opacity=None):
    enc = {"x": E(x), "y": E(y), "text": E(t), "fontSize": E(size), "fontWeight": V(weight), "fill": E(fill),
           "align": V(align), "baseline": V(baseline), "font": V(FONT)}
    if limit is not None:
        enc["limit"] = E(limit)
    if opacity is not None:
        enc["opacity"] = E(opacity)
    if extra:
        enc.update(extra)
    m = {"type": "text", "interactive": name is not None, "encode": {"update": enc}}
    if name:
        m["name"] = name
    if frm:
        m["from"] = {"data": frm}
    return m


def rect(x, y, w, h, fill, stroke=None, sw=1, r=0, frm=None, name=None, extra=None, hover=None):
    enc = {"x": E(x), "y": E(y), "width": E(w), "height": E(h), "fill": E(fill), "cornerRadius": V(r)}
    if stroke:
        enc["stroke"] = E(stroke)
        enc["strokeWidth"] = E(sw)
    if extra:
        enc.update(extra)
    m = {"type": "rect", "interactive": name is not None, "encode": {"update": enc}}
    if hover:
        m["encode"]["hover"] = hover
    if name:
        m["name"] = name
    if frm:
        m["from"] = {"data": frm}
    return m


def csv(d):
    """',k1,k2,' of the Option Keys in data set d (',' when empty)"""
    return f"(',' + join(pluck(data('{d}'), 'Option Key'), ',') + (length(data('{d}')) ? ',' : ''))"


def cat(*parts):
    """joins comma-wrapped key lists"""
    out = parts[0]
    for p in parts[1:]:
        out = f"({out} + slice({p}, 1))"
    return out


def apply(keys):
    """cross-filter PP Choice Seg to the rows whose Option Key is in the comma-wrapped list
    (limit 2500, Deneb's most: picks + the marker rows of a zone easily pass the default 50)"""
    return (f"({keys}) == ',' ? pbiCrossFilterClear() : pbiCrossFilterApply(event, 'indexof(\"' + ({keys}) + "
            f"'\", \",\" + datum[\"Option Key\"] + \",\") >= 0', {{limit: 2500}})")


def pct(x):
    return f"format({x}, '.2%')"


def eff(newP, newC, on_txt="'Current · '"):
    """the whole portfolio with this choice, against NO price change anywhere (the page's 'Today's ratio' and
    'Extra profit' cards), so the current choice shows the same extra profit as the card and no sum is left to the user"""
    r = f"(({newC}) / ({newP}))"
    dp = f"(({r} - keepR) * 100)"
    dm = f"((({newP}) - ({newC})) - (T.pKeep - T.cKeep))"
    return (f"'Portfolio ' + format({r}, '.2%') + ' (' + ({dp} >= 0 ? '+' : '−') + format(abs({dp}), '.2f') + ' pts) · extra profit ' + "
            f"({dm} >= 0 ? '+' : '−') + format(abs({dm}) / 1e6, ',.2f') + 'M'")


BLUE, KEEPC, OPTC, WIC = "#2F5BEA", "#4B5563", "#1E3FB0", "#5B7FE0"
RED, PINK, INK, SUB, EFF = "#C0262D", "#FDECEE", "#1B1F24", "#5B6470", "#374151"
FILL_OF = f"(datum.slot == 0 ? '{KEEPC}' : datum.slot == 1 ? '{OPTC}' : '{WIC}')"

signals = [
    {"name": "boxW", "init": "containerSize()[0] || 1240",
     "on": [{"events": "window:resize", "update": "containerSize()[0] || boxW"}]},
    {"name": "boxH", "init": "containerSize()[1] || 820",
     "on": [{"events": "window:resize", "update": "containerSize()[1] || boxH"}]},
    {"name": "width", "update": "max(boxW - 4, 980)"},
    {"name": "height", "update": "max(boxH - 4, 640)"},
    {"name": "top", "value": 0},
    {"name": "panelW", "update": "clamp(width * 0.3, 380, 480)"},
    {"name": "treeW", "update": "width - panelW - 14"},
    {"name": "panelX", "update": "treeW + 14"},
    {"name": "panelH", "update": "height - top"},
    {"name": "colGap", "update": "clamp((treeW - 40) * 0.04, 22, 56)"},
    {"name": "colW", "update": "clamp((treeW - 40 - 3 * colGap) / 4, 130, 320)"},
    {"name": "treeY", "value": 80},
    {"name": "area", "update": "panelH - treeY - 48"},
    {"name": "cnt1", "update": "length(data('n1'))"},
    {"name": "st1", "update": "clamp(area / max(1, cnt1), 58, 68)"},
    {"name": "mx1", "update": "max(0, cnt1 * st1 - area + 8)"},
    {"name": "selR1", "update": "length(data('n1sel')) ? data('n1sel')[0].rank : 0"},
    {"name": "sc1", "update": "selR1 > 0 ? clamp((selR1 - 1) * st1 - area / 2 + st1 / 2, 0, mx1) : 0", "on": [
        {"events": [{"type": "wheel", "markname": "node", "consume": True}, {"type": "wheel", "markname": "colBg", "consume": True}],
         "update": "datum.col == 1 ? clamp(sc1 + event.deltaY * (event.deltaMode == 1 ? st1 : 1), 0, mx1) : sc1"}]},
    {"name": "cnt2", "update": "length(data('n2'))"},
    {"name": "st2", "update": "clamp(area / max(1, cnt2), 58, 68)"},
    {"name": "mx2", "update": "max(0, cnt2 * st2 - area + 8)"},
    {"name": "selR2", "update": "length(data('n2sel')) ? data('n2sel')[0].rank : 0"},
    {"name": "sc2", "update": "selR2 > 0 ? clamp((selR2 - 1) * st2 - area / 2 + st2 / 2, 0, mx2) : 0", "on": [
        {"events": [{"type": "wheel", "markname": "node", "consume": True}, {"type": "wheel", "markname": "colBg", "consume": True}],
         "update": "datum.col == 2 ? clamp(sc2 + event.deltaY * (event.deltaMode == 1 ? st2 : 1), 0, mx2) : sc2"}]},
    {"name": "cnt3", "update": "length(data('n3'))"},
    {"name": "st3", "update": "clamp(area / max(1, cnt3), 58, 68)"},
    {"name": "mx3", "update": "max(0, cnt3 * st3 - area + 8)"},
    {"name": "selR3", "update": "length(data('n3sel')) ? data('n3sel')[0].rank : 0"},
    {"name": "sc3", "update": "selR3 > 0 ? clamp((selR3 - 1) * st3 - area / 2 + st3 / 2, 0, mx3) : 0", "on": [
        {"events": [{"type": "wheel", "markname": "node", "consume": True}, {"type": "wheel", "markname": "colBg", "consume": True}],
         "update": "datum.col == 3 ? clamp(sc3 + event.deltaY * (event.deltaMode == 1 ? st3 : 1), 0, mx3) : sc3"}]},
    {"name": "target", "update": "length(data('dataset')) && isValid(data('dataset')[0]['PP Target']) ? data('dataset')[0]['PP Target'] : 1"},
    # where the last click was (the Marker rows picked with it): one marker = that segment, all of a class = the class
    {"name": "nMark", "update": "length(data('markersOn'))"},
    {"name": "m0", "update": "nMark ? data('markersOn')[0] : null"},
    {"name": "mAgg", "update": "length(data('markAgg')) ? data('markAgg')[0] : null"},
    {"name": "focusZone", "update": "nMark && mAgg.nZone == 1 ? m0.Zone : ''"},
    {"name": "focusClass", "update": "nMark && mAgg.nZone == 1 && mAgg.nClass == 1 ? m0.Class : ''"},
    {"name": "focusType", "update": "nMark == 1 ? m0['Policy Type'] : ''"},
    {"name": "selZone", "update": "focusZone", "on": [
        {"events": {"type": "click", "markname": "node"}, "update": "datum.col == 0 ? '' : datum.col == 1 ? datum.key : selZone"},
        {"events": {"type": "click", "markname": "crumb"}, "update": "datum.i == 0 ? '' : selZone"}]},
    {"name": "selClass", "update": "focusClass", "on": [
        {"events": {"type": "click", "markname": "node"}, "update": "datum.col <= 1 ? '' : datum.col == 2 ? datum.key : selClass"},
        {"events": {"type": "click", "markname": "crumb"}, "update": "datum.i <= 1 ? '' : selClass"}]},
    {"name": "selType", "update": "focusType", "on": [
        {"events": {"type": "click", "markname": "node"}, "update": "datum.col <= 2 ? '' : datum.key"},
        {"events": {"type": "click", "markname": "crumb"}, "update": "datum.i <= 2 ? '' : selType"}]},
    {"name": "mode", "update": "selType != '' ? 'seg' : selZone != '' ? 'bulk' : 'none'"},
    {"name": "T", "update": "length(data('tot')) ? data('tot')[0] : {pAct: 1, cAct: 0, pKeep: 1, cKeep: 0, pDef: 1, cDef: 0, picks: 0}"},
    {"name": "curP", "update": "T.pAct"},
    {"name": "curC", "update": "T.cAct"},
    {"name": "curR", "update": "curC / curP"},
    {"name": "defR", "update": "T.cDef / T.pDef"},
    {"name": "keepR", "update": "T.cKeep / T.pKeep"},
    {"name": "seg", "update": "mode == 'seg' && length(data('segSel')) ? data('segSel')[0] : null"},
    {"name": "segNo", "update": "seg ? seg.SegNo : 0"},
    {"name": "wiShow", "update": "seg && seg.actNo >= 2 ? seg.actNo : 2"},
    {"name": "wiOpen", "value": False, "on": [
        {"events": {"type": "click", "markname": "segBtn"}, "update": "datum.slot == 2 && datum.avail && seg.nPlans > 1 ? !wiOpen : false"},
        {"events": {"type": "click", "markname": "node"}, "update": "false"},
        {"events": {"type": "click", "markname": "crumb"}, "update": "false"},
        {"events": {"type": "click", "markname": "planClose"}, "update": "false"}]},
    {"name": "SC", "update": "length(data('scopeAgg')) ? data('scopeAgg')[0] : null"},
    # decision card layout
    {"name": "btnY", "value": 92},
    {"name": "listY", "update": "btnY + 3 * 76"},
    {"name": "listMax", "update": "max(150, panelH - listY - 64 - 14 - 110)"},
    {"name": "nPlanRows", "update": "length(data('planRows'))"},
    {"name": "listH", "update": "wiOpen ? min(nPlanRows * 60 + 42, listMax) : 0"},
    {"name": "listScrollMax", "update": "max(0, nPlanRows * 60 - (listH - 42))"},
    {"name": "listScroll", "value": 0, "on": [
        {"events": [{"type": "wheel", "markname": "planBox", "consume": True},
                    {"type": "wheel", "markname": "planBtn", "consume": True}],
         "update": "clamp(listScroll + event.deltaY * (event.deltaMode == 1 ? 60 : 1), 0, listScrollMax)"},
        {"events": {"signal": "wiOpen"}, "update": "0"}]},
    {"name": "cardH", "update": "mode == 'seg' ? listY + (wiOpen ? listH + 10 : 0) + (wiOpen ? 3 : 4) * 17 + 22 : mode == 'bulk' ? listY + 38 : 96"},
    {"name": "picksY", "update": "top + cardH + 14"},
    {"name": "picksH", "update": "height - picksY"},
    {"name": "pickRowsMax", "update": "max(0, floor((picksH - 52 - 26) / 36))"},
    # key lists for the cross-filter (',k1,k2,')
    {"name": "pickedCsv", "update": csv("pickedAll")},
    {"name": "outCsv", "update": csv("pickedOut")},
    {"name": "markCsv", "update": f"selZone != '' ? {csv('markScope')} : ','"},
    {"name": "segMark", "update": "',' + (segNo * 100 + 99) + ','"},
    {"name": "segOther", "update": "seg && seg.pickNo >= 0 ? replace(pickedCsv, ',' + (segNo * 100 + seg.pickNo) + ',', ',') : pickedCsv"},
]

# clicks that change the picks (each sends one cross-filter to Power BI)
seg_keys = cat("segOther",
               "((datum.isDef || datum['Option No'] == seg.pickNo) ? ',' : ',' + datum['Option Key'] + ',')",
               "segMark")
bulk_keys = cat("outCsv",
                f"(datum.c == 'keep' ? {csv('skKeep')} : datum.c == 'opt' ? {csv('skOpt')} : {csv('skWi')})",
                "markCsv")
undo_keys = cat("replace(pickedCsv, ',' + (datum.SegNo * 100 + datum.pickNo) + ',', ',')", "markCsv")
signals.append({"name": "act", "on": [
    {"events": {"type": "click", "markname": "segBtn"},
     "update": f"!datum.avail || (datum.slot == 2 && seg.nPlans > 1) || (datum.isOn && !seg.hasPick) ? null : {apply(seg_keys)}"},
    {"events": {"type": "click", "markname": "planBtn"},
     "update": f"datum.isOn && !seg.hasPick ? null : {apply(seg_keys)}"},
    {"events": {"type": "click", "markname": "bulkBtn"},
     "update": f"datum.dis || datum.on ? null : {apply(bulk_keys)}"},
    {"events": {"type": "click", "markname": "undo"}, "update": apply(undo_keys)},
]})

IN_SCOPE = ("(selZone == '' || datum.Zone == selZone) && (selClass == '' || datum.Class == selClass) && "
            "(selType == '' || datum['Policy Type'] == selType)")
TRUE = lambda f: f"(datum['{f}'] === true || datum['{f}'] == 'True' || datum['{f}'] == 'true')"

data = [
    {"name": "dataset"},
    {"name": "markersOn", "source": "dataset",
     "transform": [{"type": "filter", "expr": "datum['Option No'] == 99 && datum.__selected__ == 'on'"}]},
    {"name": "markAgg", "source": "markersOn",
     "transform": [{"type": "aggregate", "fields": ["Zone", "Class"], "ops": ["distinct", "distinct"], "as": ["nZone", "nClass"]}]},
    {"name": "markScope", "source": "dataset",
     "transform": [{"type": "filter", "expr": f"datum['Option No'] == 99 && {IN_SCOPE}"}]},
    {"name": "opts", "source": "dataset", "transform": [
        {"type": "filter", "expr": "datum['Option No'] != 99"},
        {"type": "formula", "as": "avail", "expr": TRUE("Available")},
        {"type": "formula", "as": "isDef", "expr": TRUE("Is Default")},
        {"type": "formula", "as": "on", "expr": "datum.__selected__ == 'on' && datum.avail ? 1 : 0"},
        {"type": "formula", "as": "onNo", "expr": "datum.on ? datum['Option No'] : -1"},
        {"type": "formula", "as": "planF", "expr": "datum['Option No'] >= 2 && datum.avail ? 1 : 0"},
        {"type": "joinaggregate", "groupby": ["SegNo"], "fields": ["onNo", "planF"], "ops": ["max", "sum"], "as": ["pickNo", "nPlans"]},
        {"type": "formula", "as": "active", "expr": "datum.pickNo >= 0 ? datum['Option No'] == datum.pickNo : datum.isDef"},
        {"type": "formula", "as": "prem", "expr": "isValid(datum['PP Cell Premium']) ? datum['PP Cell Premium'] : 0"},
        {"type": "formula", "as": "cost", "expr": "isValid(datum['PP Cell CR']) ? datum['PP Cell CR'] * datum.prem : 0"},
        {"type": "formula", "as": "slot", "expr": "min(datum['Option No'], 2)"},
        {"type": "formula", "as": "inScope", "expr": IN_SCOPE},
        {"type": "formula", "as": "pAct", "expr": "datum.active ? datum.prem : 0"},
        {"type": "formula", "as": "cAct", "expr": "datum.active ? datum.cost : 0"},
        {"type": "formula", "as": "pKeep", "expr": "datum['Option No'] == 0 ? datum.prem : 0"},
        {"type": "formula", "as": "cKeep", "expr": "datum['Option No'] == 0 ? datum.cost : 0"},
        {"type": "formula", "as": "pOpt", "expr": "datum['Option No'] == 1 ? datum.prem : 0"},
        {"type": "formula", "as": "cOpt", "expr": "datum['Option No'] == 1 ? datum.cost : 0"},
        {"type": "formula", "as": "pNew", "expr": "datum['Option No'] == 2 && datum.avail ? datum.prem : 0"},
        {"type": "formula", "as": "cNew", "expr": "datum['Option No'] == 2 && datum.avail ? datum.cost : 0"},
        {"type": "formula", "as": "pDef", "expr": "datum.isDef ? datum.prem : 0"},
        {"type": "formula", "as": "cDef", "expr": "datum.isDef ? datum.cost : 0"},
        {"type": "formula", "as": "actNo", "expr": "datum.active ? datum['Option No'] : -1"},
        {"type": "formula", "as": "defNo", "expr": "datum.isDef ? datum['Option No'] : -1"},
    ]},
    {"name": "actRows", "source": "opts", "transform": [{"type": "filter", "expr": "datum.active"}]},
    {"name": "pickedAll", "source": "opts", "transform": [{"type": "filter", "expr": "datum.on"}]},
    {"name": "pickedOut", "source": "opts", "transform": [{"type": "filter", "expr": "datum.on && !datum.inScope"}]},
    # what a whole-zone / whole-class button picks (a segment's default is never picked: it is what no pick means)
    {"name": "skKeep", "source": "opts", "transform": [{"type": "filter", "expr": "datum.inScope && datum['Option No'] == 0 && !datum.isDef"}]},
    {"name": "skOpt", "source": "opts", "transform": [{"type": "filter", "expr": "datum.inScope && datum['Option No'] == 1 && !datum.isDef"}]},
    {"name": "skWi", "source": "opts", "transform": [{"type": "filter", "expr":
        "datum.inScope && ((datum.nPlans > 0 && datum['Option No'] == 2 && datum.avail && !datum.isDef) || (datum.nPlans == 0 && datum.on))"}]},
    {"name": "segs", "source": "opts", "transform": [
        {"type": "aggregate", "groupby": ["SegNo", "Zone", "Class", "Policy Type", "pickNo", "nPlans"],
         "fields": ["pAct", "cAct", "pKeep", "cKeep", "pOpt", "cOpt", "pNew", "cNew", "pDef", "cDef", "actNo", "defNo"],
         "ops": ["sum"] * 10 + ["max", "max"],
         "as": ["pAct", "cAct", "pKeep", "cKeep", "pOpt", "cOpt", "pNew", "cNew", "pDef", "cDef", "actNo", "defNo"]},
        {"type": "formula", "as": "hasPick", "expr": "datum.pickNo >= 0"},
        {"type": "formula", "as": "pickN", "expr": "datum.pickNo >= 0 ? 1 : 0"},
        {"type": "formula", "as": "pWi", "expr": "datum.nPlans > 0 ? datum.pNew : datum.pAct"},
        {"type": "formula", "as": "cWi", "expr": "datum.nPlans > 0 ? datum.cNew : datum.cAct"},
        {"type": "formula", "as": "inScope", "expr": IN_SCOPE},
        {"type": "formula", "as": "isKeep", "expr": "datum.actNo == 0 ? 1 : 0"},
        {"type": "formula", "as": "isOpt", "expr": "datum.actNo == 1 ? 1 : 0"},
        {"type": "formula", "as": "isWi", "expr": "datum.nPlans == 0 || datum.actNo == 2 ? 1 : 0"},
        {"type": "formula", "as": "hasWi", "expr": "datum.nPlans > 0 ? 1 : 0"},
        {"type": "lookup", "from": "actRows", "key": "SegNo", "fields": ["SegNo"], "values": ["Plan Label"], "as": ["actLabel"]},
        {"type": "formula", "as": "pickTxt", "expr": "datum.hasPick ? (datum.actNo == 0 ? 'Keep' : datum.actNo == 1 ? 'Optimal' : 'What-If ' + datum.actLabel) : ''"},
    ]},
    {"name": "tot", "source": "segs", "transform": [
        {"type": "aggregate", "fields": ["pAct", "cAct", "pKeep", "cKeep", "pDef", "cDef", "pickN"],
         "ops": ["sum"] * 7, "as": ["pAct", "cAct", "pKeep", "cKeep", "pDef", "cDef", "picks"]}]},
    {"name": "segSel", "source": "segs", "transform": [{"type": "filter", "expr": "datum.inScope"}]},
    {"name": "scopeAgg", "source": "segs", "transform": [
        {"type": "filter", "expr": "datum.inScope"},
        {"type": "aggregate", "fields": ["pAct", "cAct", "pKeep", "cKeep", "pOpt", "cOpt", "pWi", "cWi", "pickN", "hasWi", "isKeep", "isOpt", "isWi", "SegNo"],
         "ops": ["sum"] * 10 + ["min", "min", "min", "count"],
         "as": ["pAct", "cAct", "pKeep", "cKeep", "pOpt", "cOpt", "pWi", "cWi", "picks", "nW", "allKeep", "allOpt", "allWi", "n"]}]},
    # decomposition tree: Portfolio > Zone > Class > Policy type
    {"name": "n0", "source": "segs", "transform": [
        {"type": "aggregate", "fields": ["pKeep", "pAct", "cAct", "pickN", "SegNo"], "ops": ["sum", "sum", "sum", "sum", "count"], "as": ["v", "pAct", "cAct", "picks", "n"]},
        {"type": "formula", "as": "key", "expr": "'All segments'"},
        {"type": "formula", "as": "col", "expr": "0"},
        {"type": "formula", "as": "rank", "expr": "1"}]},
    {"name": "n1", "source": "segs", "transform": [
        {"type": "aggregate", "groupby": ["Zone"], "fields": ["pKeep", "pAct", "cAct", "pickN", "SegNo"], "ops": ["sum", "sum", "sum", "sum", "count"], "as": ["v", "pAct", "cAct", "picks", "n"]},
        {"type": "formula", "as": "key", "expr": "datum.Zone"},
        {"type": "formula", "as": "col", "expr": "1"},
        {"type": "window", "sort": {"field": "v", "order": "descending"}, "ops": ["row_number"], "as": ["rank"]}]},
    {"name": "n1sel", "source": "n1", "transform": [{"type": "filter", "expr": "datum.key == selZone"}]},
    {"name": "n2", "source": "segs", "transform": [
        {"type": "filter", "expr": "selZone != '' && datum.Zone == selZone"},
        {"type": "aggregate", "groupby": ["Class"], "fields": ["pKeep", "pAct", "cAct", "pickN", "SegNo"], "ops": ["sum", "sum", "sum", "sum", "count"], "as": ["v", "pAct", "cAct", "picks", "n"]},
        {"type": "formula", "as": "key", "expr": "datum.Class"},
        {"type": "formula", "as": "col", "expr": "2"},
        {"type": "window", "sort": {"field": "v", "order": "descending"}, "ops": ["row_number"], "as": ["rank"]}]},
    {"name": "n2sel", "source": "n2", "transform": [{"type": "filter", "expr": "datum.key == selClass"}]},
    {"name": "segPick3", "source": "segs", "transform": [
        {"type": "filter", "expr": "datum.hasPick && selClass != '' && datum.Zone == selZone && datum.Class == selClass"}]},
    {"name": "n3", "source": "segs", "transform": [
        {"type": "filter", "expr": "selClass != '' && datum.Zone == selZone && datum.Class == selClass"},
        {"type": "aggregate", "groupby": ["Policy Type"], "fields": ["pKeep", "pAct", "cAct", "pickN", "SegNo"], "ops": ["sum", "sum", "sum", "sum", "count"], "as": ["v", "pAct", "cAct", "picks", "n"]},
        {"type": "lookup", "from": "segPick3", "key": "Policy Type", "fields": ["Policy Type"], "values": ["pickTxt"], "as": ["pickTxt"]},
        {"type": "formula", "as": "key", "expr": "datum['Policy Type']"},
        {"type": "formula", "as": "col", "expr": "3"},
        {"type": "window", "sort": {"field": "v", "order": "descending"}, "ops": ["row_number"], "as": ["rank"]}]},
    {"name": "n3sel", "source": "n3", "transform": [{"type": "filter", "expr": "datum.key == selType"}]},
    {"name": "nodes", "source": ["n0", "n1", "n2", "n3"], "transform": [
        {"type": "joinaggregate", "groupby": ["col"], "fields": ["v", "v"], "ops": ["count", "max"], "as": ["cnt", "vmax"]},
        {"type": "formula", "as": "step", "expr": "datum.col == 0 ? 68 : datum.col == 1 ? st1 : datum.col == 2 ? st2 : st3"},
        {"type": "formula", "as": "nh", "expr": "datum.step - 8"},
        {"type": "formula", "as": "x", "expr": "20 + datum.col * (colW + colGap)"},
        {"type": "formula", "as": "y", "expr": "4 + max(0, (area - datum.cnt * datum.step + 8) / 2) + (datum.rank - 1) * datum.step - (datum.col == 1 ? sc1 : datum.col == 2 ? sc2 : datum.col == 3 ? sc3 : 0)"},
        {"type": "formula", "as": "ratio", "expr": "datum.pAct ? datum.cAct / datum.pAct : null"},
        {"type": "formula", "as": "isSel", "expr": "datum.col == 0 || (datum.col == 1 && datum.key == selZone) || (datum.col == 2 && datum.key == selClass) || (datum.col == 3 && datum.key == selType)"},
        {"type": "formula", "as": "colour", "expr": "datum.ratio > target ? '#C0262D' : '#1B1F24'"},
        {"type": "formula", "as": "tag", "expr": "datum.picks > 0 ? (datum.col == 3 && datum.n == 1 && datum.pickTxt ? '✓ ' + datum.pickTxt : '✓ ' + datum.picks + (datum.picks == 1 ? ' pick' : ' picks')) : ''"},
        {"type": "formula", "as": "tagW", "expr": "datum.tag ? min(length(datum.tag) * 6.6 + 16, colW - 40) : 0"}]},
    {"name": "selNodes", "source": "nodes", "transform": [{"type": "filter", "expr": "datum.isSel && datum.y + datum.nh > 0 && datum.y < area + 8"}]},
    {"name": "links", "source": "nodes", "transform": [
        {"type": "filter", "expr": "datum.col > 0"},
        {"type": "formula", "as": "pcol", "expr": "datum.col - 1"},
        {"type": "lookup", "from": "selNodes", "key": "col", "fields": ["pcol"], "values": ["x", "y", "nh"], "as": ["px", "py", "pnh"]},
        {"type": "filter", "expr": "isValid(datum.px) && datum.y + datum.nh > 0 && datum.y < area + 8"},
        {"type": "formula", "as": "path", "expr":
            "'M' + (datum.px + colW) + ',' + (datum.py + datum.pnh / 2) + ' C' + (datum.px + colW + colGap / 2) + ',' + (datum.py + datum.pnh / 2) + ' ' + (datum.x - colGap / 2) + ',' + (datum.y + datum.nh / 2) + ' ' + datum.x + ',' + (datum.y + datum.nh / 2)"}]},
    {"name": "crumbs", "values": [{"i": 0}, {"i": 1}, {"i": 2}, {"i": 3}], "transform": [
        {"type": "formula", "as": "t", "expr": "datum.i == 0 ? 'All zones' : datum.i == 1 ? selZone : datum.i == 2 ? selClass : selType"},
        {"type": "filter", "expr": "datum.t != ''"},
        {"type": "formula", "as": "w", "expr": "length(datum.t) * 8.2 + 24"},
        {"type": "window", "sort": {"field": "i"}, "ops": ["sum"], "fields": ["w"], "as": ["cw"]},
        {"type": "joinaggregate", "fields": ["i"], "ops": ["max"], "as": ["last"]},
        {"type": "formula", "as": "x", "expr": "20 + datum.cw - datum.w"}]},
    # decision card: Keep, Optimal and What-If (the picked plan, or the newest before any pick)
    {"name": "cardOpts", "source": "opts", "transform": [
        {"type": "filter", "expr": "seg && datum.SegNo == segNo && (datum['Option No'] <= 1 || datum['Option No'] == wiShow)"},
        {"type": "formula", "as": "isOn", "expr": "datum.slot == 2 ? seg.actNo >= 2 : seg.actNo == datum['Option No']"},
        {"type": "formula", "as": "by", "expr": "btnY + datum.slot * 76"},
        {"type": "formula", "as": "newP", "expr": "curP - seg.pAct + datum.prem"},
        {"type": "formula", "as": "newC", "expr": "curC - seg.cAct + datum.cost"}]},
    {"name": "planRows", "source": "opts", "transform": [
        {"type": "filter", "expr": "wiOpen && seg && datum.SegNo == segNo && datum['Option No'] >= 2 && datum.avail"},
        {"type": "formula", "as": "isOn", "expr": "seg.actNo == datum['Option No']"},
        {"type": "formula", "as": "py", "expr": "(datum['Option No'] - 2) * 60"},
        {"type": "formula", "as": "newP", "expr": "curP - seg.pAct + datum.prem"},
        {"type": "formula", "as": "newC", "expr": "curC - seg.cAct + datum.cost"}]},
    {"name": "bulkOpts", "values": [{"c": "keep", "slot": 0}, {"c": "opt", "slot": 1}, {"c": "wi", "slot": 2}], "transform": [
        {"type": "filter", "expr": "mode == 'bulk' && SC"},
        {"type": "formula", "as": "dis", "expr": "datum.c == 'wi' && SC.nW == 0"},
        {"type": "formula", "as": "on", "expr": "!datum.dis && (datum.c == 'keep' ? SC.allKeep : datum.c == 'opt' ? SC.allOpt : SC.allWi) == 1"},
        {"type": "formula", "as": "sp", "expr": "datum.c == 'keep' ? SC.pKeep : datum.c == 'opt' ? SC.pOpt : SC.pWi"},
        {"type": "formula", "as": "sc", "expr": "datum.c == 'keep' ? SC.cKeep : datum.c == 'opt' ? SC.cOpt : SC.cWi"},
        {"type": "formula", "as": "newP", "expr": "curP - SC.pAct + datum.sp"},
        {"type": "formula", "as": "newC", "expr": "curC - SC.cAct + datum.sc"},
        {"type": "formula", "as": "by", "expr": "btnY + datum.slot * 76"}]},
    {"name": "pickList", "source": "segs", "transform": [
        {"type": "filter", "expr": "datum.hasPick"},
        {"type": "window", "sort": {"field": "SegNo"}, "ops": ["row_number"], "as": ["rank"]},
        {"type": "filter", "expr": "datum.rank <= pickRowsMax"},
        {"type": "formula", "as": "ry", "expr": "52 + (datum.rank - 1) * 36"},
        {"type": "formula", "as": "choice", "expr": "datum.actNo == 0 ? 'Keep' : datum.actNo == 1 ? 'Optimal' : 'What-If ' + datum.actLabel"}]},
]

M = lambda v: f"format(({v}) / 1e6, ',.2f') + 'M'"
SIGNED_M = lambda v: f"(({v}) >= 0 ? '+' : '−') + format(abs({v}) / 1e6, ',.2f') + 'M'"

# ---------- tree panel
tree = {"type": "group", "encode": {"update": {"x": V(0), "y": S("top"), "width": S("treeW"), "height": S("panelH"),
                                               "fill": V("#FFFFFF"), "stroke": V("#E3E3DE"), "cornerRadius": V(10)}},
        "marks": [
            text("=datum.x", 32, "=datum.t", 15, 600, "=datum.i == datum.last ? '#1B1F24' : '#5B6470'", frm="crumbs", name="crumb",
                 extra={"cursor": S("datum.i == datum.last ? 'default' : 'pointer'")}),
            text("=datum.x - 15", 32, "›", 15, 400, "#8A9099", frm="crumbs", extra={"opacity": S("datum.i == 0 ? 0 : 1")}),
            text("=20 + datum.col * (colW + colGap)", "=treeY - 14",
                 "=datum.col == 0 ? 'Portfolio' : datum.col == 1 ? 'Zone' : datum.col == 2 ? 'Class of business' : 'Policy type'",
                 12, 700, SUB, frm="selNodesHead"),
            {"type": "group", "encode": {"update": {"x": V(0), "y": S("treeY - 4"), "width": S("treeW"), "height": S("area + 8"),
                                                    "clip": V(True)}},
             "marks": [
                # a transparent box per column catches the mouse wheel between the nodes
                rect("=20 + datum.col * (colW + colGap)", 0, "=colW", "=area + 8", "#FFFFFF", frm="selNodesHead", name="colBg",
                     extra={"fillOpacity": V(0.001)}),
                {"type": "path", "interactive": False, "from": {"data": "links"}, "encode": {"update": {
                    "path": S("datum.path"), "stroke": S("datum.isSel ? '#1B1F24' : '#C9CAC4'"), "strokeWidth": S("datum.isSel ? 2 : 1.5"), "fill": V(None)}}},
                # a box holding a pick is pink with a red border; the open path has a black border
                rect("=datum.x", "=datum.y", "=colW", "=datum.nh", f"=datum.picks > 0 ? '{PINK}' : datum.isSel ? '#F3F4F6' : '#FFFFFF'",
                     f"=datum.isSel ? '#1B1F24' : datum.picks > 0 ? '{RED}' : '#E3E3DE'", "=datum.isSel ? 2 : 1", 8, frm="nodes", name="node",
                     extra={"cursor": V("pointer"),
                            "tooltip": S("{'Node': datum.key, 'Premium (no change)': format(datum.v / 1e6, ',.2f') + 'M', 'Ratio after your picks': format(datum.ratio, '.2%'), 'Segments': datum.n, 'Picked': datum.picks}")},
                     hover={"stroke": V(INK)}),
                text("=datum.x + 10", "=datum.y + 21", "=datum.key", 13, 700, INK, limit="=colW - 90", frm="nodes"),
                text("=datum.x + colW - 10", "=datum.y + 21", "=datum.ratio == null ? '' : format(datum.ratio, '.2%')",
                     13, 700, "=datum.colour", "right", frm="nodes"),
                rect("=datum.x + 10", "=datum.y + datum.nh - 16", "=max(2, datum.v / datum.vmax * (colW - 20 - (datum.tagW ? datum.tagW + 10 : 0)))", 6,
                     "#B9BEC6", r=3, frm="nodes"),
                # the pick marker: what was picked (a policy type) or how many picks are inside (zone, class)
                rect("=datum.x + colW - 10 - datum.tagW", "=datum.y + datum.nh - 24", "=datum.tagW", 18, RED, r=9, frm="nodes",
                     extra={"opacity": S("datum.tag ? 1 : 0")}),
                text("=datum.x + colW - 10 - datum.tagW / 2", "=datum.y + datum.nh - 11", "=datum.tag", 11, 700, "#FFFFFF", "center",
                     limit="=datum.tagW - 8", frm="nodes"),
             ]},
            # legend
            text(20, "=panelH - 19", "Red ratio", 12, 700, RED),
            text(82, "=panelH - 19", "means above target", 12, 400, "#4A525C"),
            rect(230, "=panelH - 31", 30, 16, PINK, RED, 1, 4),
            rect(236, "=panelH - 28", 18, 10, RED, r=5),
            text(268, "=panelH - 19", "Has a pick (the red tag says which)", 12, 400, "#4A525C"),
            rect(500, "=panelH - 31", 30, 16, "#F3F4F6", "#1B1F24", 2, 4),
            text(538, "=panelH - 19", "Your path", 12, 400, "#4A525C"),
        ]}
data.append({"name": "selNodesHead", "source": "nodes", "transform": [{"type": "aggregate", "groupby": ["col"]}]})


def option_buttons(frm, name, on, dis, title, note, cr, effect, cr_x="=panelW - 34"):
    """the three big buttons of the decision card (segment or whole zone / class); the current choice is pink with a red border"""
    fill = f"{dis} ? '#F6F6F3' : {on} ? '{PINK}' : '#FFFFFF'"
    stroke = f"{dis} ? '#CFD0CA' : {on} ? '{RED}' : '#CFD0CA'"
    fg = f"{dis} ? '#8A9099' : '{INK}'"
    sub = f"{dis} ? '#8A9099' : '{SUB}'"
    effc = f"{dis} ? '#8A9099' : {on} ? '{RED}' : '{EFF}'"
    return [
        rect(20, "=datum.by", "=panelW - 40", 68, "=" + fill, "=" + stroke, f"=!({dis}) && {on} ? 2 : 1", 8, frm=frm, name=name,
             extra={"cursor": S(f"{dis} ? 'not-allowed' : 'pointer'"), "strokeDash": S(f"{dis} ? [4, 3] : []")},
             hover={"stroke": S(f"{dis} ? '#CFD0CA' : {on} ? '{RED}' : '{INK}'")}),
        text(34, "=datum.by + 22", "=" + title, 14, 700, "=" + fg, limit="=panelW - 160", frm=frm),
        text(34, "=datum.by + 40", "=" + note, 12, 400, "=" + sub, limit="=panelW - 160", frm=frm),
        text(34, "=datum.by + 58", "=" + effect, 12, 600, "=" + effc, limit="=panelW - 68", frm=frm),
        text(cr_x, "=datum.by + 41", "=" + cr, 16, 700, "=" + fg, "right", frm=frm),
    ]


SP = "(datum['PP Cell Price'] >= 0 ? '+' : '−') + format(abs(datum['PP Cell Price']) * 100, '.2f') + '%'"
MANY = "(datum.slot == 2 && seg.nPlans > 1)"            # the What-If button of a segment with more than one saved plan
CLOSED = f"({MANY} && !datum.isOn)"                     # ... before one of them is picked: it only opens the list
seg_title = ("(datum.isOn ? '✓ ' : '') + (datum.slot == 0 ? 'Keep' : datum.slot == 1 ? 'Optimal' : !datum.avail ? 'What-If' : "
             f"{CLOSED} ? 'What-If · ' + seg.nPlans + ' saved plans' : 'What-If ' + datum['Plan Label'])")
seg_note = ("datum.slot == 0 ? 'No price change' + (datum.isDef ? ' · default' : '') : "
            "datum.slot == 1 ? 'Price ' + " + SP + " + (datum.isDef ? ' · default' : '') : "
            "!datum.avail ? 'No saved plan for this segment' : "
            f"{CLOSED} ? (wiOpen ? 'Choose one in the list below' : 'Click to see them and choose one') : "
            "'Price ' + " + SP)
seg_cr = f"!datum.avail || !datum.prem ? '–' : {CLOSED} ? '' : format(datum.cost / datum.prem, '.2%')"
seg_eff = f"!datum.avail || {CLOSED} ? '' : datum.isOn ? 'Current · ' + {eff('curP', 'curC')} : {eff('datum.newP', 'datum.newC')}"

bulk_title = ("(datum.on ? '✓ ' : '') + (datum.c == 'keep' ? 'Keep all ' + SC.n : datum.c == 'opt' ? 'Optimal for all ' + SC.n : "
              "'What-If where saved (' + SC.nW + ' of ' + SC.n + ')')")
bulk_note = ("datum.c == 'keep' ? 'No price change anywhere here' : datum.c == 'opt' ? 'Each segment at its own optimal price' : "
             "datum.dis ? 'No segment here has a saved What-If' : 'Each at its newest plan; others keep their choice'")
bulk_cr = "datum.dis || !datum.sp ? '–' : format(datum.sc / datum.sp, '.2%')"
bulk_eff = f"datum.dis ? '' : datum.on ? 'Already set · ' + {eff('curP', 'curC')} : {eff('datum.newP', 'datum.newC')}"

ROW_W = "panelW - 52 - (listScrollMax > 0 ? 9 : 0)"
ROW_Y = "datum.py - listScroll"
plan_list = {"type": "group", "name": "planBox",
             "encode": {"update": {"x": V(20), "y": S("listY"), "width": S("panelW - 40"), "height": S("listH"),
                                   "fill": V("#FFFFFF"), "stroke": V("#CFD0CA"), "cornerRadius": V(8),
                                   "opacity": S("wiOpen ? 1 : 0")}},
             "marks": [
                 text(14, 23, "='Choose a What-If plan · ' + nPlanRows + ' saved, newest first'", 12.5, 700, INK,
                      limit="=panelW - 140", opacity="=wiOpen ? 1 : 0"),
                 text("=panelW - 40 - 14", 23, "Close ✕", 12, 600, SUB, "right", name="planClose",
                      extra={"cursor": V("pointer")}, opacity="=wiOpen ? 1 : 0"),
                 {"type": "rule", "interactive": False, "encode": {"update": {
                     "x": V(0), "x2": S("panelW - 40"), "y": V(34), "stroke": V("#EEEEEA"), "opacity": S("wiOpen ? 1 : 0")}}},
                 {"type": "group", "encode": {"update": {"x": V(6), "y": V(38), "width": S("panelW - 52"), "height": S("max(0, listH - 42)"),
                                                         "clip": V(True)}},
                  "marks": [
                      rect(0, "=" + ROW_Y, "=" + ROW_W, 56, f"=datum.isOn ? '{PINK}' : '#FFFFFF'", f"=datum.isOn ? '{RED}' : '#EEEEEA'",
                           "=datum.isOn ? 2 : 1", 6, frm="planRows", name="planBtn",
                           extra={"cursor": V("pointer")}, hover={"stroke": S(f"datum.isOn ? '{RED}' : '{INK}'")}),
                      # radio button: filled red for the plan in use
                      {"type": "symbol", "interactive": False, "from": {"data": "planRows"}, "encode": {"update": {
                          "x": V(18), "y": S(ROW_Y + " + 28"), "shape": V("circle"), "size": V(170),
                          "fill": S(f"datum.isOn ? '{RED}' : '#FFFFFF'"), "stroke": S(f"datum.isOn ? '{RED}' : '#9CA3AF'"), "strokeWidth": V(1.5)}}},
                      {"type": "symbol", "interactive": False, "from": {"data": "planRows"}, "encode": {"update": {
                          "x": V(18), "y": S(ROW_Y + " + 28"), "shape": V("circle"), "size": V(36), "fill": V("#FFFFFF"),
                          "opacity": S("datum.isOn ? 1 : 0")}}},
                      text(36, "=" + ROW_Y + " + 19", "=datum['Plan Label']", 13, 700, INK, limit="=panelW - 170", frm="planRows"),
                      text(36, "=" + ROW_Y + " + 35",
                           "='Price ' + " + SP + " + ' · saved ' + datum['Plan Saved At'] + (datum['Option No'] == 2 ? ' · newest' : '')",
                           11.5, 400, SUB, limit="=panelW - 150", frm="planRows"),
                      text(36, "=" + ROW_Y + " + 50",
                           f"=datum.isOn ? 'Current · ' + {eff('curP', 'curC')} : {eff('datum.newP', 'datum.newC')}",
                           11.5, 600, f"=datum.isOn ? '{RED}' : '{EFF}'", limit="=panelW - 96", frm="planRows"),
                      text("=" + ROW_W + " - 14", "=" + ROW_Y + " + 35", "=datum.prem ? format(datum.cost / datum.prem, '.2%') : '–'",
                           14, 700, INK, "right", frm="planRows"),
                      rect("=panelW - 52 - 6", "=listScrollMax > 0 ? (listScroll / listScrollMax) * (listH - 42 - 34) : 0", 5, 34, "#C9CCD1", r=3,
                           extra={"opacity": S("listScrollMax > 0 ? 1 : 0")}),
                  ]},
             ]}

hint_y = "listY + (wiOpen ? listH + 10 : 0) + 20"
card = {"type": "group", "encode": {"update": {"x": S("panelX"), "y": S("top"), "width": S("panelW"), "height": S("cardH"),
                                               "fill": V("#FFFFFF"), "stroke": V("#E3E3DE"), "cornerRadius": V(10)}},
        "marks": [
            # one segment
            text(20, 28, "=mode == 'seg' ? selZone + ' · ' + selClass : mode == 'bulk' ? 'Decide the whole ' + (selClass != '' ? 'class' : 'zone') : ''",
                 12, 600, SUB, limit="=panelW - 40"),
            text(20, 54, "=mode == 'seg' ? selType : mode == 'bulk' ? (selClass != '' ? selZone + ' · ' + selClass : selZone) : 'Start with a zone'",
                 "=mode == 'none' ? 17 : 20", 700, INK, limit="=panelW - 40"),
            text(20, 76,
                 "=mode == 'seg' && seg ? 'Premium ' + format(seg.pKeep / 1e6, ',.2f') + 'M · no change ' + format(seg.cKeep / seg.pKeep, '.2%') : "
                 "mode == 'bulk' && SC ? SC.n + ' segments · premium ' + format(SC.pKeep / 1e6, ',.2f') + 'M · ' + SC.picks + ' changed from default' : "
                 "'Click a zone in the tree. It opens into its classes, then policy types.'",
                 12.5, 400, "#4A525C", limit="=panelW - 40"),
            *option_buttons("cardOpts", "segBtn", "datum.isOn", "!datum.avail", seg_title, seg_note, seg_cr, seg_eff,
                            cr_x=f"=panelW - 34 - ({MANY} ? 24 : 0)"),
            # the What-If button of a segment with several plans opens and closes the list
            text("=panelW - 34", "=datum.by + 41", "=wiOpen ? '▴' : '▾'", 15, 700, INK, "right", frm="cardOpts",
                 opacity=f"={MANY} ? 1 : 0"),
            *option_buttons("bulkOpts", "bulkBtn", "datum.on", "datum.dis", bulk_title, bulk_note, bulk_cr, bulk_eff),
            plan_list,
            text(20, f"={hint_y}",
                 "=mode == 'seg' ? (wiOpen ? ['Pick one plan. The list closes after you pick.', "
                 "'Each plan shows what the whole portfolio becomes with it:', 'ratio, points and extra profit against no price change.'] : "
                 "['✓ marks the current choice.', 'A segment you never touch keeps its price.', "
                 "'Each button shows what the whole portfolio becomes:', 'ratio, points and extra profit against no price change.']) : "
                 "mode == 'bulk' ? ['Then open a policy type to change the exceptions one by one.'] : ''",
                 12, 400, SUB, extra={"lineHeight": V(17)}),
        ]}

picks = {"type": "group", "encode": {"update": {"x": S("panelX"), "y": S("picksY"), "width": S("panelW"), "height": S("picksH"),
                                                "fill": V("#FFFFFF"), "stroke": V("#E3E3DE"), "cornerRadius": V(10)}},
         "marks": [
             text(20, 32, "Your picks", 17, 600, INK),
             text("=panelW - 20", 32, "=T.picks ? T.picks + ' changed from default' : ''", 13, 600, SUB, "right"),
             text(20, 66, "=T.picks ? '' : 'No picks yet: every segment keeps its price.'", 12.5, 400, SUB, limit="=panelW - 40"),
             {"type": "rule", "interactive": False, "from": {"data": "pickList"}, "encode": {"update": {
                 "x": V(20), "x2": S("panelW - 20"), "y": S("datum.ry + 34"), "stroke": V("#F0F0EC")}}},
             text(20, "=datum.ry + 22", "✓", 13, 700, RED, frm="pickList"),
             text(38, "=datum.ry + 22", "=datum.Zone + ' · ' + datum.Class + ' · ' + datum['Policy Type'] + ' · ' + datum.choice",
                  13, 400, INK, limit="=panelW - 130", frm="pickList"),
             rect("=panelW - 20 - 60", "=datum.ry + 3", 60, 28, "#FFFFFF", "#CFD0CA", 1, 6, frm="pickList", name="undo",
                  extra={"cursor": V("pointer")}, hover={"stroke": V(INK)}),
             text("=panelW - 20 - 30", "=datum.ry + 22", "Undo", 12, 600, "#3D444D", "center", frm="pickList"),
             text(20, "=52 + pickRowsMax * 36 + 18", "=T.picks > pickRowsMax ? '+ ' + (T.picks - pickRowsMax) + ' more' : ''", 12, 600, SUB),
         ]}

spec = {
    "$schema": "https://vega.github.io/schema/vega/v5.json",
    "description": ("Segment picker (Portfolio Plan, decide by segment). Provider: Vega. Fields (Values well, all columns "
                    "'Don't summarize'): PP Choice Seg[SegNo], [Option No], [Option Key], [Choice], [Zone], [Class], [Policy Type], "
                    "[Plan Label], [Plan Saved At], [Available], [Is Default], then the measures PP Cell CR, PP Cell Premium, "
                    "PP Cell Price, PP Target. Turn on Deneb's Cross-filtering with Selection mode = Advanced. "
                    "The headline numbers are Power BI cards on the page (PP Sel measures), not part of this visual. Left: decomposition tree Portfolio > Zone > Class > Policy type (clicks only move around, nothing is picked). "
                    "Right: the decision card of the open policy type (Keep / Optimal / What-If; with more than one saved What-If plan "
                    "the What-If button opens the list of plans, newest first), or of the whole zone or class, and the list of picks. "
                    "A pick cross-filters PP Choice Seg to the picked options (one row per segment, picked by Option Key) plus the "
                    "Marker rows of the place you clicked, so after Power BI redraws the visual the tree opens where you were. "
                    "Picking a segment's default (or the option already picked) drops its pick. The last line on each button is the "
                    "whole portfolio after that choice, from the option rows: current totals - this segment's current option + this option. "
                    "Ratios are (claims + expenses) / premium, as the PP Sel measures; nothing is saved here."),
    "padding": 0,
    "autosize": "none",
    "signals": signals,
    "data": data,
    "marks": [tree, card, picks],
}
json.dump(spec, open(OUT, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print("written", OUT)
