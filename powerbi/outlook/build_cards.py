"""Generate the three Outlook HTML card measures (P1-27) as DAX text.

Cards 1 and 2 share one template, so they look the same, gauge included.
Colours are the DSS Corporate theme (themes/DSS_theme.json). Nothing names a
zone, class or policy type: card 3 ranks whatever segments the model holds.
"""
import json, pathlib

OUT = pathlib.Path(__file__).with_name("outlook_measures.json")

# --- theme (themes/DSS_theme.json) ---
INK, MID, TER, LINE, BG2 = "#1A1A1A", "#5C5C5C", "#8C8C8C", "#E6E6E6", "#F5F5F5"
GOOD, NEUTRAL, BAD = "#28A745", "#F2A900", "#DB0032"

CSS = (
    "<style>*{box-sizing:border-box;margin:0}"
    f".ol{{font:16px 'Segoe UI',Arial,sans-serif;color:{INK};background:#fff;height:100%;padding:18px 22px;"
    "display:flex;flex-direction:column;gap:14px;overflow:hidden}"
    ".hd{display:flex;justify-content:space-between;align-items:baseline;gap:8px}"
    ".hd h2{font:600 22px 'Segoe UI Semibold','Segoe UI',Arial,sans-serif}"
    f".hd span,.lb,.nt{{color:{MID};font-size:14px}}"
    ".big{display:flex;align-items:center;gap:10px}.big b{font-size:44px;line-height:1.1;font-variant-numeric:tabular-nums}"
    ".pl{font-size:13px;font-weight:700;color:#fff;border-radius:11px;padding:2px 10px}"
    ".rw{display:flex;flex-direction:column;gap:5px}"
    ".rv{display:flex;justify-content:space-between;align-items:baseline;gap:8px}"
    ".rv b{font-size:26px;font-variant-numeric:tabular-nums}"
    f".rv span{{color:{MID};font-size:14px;white-space:nowrap}}.rv span b{{font-size:15px}}"
    f".tr{{height:10px;border-radius:5px;background:{LINE}}}.br{{height:10px;border-radius:5px}}"
    f".g{{color:{GOOD}}}.r{{color:{BAD}}}"
    f".ft{{margin-top:auto}}.gg{{margin-top:4px;border-top:1px solid {LINE};padding-top:14px;display:flex;align-items:center;gap:16px}}"
    ".gg svg{width:190px;height:106px;flex:none}"
    ".gv{display:flex;flex-direction:column;gap:3px}.gv b{font-size:34px;font-variant-numeric:tabular-nums}"
    f".ld{{font-size:16px;line-height:1.4}}"
    ".ls{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px}"
    f".ls li{{border-bottom:1px solid {LINE};padding-bottom:8px}}.ls li:last-child{{border-bottom:0}}"
    ".ln{display:flex;justify-content:space-between;gap:10px;font-size:16px}"
    f".ln b:last-child{{color:{BAD};white-space:nowrap}}"
    f".ls span{{color:{MID};font-size:14px}}"
    f".bx{{margin-top:auto;background:{BG2};border-radius:10px;padding:12px 14px;font-size:15px;line-height:1.4}}"
    "</style>"
)


def money(expr: str) -> str:
    """M/K/B with two decimals and a real minus sign (the report's rule)."""
    return (
        f"( VAR _v = {expr} VAR _a = ABS ( _v ) RETURN IF ( ISBLANK ( _v ), \"&ndash;\", "
        "IF ( _v < 0, \"&minus;\" ) & SWITCH ( TRUE (), _a >= 999500000, FORMAT ( _a / 1E9, \"#,0.00\" ) & \"B\", "
        "_a >= 999500, FORMAT ( _a / 1E6, \"#,0.00\" ) & \"M\", _a >= 1000, FORMAT ( _a / 1E3, \"#,0.00\" ) & \"K\", "
        "FORMAT ( _a, \"#,0\" ) ) ) )"
    )


def delta_pct(now: str, prev: str, up_is_good: bool, label: str) -> str:
    good, bad = ("g", "r") if up_is_good else ("r", "g")
    return (
        f"( VAR _n = {now} VAR _p = {prev} VAR _d = DIVIDE ( _n - _p, _p ) RETURN IF ( ISBLANK ( _d ), \"\", "
        f"\"<b class='\" & IF ( _d >= 0, \"{good}\", \"{bad}\" ) & \"'>\" & IF ( _d >= 0, \"&#9650; \", \"&#9660; \" ) "
        f"& FORMAT ( ABS ( _d ), \"0.00%\" ) & \"</b> vs \" & {label} ) )"
    )


