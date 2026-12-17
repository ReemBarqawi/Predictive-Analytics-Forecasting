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
    # html/body take the visual's full height, so the card can spread its blocks over it;
    # sizes scale with the visual's width (vw) between a floor and the design size
    "<style>*{box-sizing:border-box;margin:0}html,body{height:100%;margin:0}"
    f".ol{{font:16px 'Segoe UI',Arial,sans-serif;color:{INK};background:#fff;height:100vh;padding:24px 28px;"
    "display:flex;flex-direction:column;gap:16px;overflow:hidden}"
    ".sp{justify-content:space-between}.sc{overflow-y:auto}"
    ".hd{display:flex;align-items:center;gap:14px}.hd>div{display:flex;flex-direction:column;gap:2px;min-width:0}"
    f".nb{{flex:none;width:clamp(30px,7vw,40px);height:clamp(30px,7vw,40px);border-radius:50%;background:{INK};color:#fff;"
    "font:700 clamp(16px,3.6vw,20px) 'Segoe UI',Arial,sans-serif;display:flex;align-items:center;justify-content:center}"
    ".hd h2{font:600 clamp(20px,4.8vw,28px) 'Segoe UI Semibold','Segoe UI',Arial,sans-serif;line-height:1.15}"
    f".hd>div>span,.lb,.nt{{color:{MID};font-size:14px;line-height:1.35}}.hd>div>span{{font-size:15px}}"
    ".lb{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;white-space:nowrap}"
    ".kp{display:grid;grid-template-columns:1fr 1fr;gap:clamp(12px,4vw,24px)}.kp>div{display:flex;flex-direction:column;gap:4px;min-width:0}"
    ".kv{font-size:clamp(24px,6.6vw,40px);font-weight:700;line-height:1.1;font-variant-numeric:tabular-nums;white-space:nowrap}"
    ".pl{font-size:12px;font-weight:700;color:#fff;border-radius:10px;padding:1px 9px;line-height:1.5}"
    ".bars{display:flex;flex-direction:column;gap:14px}"
    ".rw{display:flex;flex-direction:column;gap:6px}"
    ".rv{display:flex;justify-content:space-between;align-items:baseline;gap:12px}"
    ".rv b{font-size:clamp(18px,4.3vw,26px);font-variant-numeric:tabular-nums}"
    f".rv span{{color:{MID};font-size:14px;white-space:nowrap}}.rv span b{{font-size:14px}}"
    f".tr{{height:10px;border-radius:5px;background:{LINE}}}.br{{height:10px;border-radius:5px}}"
    f".g{{color:{GOOD}}}.r{{color:{BAD}}}"
    f".gg{{border-top:1px solid {LINE};padding-top:18px;display:flex;align-items:center;gap:20px}}"
    ".gg svg{width:clamp(130px,32vw,190px);height:auto;flex:none}"
    ".gv{display:flex;flex-direction:column;gap:4px;min-width:0}.gv b{font-size:clamp(24px,5.6vw,34px);font-variant-numeric:tabular-nums}"
    f".ft{{border-top:1px solid {LINE};padding-top:12px}}"
    f".ld{{font-size:16px;line-height:1.4}}"
    ".ls{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:9px}"
    f".ls li{{border-bottom:1px solid {LINE};padding-bottom:8px;display:flex;flex-direction:column;gap:2px}}.ls li:last-child{{border-bottom:0;padding-bottom:0}}"
    ".ln{display:flex;justify-content:space-between;gap:12px;font-size:16px}"
    f".ln b:last-child{{color:{BAD};white-space:nowrap}}"
    f".ls span{{color:{MID};font-size:14px;line-height:1.35}}"
    f".lh{{display:flex;justify-content:space-between;gap:12px;font-size:13px;font-weight:600;color:{MID};border-bottom:1px solid {TER};padding-bottom:6px}}"
    f".oo{{background:#FEF6E0;border-radius:10px;padding:10px 14px;font-size:14px;line-height:1.4;color:{INK}}}"
    f".bx{{margin-top:auto;background:{BG2};border-radius:10px;padding:14px 16px;font-size:15px;line-height:1.45}}"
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


def header(step: int, section: str, subtitle: str) -> str:
    """Section header: the number and the section's name big, the card's own title under it (DAX text)."""
    return f"\"<div class='hd'><span class='nb'>{step}</span><div><h2>{section}</h2><span>\" & {subtitle} & \"</span></div></div>\""


