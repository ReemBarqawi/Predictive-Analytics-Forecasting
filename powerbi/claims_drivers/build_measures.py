"""
Measures of the Claims drivers page (2b), written to measures.json for apply.ps1.

Run:  .venv/Scripts/python powerbi/claims_drivers/build_measures.py
Then: powershell -File powerbi/claims_drivers/apply.ps1 -Port <Power BI Desktop port>

Current year: each class at its Today Year (the same figures as page 2's detail card).
Forecast year: page 2's Exp Premium and Exp Claims (each line equal to the Forecast page, 12 months);
the claim count is the Forecast page's, shared between zones as the claims are.
"Without" large claims takes off the part of each claim above its limit (step 14, large_claims.py) in 2024,
and the forecast's large-claim load in 2025; the number of claims does not change.
"""
import json
from pathlib import Path

HERE = Path(__file__).parent
_n = [0]


def m(x, sign=False):
    """DAX text: amount as 1.23M / 4.56K / 789, with a minus sign (and a plus when sign)."""
    _n[0] += 1
    a, v = f"_a{_n[0]}", f"_v{_n[0]}"
    plus = f'IF ( {v} > 0, "+" ), ' if sign else ""
    return (f"( VAR {v} = {x} VAR {a} = ABS ( {v} ) RETURN IF ( ISBLANK ( {v} ), \"&ndash;\", "
            f"IF ( {v} < 0, \"&minus;\", {plus[:-2] if sign else 'BLANK ()'} ) & "
            f"SWITCH ( TRUE (), {a} >= 999500000, FORMAT ( {a} / 1E9, \"#,0.00\" ) & \"B\", "
            f"{a} >= 999500, FORMAT ( {a} / 1E6, \"#,0.00\" ) & \"M\", "
            f"{a} >= 1000, FORMAT ( {a} / 1E3, \"#,0.00\" ) & \"K\", FORMAT ( {a}, \"#,0\" ) ) ) )")


def pct(x):
    return f'FORMAT ( {x}, "+0.00%;-0.00%;0.00%" )'


def cnt(x):
    return f'FORMAT ( {x}, "#,0" )'


TODAY = ("SUMX ( VALUES ( dim_business_class[CLASS_DESC] ), VAR y = [Today Year] RETURN IF ( NOT ISBLANK ( y ), "
         "CALCULATE ( SUM ( fact_segment_performance[{col}] ), dim_policy_year[POLICY_YEAR] = y ) ) )")
# share of a line's next-year claims that falls in the zones and policy types in context
SHARE = ("DIVIDE ( [Exp Claims], CALCULATE ( [Exp Claims], REMOVEFILTERS ( dim_zone_summary ), REMOVEFILTERS ( dim_product ) ) )")
LINE12 = ('CALCULATE ( SUM ( fact_forecast_seasonal[{col}] ), fact_forecast_seasonal[PERIOD_TYPE] = "forecast", '
          'fact_forecast_seasonal[FORECAST_HORIZON] = "12M", REMOVEFILTERS ( fact_forecast_seasonal ), '
          'fact_forecast_seasonal[SEGMENT_ID] = c )')

W = "[CD Without]"
MEASURES = {
    "CD Without": ("IF ( SELECTEDVALUE ( 'CD Large Claims'[Order], 1 ) = 2, 1, 0 )", "0",
                   "1 when the page's Large claims slicer is on Without."),
    "CD Large 0": (TODAY.format(col="LARGE_CLAIMS"), "#,0", "Current year: the part of the claims above the large-claim limit."),
    "CD Large Paid 0": (TODAY.format(col="LARGE_PAID"), "#,0", "Current year: the paid part of CD Large 0."),
    "CD Premium 0": ("[Today Premium]", "#,0", "Current year premium (page 2's)."),
    "CD Claims 0": (f"[Today Claims] - {W} * [CD Large 0]", "#,0", "Current year expected final claims, with or without large claims."),
    "CD Reported 0": (f"[Reported Claims With Large] - {W} * [CD Large 0]", "#,0", "Current year: paid + outstanding."),
    "CD Paid 0": (f"[Paid Claims With Large] - {W} * [CD Large Paid 0]", "#,0", "Current year: paid so far."),
    "CD Count 0": ("[Ultimate Claim Count]", "#,0", "Current year: expected final number of claims (reported + still to come)."),
    "CD Premium 1": ("[Exp Premium]", "#,0", "Next year's premium if nothing changes (page 2's)."),
    "CD Large 1": ("SUMX ( VALUES ( dim_business_class[CLASS_DESC] ), VAR c = dim_business_class[CLASS_DESC] RETURN "
                   + LINE12.format(col="LARGE_SPREAD") + " * " + SHARE + " )", "#,0",
                   "Next year: the forecast's large-claim load (12 months), shared between zones as the claims are."),
    "CD Claims 1": (f"[Exp Claims] - {W} * [CD Large 1]", "#,0", "Next year expected final claims (page 2's), with or without large claims."),
    "CD Count 1": ("SUMX ( VALUES ( dim_business_class[CLASS_DESC] ), VAR c = dim_business_class[CLASS_DESC] RETURN "
                   + LINE12.format(col="FORECAST_CLAIM_COUNT") + " * " + SHARE + " )", "#,0",
                   "Next year: the Forecast page's number of claims (12 months), shared between zones as the claims are. "
                   "Motor's classes share one motor forecast, so their changes are the same."),
}