def card(title: str, sub: str, p: str, c: str, e: str, pp: str, cp: str, ep: str, prev_label: str, foot: str) -> str:
    """Cards 1 and 2: the same visual. p/c/e = premium, claims, expenses; pp/cp/ep = the year compared with."""
    return f"""VAR py = [Current Year] - 1
VAR p = {p}
VAR c = {c}
VAR e = {e}
VAR pp = {pp}
VAR cp = {cp}
VAR ep = {ep}
VAR tgt = [Target Combined Ratio Value]
VAR uw = p - c - e
VAR cr = DIVIDE ( c + e, p )
VAR crp = DIVIDE ( cp + ep, pp )
VAR mx = MAX ( p, c + e )
VAR showE = [Show Expenses]
VAR crCol = IF ( cr <= tgt, "{GOOD}", IF ( cr <= 1, "{NEUTRAL}", "{BAD}" ) )
-- gauge: 0% on the left, twice the target on the right, so the target sits at the top
VAR arcLen = PI () * 80
VAR f = MIN ( MAX ( DIVIDE ( cr, 2 * tgt ), 0 ), 1 )
VAR gauge =
    "<svg viewBox='0 0 200 112' role='img' aria-label='Combined ratio " & FORMAT ( cr, "0.00%" ) & ", target " & FORMAT ( tgt, "0.00%" ) & "'>"
    & "<path d='M 20 100 A 80 80 0 0 1 180 100' fill='none' stroke='{LINE}' stroke-width='18'/>"
    & "<path d='M 20 100 A 80 80 0 0 1 180 100' fill='none' stroke='" & crCol & "' stroke-width='18' stroke-dasharray='" & FORMAT ( f * arcLen, "0.0" ) & " 400'/>"
    & "<line x1='100' y1='6' x2='100' y2='34' stroke='{INK}' stroke-width='3'/>"
    & "<text x='100' y='108' text-anchor='middle' font-size='12' fill='{MID}'>target " & FORMAT ( tgt, "0.00%" ) & "</text></svg>"
VAR gap = ( cr - tgt ) * 100
VAR gapTxt = FORMAT ( ABS ( gap ), "0.00" ) & " pts " & IF ( gap <= 0, "inside", "over" ) & " the " & FORMAT ( tgt, "0.00%" ) & " target"
VAR crDelta = IF ( ISBLANK ( crp ), "", "<span class='" & IF ( cr <= crp, "g", "r" ) & "'>" & IF ( cr >= crp, "&#9650; ", "&#9660; " ) & FORMAT ( ABS ( cr - crp ) * 100, "0.00" ) & " pts</span> vs " & {prev_label} )
VAR bar = "<div class='tr'><div class='br' style='width:"
RETURN IF ( NOT ISBLANK ( p ) && p > 0,
"{CSS}<div class='ol'>"
& "<div class='hd'><h2>" & {title} & "</h2><span>" & {sub} & "</span></div>"
& "<div class='rw'><span class='lb'>Underwriting result</span><div class='big'><b style='color:" & IF ( uw >= 0, "{INK}", "{BAD}" ) & "'>" & {money("uw")} & "</b>"
& "<span class='pl' style='background:" & IF ( uw >= 0, "{GOOD}", "{BAD}" ) & "'>" & IF ( uw >= 0, "Profit", "Loss" ) & "</span></div></div>"
& "<div class='rw'><div class='rv'><b>" & {money("p")} & "</b><span>Premium &middot; " & {delta_pct("p", "pp", True, prev_label)} & "</span></div>"
& bar & FORMAT ( DIVIDE ( p, mx ) * 100, "0.0" ) & "%;background:{INK}'></div></div></div>"
& "<div class='rw'><div class='rv'><b>" & {money("c")} & "</b><span>Claims &middot; " & {delta_pct("c", "cp", False, prev_label)} & "</span></div>"
& bar & FORMAT ( DIVIDE ( c, mx ) * 100, "0.0" ) & "%;background:{TER}'></div></div></div>"
& IF ( showE, "<div class='rw'><div class='rv'><b>" & {money("e")} & "</b><span>Expenses &middot; " & {delta_pct("e", "ep", False, prev_label)} & "</span></div>"
    & bar & FORMAT ( DIVIDE ( e, mx ) * 100, "0.0" ) & "%;background:{TER}'></div></div></div>" )
& "<div class='gg'>" & gauge & "<div class='gv'><span class='lb'>Combined ratio</span><b style='color:" & crCol & "'>" & FORMAT ( cr, "0.00%" ) & "</b>"
& "<span class='nt'>" & gapTxt & "</span><span class='nt'>" & crDelta & "</span></div></div>"
& "<div class='nt ft'>" & {foot} & "</div>"
& "</div>" )"""


NOW = card(
    title='"Current year " & [Current Year]',
    sub='"Policies written in " & [Current Year]',
    p="[Written Premium]",
    c="[Ultimate Claims]",
    e="[Expenses]",
    pp="CALCULATE ( [Written Premium], dim_policy_year[POLICY_YEAR] = py )",
    cp="CALCULATE ( [Ultimate Claims], dim_policy_year[POLICY_YEAR] = py )",
    ep="CALCULATE ( [Expenses], dim_policy_year[POLICY_YEAR] = py )",
    prev_label="py",
    foot='"Claims = paid + outstanding + IBNR &minus; recovery &middot; data to " & FORMAT ( MAX ( dim_report_window[DATA_CUTOFF] ), "d mmm yyyy" )',
)