def card(step: int, section: str, title: str, sub: str, p: str, c: str, e: str, pp: str, cp: str, ep: str, prev_label: str) -> str:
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
    & "<text x='100' y='110' text-anchor='middle' font-size='14' fill='{MID}'>target " & FORMAT ( tgt, "0.00%" ) & "</text></svg>"
VAR gap = ( cr - tgt ) * 100
VAR gapTxt = FORMAT ( ABS ( gap ), "0.00" ) & " pts " & IF ( gap <= 0, "inside", "over" ) & " the " & FORMAT ( tgt, "0.00%" ) & " target"
VAR crDelta = IF ( ISBLANK ( crp ), "", "<span class='" & IF ( cr <= crp, "g", "r" ) & "'>" & IF ( cr >= crp, "&#9650; ", "&#9660; " ) & FORMAT ( ABS ( cr - crp ) * 100, "0.00" ) & " pts</span> vs " & {prev_label} )
-- loss ratio, the second headline: claims / premium. The loss ratio the target leaves room for is the
-- target combined ratio less the expense ratio (docs/TARGET_CR.md); break-even is 100% less the expense ratio
VAR lr = DIVIDE ( c, p )
VAR lrp = DIVIDE ( cp, pp )
VAR lrMax = tgt - DIVIDE ( e, p )
VAR lrCol = IF ( lr <= lrMax, "{GOOD}", IF ( lr <= 1 - DIVIDE ( e, p ), "{NEUTRAL}", "{BAD}" ) )
VAR lrDelta = IF ( ISBLANK ( lrp ), "", "<span class='" & IF ( lr <= lrp, "g", "r" ) & "'>" & IF ( lr >= lrp, "&#9650; ", "&#9660; " ) & FORMAT ( ABS ( lr - lrp ) * 100, "0.00" ) & " pts</span> vs " & {prev_label} )
VAR uwp = pp - cp - ep
VAR uwDelta = IF ( ISBLANK ( pp ), "", "<span class='" & IF ( uw >= uwp, "g", "r" ) & "'>" & IF ( uw >= uwp, "&#9650; ", "&#9660; " ) & {money("ABS ( uw - uwp )")} & "</span> vs " & {prev_label} )
VAR bar = "<div class='tr'><div class='br' style='width:"
RETURN IF ( NOT ISBLANK ( p ) && p > 0,
"{CSS}<div class='ol sp'>"
& {header(step, section, f'{title} & " &middot; " & {sub}')}
& "<div class='kp'><div><span class='lb'>Underwriting result <span class='pl' style='background:" & IF ( uw >= 0, "{GOOD}", "{BAD}" ) & "'>" & IF ( uw >= 0, "Profit", "Loss" ) & "</span></span>"
& "<span class='kv' style='color:" & IF ( uw >= 0, "{INK}", "{BAD}" ) & "'>" & {money("uw")} & "</span>"
& "<span class='nt'>" & uwDelta & "</span></div>"
& "<div><span class='lb'>Loss ratio</span><span class='kv' style='color:" & lrCol & "'>" & FORMAT ( lr, "0.00%" ) & "</span>"
& "<span class='nt'>" & lrDelta & "</span><span class='nt'>Room for the target: " & FORMAT ( lrMax, "0.00%" ) & "</span></div></div>"
& "<div class='bars'><div class='rw'><div class='rv'><b>" & {money("p")} & "</b><span>Premium &middot; " & {delta_pct("p", "pp", True, prev_label)} & "</span></div>"
& bar & FORMAT ( DIVIDE ( p, mx ) * 100, "0.0" ) & "%;background:{INK}'></div></div></div>"
& "<div class='rw'><div class='rv'><b>" & {money("c")} & "</b><span>Claims &middot; " & {delta_pct("c", "cp", False, prev_label)} & "</span></div>"
& bar & FORMAT ( DIVIDE ( c, mx ) * 100, "0.0" ) & "%;background:{TER}'></div></div></div>"
& IF ( showE, "<div class='rw'><div class='rv'><b>" & {money("e")} & "</b><span>Expenses &middot; " & {delta_pct("e", "ep", False, prev_label)} & "</span></div>"
    & bar & FORMAT ( DIVIDE ( e, mx ) * 100, "0.0" ) & "%;background:{TER}'></div></div></div>" )
& "</div>"
& "<div class='gg'>" & gauge & "<div class='gv'><span class='lb'>Combined ratio</span><b style='color:" & crCol & "'>" & FORMAT ( cr, "0.00%" ) & "</b>"
& "<span class='nt'>" & gapTxt & "</span><span class='nt'>" & crDelta & "</span></div></div>"
& "</div>" )"""


NOW = card(
    step=1,
    section="Where we are today",
    title='"Current year " & [Current Year]',
    sub='"policies written in " & [Current Year]',
    p="[Written Premium]",
    c="[Ultimate Claims]",
    e="[Expenses]",
    pp="CALCULATE ( [Written Premium], dim_policy_year[POLICY_YEAR] = py )",
    cp="CALCULATE ( [Ultimate Claims], dim_policy_year[POLICY_YEAR] = py )",
    ep="CALCULATE ( [Expenses], dim_policy_year[POLICY_YEAR] = py )",
    prev_label="py",
)

FORECAST = card(
    step=2,
    section="What we expect",
    title='"Forecast " & [Forecast Year]',
    sub='"no price change assumed"',
    p="[FC Total Premium]",
    c="[FC Total Claims]",
    # next year's expenses at this year's expense ratio, so the two cards use one basis
    e="[FC Total Premium] * DIVIDE ( [Expenses], [Written Premium] )",
    pp="[Written Premium]",
    cp="[Ultimate Claims]",
    ep="[Expenses]",
    prev_label="[Current Year]",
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
            & "<span>Combined ratio: " & FORMAT ( [@cr], "0.00%" ) & " &rarr; " & FORMAT ( [@ecr], "0.00%" ) & " (projected) &middot; "
            & {money("[@wp]")} & " premium</span></li>",
        "",
        [@gain], DESC
    )
VAR oneOffTxt =
    IF ( NOT ISEMPTY ( oneOff ),
        "<div class='oo'><b>Potential one-off impact</b><br>"
        & CONCATENATEX ( oneOff, SUBSTITUTE ( dim_business_class[CLASS_DESC], "&", "&amp;" ) & " &middot; " & SUBSTITUTE ( dim_product[POLICY_TYPE_DESC], "&", "&amp;" ), ", ", [@gain], DESC )
        & IF ( COUNTROWS ( oneOff ) = 1, " is", " are" ) & " above target in " & [Current Year] & ", possibly due to unusually high claims, "
        & "and " & IF ( COUNTROWS ( oneOff ) = 1, "is", "are" ) & " projected to return within target next year. "
        & "Review large claims before making pricing adjustments.</div>" )
VAR leadTxt =
    "<p class='ld'><b>" & nOver & IF ( nOver = 1, " product is", " products are" ) & "</b> above the " & FORMAT ( tgt, "0.00%" ) & " combined ratio target in " & [Current Year] & ". "
    & "Bringing " & IF ( nOver = 1, "it", "them" ) & " back to target could generate <b>" & {money("gainAll")} & "</b> in additional profit"
    & IF ( uwAll > 0 && gainAll > uwAll, ", exceeding the total profit achieved in " & [Current Year] & " (" & {money("uwAll")} & ")", "" ) & ".</p>"
    & IF ( nTop > 0, "<div class='lh'><span>Highest-priority opportunities</span><span>Potential profit increase</span></div>", "" )
VAR sumBox =
    IF ( nTop > 0,
        "<div class='bx'>" & IF ( nTop = 1, "If the top opportunity is addressed:", "If the top " & nTop & " opportunities are addressed:" )
        & "<br>Projected profit: <b>" & {money("uwAll + gainTop")} & "</b> | Projected combined ratio: <b>"
        & FORMAT ( DIVIDE ( costAll - gainTop, wpAll ), "0.00%" ) & "</b>"
        & "<br>An estimated " & {money("gainTop")} & " increase in profit compared with " & [Current Year] & ".</div>" )
RETURN
"{CSS}<div class='ol sc'>"
& {header(3, "Where can we improve profitability?", '"Opportunities based on " & [Current Year] & " results"')}
& IF ( nOver = 0,
    "<p class='ld'>All products are within the " & FORMAT ( tgt, "0.00%" ) & " combined ratio target.</p>",
    leadTxt & IF ( nTop > 0, "<ol class='ls'>" & itemTxt & "</ol>" ) & oneOffTxt & sumBox )
& "</div>\""""


measures = {
    "OL Now Card HTML": NOW,
    "OL Forecast Card HTML": FORECAST,
    "OL Do Better Card HTML": BETTER,
}
OUT.write_text(json.dumps(measures, indent=1), encoding="utf-8")
for k, v in measures.items():
    OUT.with_name(f"{k}.dax").write_text(v, encoding="utf-8")   # one file per measure, to paste or compare
    print(k, len(v))