CSS = ("<style>*{box-sizing:border-box;margin:0}.cd{font:16px 'Segoe UI',Arial,sans-serif;color:#1A1A1A;background:#fff;height:100%;"
       "padding:10px 18px;display:flex;flex-direction:column;gap:6px}.cd>*{flex-shrink:0}.cd h2{font-size:21px}.n{color:#5C5C5C;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
       ".f{display:flex;align-items:center;gap:7px;height:54px}.f div{flex:1;height:100%;border:1px solid #DDD;border-radius:8px;padding:5px 4px;text-align:center;min-width:0;display:flex;flex-direction:column;justify-content:center}"
       ".f div.t{border-color:#1A1A1A;background:#F2F4F7}.f i{font-style:normal;font-size:24px;color:#5C5C5C}.f span{display:block;color:#5C5C5C;white-space:nowrap;font-size:14px}"
       ".f b{font-size:23px;font-variant-numeric:tabular-nums}.r3{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid #E0E0E0;padding-top:7px;margin-top:auto}"
       ".r3 span{display:block;color:#5C5C5C;font-size:14px}.r3 b{font-size:21px;font-variant-numeric:tabular-nums}.g{color:#28A745}.r{color:#B8002A}</style>")


def box(label, value, total=False):
    return f'"<div{" class=\'t\'" if total else ""}><span>{label}</span><b>" & {value} & "</b></div>"'


def op(s):
    return f'"<i>{s}</i>"'


def stat(label, value, cls=None):
    c = f'"<b class=\'" & {cls} & "\'>"' if cls else '"<b>"'
    return f'"<div><span>{label}</span>" & {c} & {value} & "</b></div>"'


YEAR0 = 'VAR y0 = MINX ( VALUES ( dim_business_class[CLASS_DESC] ), [Today Year] ) VAR y1 = MAXX ( VALUES ( dim_business_class[CLASS_DESC] ), [Today Year] ) VAR yr = IF ( y0 = y1, FORMAT ( y1, "0" ), y0 & "-" & y1 )'
current = f"""{YEAR0}
VAR p = [CD Premium 0] VAR c = [CD Claims 0] VAR rp = [CD Reported 0] VAR pd = COALESCE ( [CD Paid 0], 0 ) VAR n = [CD Count 0]
VAR wo = [CD Without] = 1 VAR rc = COALESCE ( [Recoveries], 0 )
-- the manager's formula (2026-11-26): Total Claims Amount = Paid + Outstanding + IBNR - Recovery; IBNR keeps the
-- reserving estimate (step 14). Only this card deducts recovery so far; the other figures are before recovery (P1-11).
RETURN IF ( NOT ISBLANK ( c ) && c > 0,
"{CSS}<div class='cd'><h2>Current year " & yr & "</h2><div class='f'>"
 & {box('Paid', m('pd'))} & {op('+')} & {box('Outstanding', m('rp - pd'))} & {op('+')} & {box('IBNR', m('c - rp'))} & {op('&minus;')} & {box('Recovery', m('rc'))}
 & "</div><div class='f'>" & {op('=')} & "<div class='t' style='flex-direction:row;justify-content:space-between;align-items:center;padding:0 16px'><span style='font-size:15px;color:#1A1A1A;font-weight:600'>Total Claims Amount</span><b>" & {m('c - rc')} & "</b></div>"
 & "</div><div class='n'>IBNR = late claims and cover still running. Large claims " & IF ( wo, "left out", "included" ) & ": <b>" & {m('[CD Large 0]')} & "</b>.</div><div class='r3'>"
 & {stat('Number of claims', cnt('n'))} & {stat('Cost per claim', cnt('DIVIDE ( c, n )'))} & {stat('Claims per 1M premium', 'FORMAT ( DIVIDE ( n, p ) * 1E6, "#,0.00" )')} & "</div></div>",
"{CSS}<div class='cd'><h2>Current year</h2><div class='n'>No claims in the current year for this selection.</div></div>" )"""