FORECAST = card(
    title='"Forecast " & [Forecast Year]',
    sub='"No price change assumed"',
    p="[FC Total Premium]",
    c="[FC Total Claims]",
    # next year's expenses at this year's expense ratio, so the two cards use one basis
    e="[FC Total Premium] * DIVIDE ( [Expenses], [Written Premium] )",
    pp="[Written Premium]",
    cp="[Ultimate Claims]",
    ep="[Expenses]",
    prev_label="[Current Year]",
    foot='"Loss ratio likely range " & [Loss Ratio Range] & " &middot; compared with the current-year card"',
)

BETTER = f"""VAR tgt = [Target Combined Ratio Value]
VAR nShow = 5   -- how many segments the card lists
VAR wpAll = [Written Premium]
VAR uwAll = [Written Premium] - [Ultimate Claims] - [Expenses]
VAR costAll = [Ultimate Claims] + [Expenses]
-- every segment the model prices (class x policy type), with the result it would gain at the target
VAR seg =
    FILTER (
        ADDCOLUMNS (
            CROSSJOIN ( VALUES ( dim_business_class[CLASS_DESC] ), VALUES ( dim_product[POLICY_TYPE_DESC] ) ),
            "@wp", [Written Premium],
            "@cr", [Combined Ratio],
            "@ecr", [Expected Combined Ratio]
        ),
        NOT ISBLANK ( [@wp] ) && [@wp] > 0 && [@cr] > tgt
    )
VAR seg2 = ADDCOLUMNS ( seg, "@gain", [@wp] * ( [@cr] - tgt ), "@again", NOT ISBLANK ( [@ecr] ) && [@ecr] > tgt )
VAR nOver = COUNTROWS ( seg2 )
VAR gainAll = SUMX ( seg2, [@gain] )
-- repeat: still over target next year with no price change; one-off: over this year only
VAR repeatSeg = FILTER ( seg2, [@again] )
VAR oneOff = FILTER ( seg2, NOT [@again] )
VAR shown = TOPN ( nShow, repeatSeg, [@gain], DESC )
VAR nTop = COUNTROWS ( shown )
VAR gainTop = SUMX ( shown, [@gain] )
VAR itemTxt =
    CONCATENATEX (
        shown,
        "<li><div class='ln'><b>" & SUBSTITUTE ( dim_business_class[CLASS_DESC], "&", "&amp;" ) & " &middot; " & SUBSTITUTE ( dim_product[POLICY_TYPE_DESC], "&", "&amp;" ) & "</b><b>+" & {money("[@gain]")} & "</b></div>"
            & "<span>" & FORMAT ( [@cr], "0.00%" ) & " on " & {money("[@wp]")} & " premium (" & FORMAT ( DIVIDE ( [@wp], wpAll ), "0.00%" ) & " of the company) &middot; "
            & FORMAT ( [@ecr], "0.00%" ) & " expected next year</span></li>",
        "",
        [@gain], DESC
    )
VAR oneOffTxt =
    IF ( NOT ISEMPTY ( oneOff ),
        "<div class='nt'>Over target this year only, expected inside it next year, so check their large claims before repricing: "
        & CONCATENATEX ( oneOff, SUBSTITUTE ( dim_business_class[CLASS_DESC], "&", "&amp;" ) & " &middot; " & SUBSTITUTE ( dim_product[POLICY_TYPE_DESC], "&", "&amp;" ) & " (+" & {money("[@gain]")} & ")", ", ", [@gain], DESC ) & ".</div>" )
VAR leadTxt =
    "<p class='ld'>Bringing the " & nOver & IF ( nOver = 1, " segment", " segments" ) & " above the " & FORMAT ( tgt, "0.00%" ) & " target down to it would add <b>"
    & {money("gainAll")} & "</b> to the result"
    & IF ( uwAll > 0 && gainAll > uwAll, ", more than this year's whole result of " & {money("uwAll")}, "" ) & "."
    & IF ( nTop > 0, " The ones still over target next year:", "" ) & "</p>"
VAR sumBox =
    IF ( nTop > 0,
        "<div class='bx'>The top " & nTop & " alone: result <b>" & {money("uwAll + gainTop")} & "</b>, combined ratio <b>"
        & FORMAT ( DIVIDE ( costAll - gainTop, wpAll ), "0.00%" ) & "</b></div>" )
RETURN
"{CSS}<div class='ol'>"
& "<div class='hd'><h2>How we can do better</h2><span>Current year " & [Current Year] & "</span></div>"
& IF ( nOver = 0,
    "<p class='ld'>Every segment is inside the " & FORMAT ( tgt, "0.00%" ) & " target.</p>",
    leadTxt & IF ( nTop > 0, "<ol class='ls'>" & itemTxt & "</ol>" ) & oneOffTxt & sumBox )
& "<div class='nt'>+ = extra result if that segment reached the target, at this year's premium</div>"
& "</div>\""""


measures = {
    "OL Now Card HTML": NOW,
    "OL Forecast Card HTML": FORECAST,
    "OL Do Better Card HTML": BETTER,
}
OUT.write_text(json.dumps(measures, indent=1), encoding="utf-8")
for k, v in measures.items():
    print(k, len(v))