forecast = f"""VAR yN = FORMAT ( [Forecast Year], "0" )
VAR p = [CD Premium 1] VAR c = [CD Claims 1] VAR n = [CD Count 1] VAR c0 = [CD Claims 0] VAR n0 = [CD Count 0]
RETURN IF ( NOT ISBLANK ( c ) && c > 0,
"{CSS}<div class='cd'><h2>Forecast " & yN & "</h2><div class='f'>"
 & {box('Expected premium', m('p'))} & {op('&times;')} & {box('Claims per 1M premium', 'FORMAT ( DIVIDE ( n, p ) * 1E6, "#,0.00" )')} & {op('=')} & {box('Number of claims', cnt('n'), True)}
 & "</div><div class='f'>" & {box('Number of claims', cnt('n'))} & {op('&times;')} & {box('Cost per claim', cnt('DIVIDE ( c, n )'))} & {op('=')} & {box('Final claims', m('c'), True)}
 & "</div><div class='n'>What the forecast is made of. Before recovery.</div><div class='r3'>"
 & {stat('Number of claims vs this year', pct('DIVIDE ( n, n0 ) - 1'), 'IF ( n > n0, "r", "g" )')}
 & {stat('Cost per claim vs this year', pct('DIVIDE ( DIVIDE ( c, n ), DIVIDE ( c0, n0 ) ) - 1'), 'IF ( DIVIDE ( c, n ) > DIVIDE ( c0, n0 ), "r", "g" )')}
 & {stat('Final claims vs this year', pct('DIVIDE ( c, c0 ) - 1'), 'IF ( c > c0, "r", "g" )')} & "</div></div>",
"{CSS}<div class='cd'><h2>Forecast " & yN & "</h2><div class='n'>No claims expected for this selection.</div></div>" )"""

# line table: one row per line in context, largest next-year claims first, then the selection's total
TCSS = ("<style>*{box-sizing:border-box;margin:0}.cd{font:16px 'Segoe UI',Arial,sans-serif;color:#1A1A1A;background:#fff;height:100%;padding:10px 18px;overflow:auto}"
        "table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{text-align:right;padding:0 10px;height:31px;border-bottom:1px solid #EFEFEF}"
        "th{font-weight:400;color:#5C5C5C}tr.h th{font-weight:600;color:#1A1A1A;text-align:center}td:first-child,th:first-child,.l{text-align:left}"
        ".gl{border-left:2px solid #D5D5D5}td.k{font-weight:600}tr.a td{font-weight:700;border-top:1px solid #8C8C8C}.g{color:#28A745}.r{color:#B8002A}</style>")


def cells(C0, C1, N0, N1):
    chg = lambda a, b: f'"<td class=\'" & IF ( {a} > {b}, "r", "g" ) & "\'>"'
    return (f'"<td class=\'gl\'>" & {m(C0)} & "</td><td class=\'k\'>" & {m(C1)} & "</td>" & {chg(C1, C0)} & {m(f"{C1} - {C0}", True)} & "</td>"'
            f' & "<td class=\'gl\'>" & {cnt(N0)} & "</td><td class=\'k\'>" & {cnt(N1)} & "</td>" & {chg(N1, N0)} & {pct(f"DIVIDE ( {N1}, {N0} ) - 1")} & "</td>"'
            f' & "<td class=\'gl\'>" & {cnt(f"DIVIDE ( {C0}, {N0} )")} & "</td><td class=\'k\'>" & {cnt(f"DIVIDE ( {C1}, {N1} )")} & "</td>"'
            f' & {chg(f"DIVIDE ( {C1}, {N1} )", f"DIVIDE ( {C0}, {N0} )")} & {pct(f"DIVIDE ( DIVIDE ( {C1}, {N1} ), DIVIDE ( {C0}, {N0} ) ) - 1")} & "</td>"')


REASON = ('SWITCH ( TRUE (), ISBLANK ( {v} ), "&ndash;", ABS ( {a} ) >= ABS ( {b} ) && ABS ( {a} ) >= ABS ( {c} ), IF ( {a} < 0, "Less business", "More business" ), '
          'ABS ( {b} ) >= ABS ( {c} ), IF ( {b} < 0, "Fewer claims", "More claims" ), IF ( {c} < 0, "Cheaper claims", "More expensive claims" ) )')
lines = f"""VAR yr = MAXX ( VALUES ( dim_business_class[CLASS_DESC] ), [Today Year] ) VAR yN = [Forecast Year]
VAR _l0 = FILTER ( ADDCOLUMNS ( VALUES ( dim_business_class[CLASS_DESC] ), "C0", [CD Claims 0], "C1", [CD Claims 1], "N0", [CD Count 0], "N1", [CD Count 1], "P0", [CD Premium 0], "P1", [CD Premium 1] ), [C0] > 0 || [C1] > 0 )
-- exact split of each line's change (log-mean): premium x claims per premium x cost per claim; the lines add up
VAR _l1 = ADDCOLUMNS ( _l0, "OK", [C0] > 0 && [C1] > 0 && [N0] > 0 && [N1] > 0 && [P0] > 0 && [P1] > 0 )
VAR _l2 = ADDCOLUMNS ( _l1, "K", IF ( [OK], IF ( [C0] = [C1], [C0], DIVIDE ( [C1] - [C0], LN ( [C1] / [C0] ) ) ) ) )
VAR _l3 = ADDCOLUMNS ( _l2, "XA", IF ( [OK], [K] * LN ( [P1] / [P0] ) ), "XB", IF ( [OK], [K] * LN ( DIVIDE ( [N1], [P1] ) / DIVIDE ( [N0], [P0] ) ) ), "XC", IF ( [OK], [K] * LN ( DIVIDE ( [C1], [N1] ) / DIVIDE ( [C0], [N0] ) ) ) )
VAR h = "<th class='gl'>" & yr & "</th><th>" & yN & "</th><th>Change</th>"
VAR body = CONCATENATEX ( _l3, "<tr><td>" & dim_business_class[CLASS_DESC] & "</td>" & {cells('[C0]', '[C1]', '[N0]', '[N1]')} & "<td class='gl l'>" & {REASON.format(v='[K]', a='[XA]', b='[XB]', c='[XC]')} & "</td></tr>", "", [C1], DESC )
VAR TA = SUMX ( _l3, [XA] ) VAR TB = SUMX ( _l3, [XB] ) VAR TC = SUMX ( _l3, [XC] )
VAR T0 = SUMX ( _l3, [C0] ) VAR T1 = SUMX ( _l3, [C1] ) VAR M0 = SUMX ( _l3, [N0] ) VAR M1 = SUMX ( _l3, [N1] )
RETURN IF ( NOT ISEMPTY ( _l3 ),
"{TCSS}<div class='cd'><table><tr class='h'><th></th><th colspan='3' class='gl'>Final claims</th><th colspan='3' class='gl'>Number of claims</th><th colspan='3' class='gl'>Cost per claim (SAR)</th><th class='gl l'>Main reason</th></tr><tr><th>Line</th>" & h & h & h & "<th class='gl'></th></tr>"
 & body & IF ( COUNTROWS ( _l3 ) > 1, "<tr class='a'><td>All lines</td>" & {cells('T0', 'T1', 'M0', 'M1')} & "<td class='gl l'>" & {REASON.format(v='TA', a='TA', b='TB', c='TC')} & "</td></tr>" ) & "</table></div>" )"""

HTML = {
    "CD Current HTML": (current, "HTML Content visual, left section of the Claims drivers page: how this year's claims add up."),
    "CD Forecast HTML": (forecast, "HTML Content visual, right section of the Claims drivers page: what next year's claims are made of."),
    "CD Lines HTML": (lines, "HTML Content visual, bottom of the Claims drivers page: claims, number and cost per claim by line, with the main reason for the change."),
}
out = [{"name": k, "expr": v[0], "fmt": v[1], "desc": v[2]} for k, v in MEASURES.items()]
out += [{"name": k, "expr": v[0], "fmt": "", "desc": v[1]} for k, v in HTML.items()]
(HERE / "measures.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(out), "measures written")
