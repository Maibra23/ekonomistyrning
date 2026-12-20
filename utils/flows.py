"""Visuals that show how the numbers of a calculation hang together.

Two kinds, both built from the student's own numbers:

* **Flow diagrams** (Plotly Sankey): money flowing from its parts into the
  totals, e.g. direct material + overheads → manufacturing cost →
  full cost → price. Band widths show each part's share.
* **Formula chains** (HTML): the formula drawn as boxes and arrows with
  the actual values, shown in the "Förklaring" panel.

Every builder copes with zero, negative and loss cases: a zero part is
left out instead of drawing an empty band, and a shortfall (a loss, or a
negative contribution margin) is drawn as its own red source so the
diagram still balances.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import plotly.graph_objects as go

from utils.charts import _is_dark_theme, apply_layout
from utils.formatting import display_minus, format_number, format_percent, format_sek
from utils.i18n import t
from utils.ui import CHART_CATEGORICAL, TOKENS, TOKENS_DARK

# Below this many kronor a band is invisible anyway; leaving it out keeps
# the diagram free of hairline links.
_MIN_FLOW = 0.005

def _role_colors(dark: bool) -> dict[str, str]:
    tk = TOKENS_DARK if dark else TOKENS
    return {
        "direct": tk["primary"],
        "overhead": CHART_CATEGORICAL[1],
        "overhead2": CHART_CATEGORICAL[2],
        "subtotal": CHART_CATEGORICAL[3],
        "total": tk["reference"] if dark else CHART_CATEGORICAL[4],
        "profit": tk["positive"],
        "loss": tk["negative"],
    }


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {alpha})"


def _kr(value: float, decimals: int = 0) -> str:
    return display_minus(format_sek(value, decimals))


@dataclass
class Flow:
    """A Sankey diagram under construction: named nodes and their links."""

    decimals: int = 0

    def __post_init__(self) -> None:
        self.labels: list[str] = []
        self.roles: list[str] = []
        self.index: dict[str, int] = {}
        self.links: list[tuple[int, int, float]] = []

    def node(self, key: str, label: str, role: str) -> int:
        if key not in self.index:
            self.index[key] = len(self.labels)
            self.labels.append(label)
            self.roles.append(role)
        return self.index[key]

    def link(self, source: int, target: int, value: float) -> None:
        if value > _MIN_FLOW:
            self.links.append((source, target, float(value)))

    def figure(self, title: str, height: int = 360) -> go.Figure | None:
        """The Sankey figure, or None when there is nothing to draw."""
        if not self.links:
            return None
        used = sorted({i for s, d, _ in self.links for i in (s, d)})
        remap = {old: new for new, old in enumerate(used)}
        inflow = [0.0] * len(used)
        outflow = [0.0] * len(used)
        for s, d, v in self.links:
            outflow[remap[s]] += v
            inflow[remap[d]] += v
        labels = [
            f"{self.labels[old]}<br>{_kr(max(inflow[remap[old]], outflow[remap[old]]), self.decimals)}"
            for old in used
        ]
        dark = _is_dark_theme()
        palette = _role_colors(dark)
        colors = [palette[self.roles[old]] for old in used]
        fig = go.Figure(go.Sankey(
            arrangement="snap",
            valueformat=",.0f" if self.decimals == 0 else ",.2f",
            valuesuffix=" kr",
            node={
                "label": labels,
                "color": colors,
                "pad": 18,
                "thickness": 16,
                "line": {"width": 0},
                "hovertemplate": "%{label}<extra></extra>",
            },
            link={
                "source": [remap[s] for s, _, _ in self.links],
                "target": [remap[d] for _, d, _ in self.links],
                "value": [v for _, _, v in self.links],
                "color": [
                    _rgba(palette[self.roles[s]], 0.5 if dark else 0.35) for s, _, _ in self.links
                ],
            },
        ))
        apply_layout(fig, title=title, height=height, legend="none")
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        fig.update_layout(margin={"l": 8, "r": 8, "b": 8})
        return fig


# ---------------------------------------------------------------------------
# Flow diagrams
# ---------------------------------------------------------------------------


def selfcost_flow(
    dm: float, mo: float, dl: float, to: float, ao: float, fo: float, vinst: float,
) -> go.Figure | None:
    """Per-unit build-up: direct costs and overheads → full cost → price.

    All arguments are kronor per unit. ``vinst`` below zero (a price under
    full cost) is drawn as a red loss band out of the full cost.
    """
    f = Flow(decimals=2)
    tvk = f.node("tvk", t("Tillverkningskostnad"), "subtotal")
    sk = f.node("sk", t("Självkostnad"), "total")
    for key, label, role, value in (
        ("dm", t("Direkt material"), "direct", dm),
        ("mo", t("Materialomkostnad (MO)"), "overhead", mo),
        ("dl", t("Direkt lön"), "direct", dl),
        ("to", t("Tillverkningsomkostnad (TO)"), "overhead", to),
    ):
        f.link(f.node(key, label, role), tvk, value)
    f.link(tvk, sk, dm + mo + dl + to)
    for key, label, value in (
        ("ao", t("Administrationsomkostnad (AO)"), ao),
        ("fo", t("Försäljningsomkostnad (FO)"), fo),
    ):
        f.link(f.node(key, label, "overhead2"), sk, value)
    full = dm + mo + dl + to + ao + fo
    if vinst >= 0:
        pris = f.node("pris", t("Pris"), "total")
        f.link(sk, pris, full)
        f.link(f.node("vinst", t("Vinst"), "profit"), pris, vinst)
    else:
        pris = f.node("pris", t("Pris"), "total")
        f.link(sk, pris, full + vinst)
        f.link(sk, f.node("forlust", t("Förlust"), "loss"), -vinst)
    return f.figure(t("Så byggs priset upp per styck (kr)"), height=380)


def contribution_flow(intakt: float, rorlig: float, fasta: float) -> go.Figure | None:
    """Revenue → variable costs and contribution margin → fixed costs and result.

    A contribution margin that does not cover the fixed costs leaves a red
    loss source feeding the uncovered fixed costs; a negative contribution
    margin also gets a red source for the variable costs revenue misses.
    """
    f = Flow()
    intakt_n = f.node("intakt", t("Intäkter"), "direct")
    rorlig_n = f.node("rorlig", t("Rörliga kostnader"), "overhead")
    fasta_n = f.node("fasta", t("Fasta kostnader"), "overhead2")
    tb = intakt - rorlig
    if tb >= 0:
        tb_n = f.node("tb", t("Täckningsbidrag"), "subtotal")
        f.link(intakt_n, rorlig_n, rorlig)
        f.link(intakt_n, tb_n, tb)
        f.link(tb_n, fasta_n, min(tb, fasta))
        f.link(tb_n, f.node("vinst", t("Vinst"), "profit"), tb - fasta)
        f.link(f.node("forlust", t("Förlust"), "loss"), fasta_n, fasta - tb)
    else:
        f.link(intakt_n, rorlig_n, intakt)
        f.link(f.node("neg_tb", t("Negativt täckningsbidrag"), "loss"), rorlig_n, -tb)
        f.link(f.node("forlust", t("Förlust"), "loss"), fasta_n, fasta)
    return f.figure(t("Från intäkt till resultat (kr)"))


def abc_flow(
    activities: Sequence[Mapping],
    allocation: Mapping[str, Mapping[str, float]],
    direct_costs: Mapping[str, float],
) -> go.Figure | None:
    """Resources → activities → products, the ABC cost assignment.

    ``allocation[product][activity]`` is the activity cost assigned to the
    product; ``direct_costs[product]`` its direct cost. Activity cost the
    products do not consume flows to an "Ej fördelat" node.
    """
    f = Flow()
    pool = f.node("pool", t("Resurser (omkostnader)"), "total")
    direct = f.node("direct", t("Direkta kostnader"), "direct")
    for i, act in enumerate(activities):
        name = str(act["name"])
        role = "overhead" if i % 2 == 0 else "overhead2"
        act_n = f.node(f"a:{name}", name, role)
        total = float(act.get("total_cost", 0.0))
        f.link(pool, act_n, total)
        allocated = 0.0
        for product, by_activity in allocation.items():
            value = float(by_activity.get(name, 0.0))
            allocated += value
            f.link(act_n, f.node(f"p:{product}", str(product), "subtotal"), value)
        f.link(act_n, f.node("rest", t("Ej fördelat"), "loss"), total - allocated)
    for product, value in direct_costs.items():
        f.link(direct, f.node(f"p:{product}", str(product), "subtotal"), float(value))
    return f.figure(t("Från resurser via aktiviteter till produkter (kr)"), height=420)


# ---------------------------------------------------------------------------
# Formula chains
# ---------------------------------------------------------------------------

# A chain row is a sequence of boxes and operators:
#   ("box", label, value_text, kind)  kind: input | step | total | negative
#   ("op", symbol)
Token = tuple


def _box(label: str, value: str, kind: str = "input") -> Token:
    return ("box", label, value, kind)


def _op(symbol: str) -> Token:
    return ("op", symbol)


def chain_html(
    rows: Sequence[tuple[str, Sequence[Token]]],
    caption: str = "",
    *,
    stamp: str | None = None,
    stamp_tone: str = "ok",
    title: str | None = None,
) -> str:
    """Render formula rows as a calculation tape (utils.ui.calc_tape).

    Each row is (title, tokens). A box becomes a tape line with the
    operator in front of it; a "total" box becomes a subtotal (rule above).
    The box marked "grand", else the last total, becomes the final total
    (rule above, double rule below, marker). A row that starts with the
    previous row's result continues the tape without repeating it; other
    rows get their title as a small group label.
    """
    from utils.ui import calc_tape

    tape: list[tuple[str, str, str, str]] = []
    total_at: int | None = None
    last_result: str | None = None
    for title_text, tokens in rows:
        boxes: list[tuple[str, tuple]] = []
        op = ""
        for token in tokens:
            if token[0] == "op":
                op = token[1]
            else:
                boxes.append((op, token))
                op = ""
        if not boxes:
            continue
        first_label = boxes[0][1][1]
        if last_result is not None and first_label == last_result:
            boxes = boxes[1:]
        elif title_text and tape:
            tape.append(("", title_text, "", "group"))
        for op_sym, (_, label, value, kind) in boxes:
            if kind == "grand":
                total_at = len(tape)
                tape.append((op_sym, label, value, "total"))
            elif kind == "unknown":
                tape.append((op_sym, label, value, "item-unknown"))
            elif kind in ("total", "negative"):
                suffix = "-negative" if kind == "negative" else ""
                tape.append((op_sym, label, value, "subtotal" + suffix))
            else:
                tape.append((op_sym, label, value, "item"))
        last_result = boxes[-1][1][1] if boxes else last_result
    if total_at is None:
        for i in range(len(tape) - 1, -1, -1):
            if tape[i][3].startswith("subtotal"):
                op_sym, label, value, kind = tape[i]
                tape[i] = (op_sym, label, value, kind.replace("subtotal", "total"))
                break
    return calc_tape(tape, stamp=stamp, stamp_tone=stamp_tone, title=title, caption=caption)


def selfcost_chain(
    dm: float, dl: float, mo_pct: float, to_pct: float,
    ao_pct: float, fo_pct: float, markup_pct: float,
    check_total: float | None = None,
) -> str:
    """The pålägg method with the student's numbers, per unit.

    ``check_total`` is the calculator's självkostnad per styck. When given,
    the tape reconciles against it: the AVSTÄMT stamp when the sums agree to
    the öre, else a red stamp with the difference.
    """
    mo = dm * mo_pct / 100
    to = dl * to_pct / 100
    tvk = dm + mo + dl + to
    ao = tvk * ao_pct / 100
    fo = tvk * fo_pct / 100
    sk = tvk + ao + fo
    vinst = sk * markup_pct / 100
    pct = lambda p: format_percent(p / 100)  # noqa: E731
    rows = [
        (t("1. Tillverkningskostnad per styck"), [
            _box(t("Direkt material"), _kr(dm, 2)), _op("+"),
            _box(t("MO {0} av DM", pct(mo_pct)), _kr(mo, 2), "step"), _op("+"),
            _box(t("Direkt lön"), _kr(dl, 2)), _op("+"),
            _box(t("TO {0} av DL", pct(to_pct)), _kr(to, 2), "step"), _op("="),
            _box(t("Tillverkningskostnad"), _kr(tvk, 2), "total"),
        ]),
        (t("2. Självkostnad per styck"), [
            _box(t("Tillverkningskostnad"), _kr(tvk, 2)), _op("+"),
            _box(t("AO {0}", pct(ao_pct)), _kr(ao, 2), "step"), _op("+"),
            _box(t("FO {0}", pct(fo_pct)), _kr(fo, 2), "step"), _op("="),
            _box(t("Självkostnad"), _kr(sk, 2), "grand"),
        ]),
        (t("3. Pris per styck"), [
            _box(t("Självkostnad"), _kr(sk, 2)), _op("+"),
            _box(t("Vinstpålägg {0}", pct(markup_pct)), _kr(vinst, 2), "step"), _op("="),
            _box(t("Pris"), _kr(sk + vinst, 2), "total"),
        ]),
    ]
    stamp, tone = None, "ok"
    if check_total is not None:
        diff = sk - check_total
        if abs(diff) < 0.005:
            stamp = t("Avstämt")
        else:
            stamp, tone = t("Differens {0}", _kr(abs(diff), 2)), "diff"
    return chain_html(
        rows,
        caption=t("AO och FO läggs på tillverkningskostnaden, MO på direkt material och TO på direkt lön."),
        stamp=stamp,
        stamp_tone=tone,
    )


def contribution_chain(pris: float, rorlig: float, fasta: float, volym: float) -> str:
    """Contribution margin, result and break-even with the student's numbers."""
    tb = pris - rorlig
    total_tb = tb * volym
    resultat = total_tb - fasta
    rows = [
        (t("1. Täckningsbidrag per styck"), [
            _box(t("Pris"), _kr(pris, 2)), _op("−"),
            _box(t("Rörlig kostnad"), _kr(rorlig, 2)), _op("="),
            _box(t("TB per styck"), _kr(tb, 2), "total" if tb > 0 else "negative"),
        ]),
        (t("2. Resultat"), [
            _box(t("TB per styck"), _kr(tb, 2)), _op("×"),
            _box(t("Volym"), t("{0} st", format_number(volym, 0))), _op("−"),
            _box(t("Fasta kostnader"), _kr(fasta)), _op("="),
            _box(t("Resultat"), _kr(resultat), "total" if resultat >= 0 else "negative"),
        ]),
    ]
    if tb > 0:
        nollpunkt = fasta / tb
        rows.append((t("3. Nollpunkt"), [
            _box(t("Fasta kostnader"), _kr(fasta)), _op("÷"),
            _box(t("TB per styck"), _kr(tb, 2)), _op("="),
            _box(t("Nollpunktsvolym"), t("{0} st", format_number(nollpunkt, 0)), "total"),
        ]))
        caption = t("Varje såld enhet bidrar med TB per styck till att täcka de fasta kostnaderna.")
    else:
        caption = t("TB per styck är inte positivt, så det finns ingen nollpunkt: varje såld enhet ökar förlusten.")
    return chain_html(rows, caption=caption)


def abc_chain(activities: Sequence[Mapping], products: Sequence[Mapping]) -> str:
    """Activity rates, then each product's cost built from them."""
    rates: dict[str, float] = {}
    rows: list[tuple[str, Sequence[Token]]] = []
    for act in activities:
        volume = float(act.get("total_driver_volume") or 0.0)
        rate = float(act.get("total_cost", 0.0)) / volume if volume else 0.0
        rates[str(act["name"])] = rate
        driver = str(act.get("cost_driver") or t("drivare"))
        rate_tokens = [
            _box(t("Kostnad"), _kr(float(act.get("total_cost", 0.0)))), _op("÷"),
            _box(t("Drivvolym"), f"{format_number(volume, 0)} {driver}"), _op("="),
            _box(t("Kostnad per {0}", driver), _kr(rate, 2), "total"),
        ]
        rows.append((t("Aktivitet: {0}", act["name"]), rate_tokens))
    for product in products:
        tokens: list[Token] = [_box(t("Direkt kostnad"), _kr(float(product.get("direct_cost", 0.0))))]
        total = float(product.get("direct_cost", 0.0))
        for name, rate in rates.items():
            used = float((product.get("driver_consumption") or {}).get(name, 0.0))
            if used == 0:
                continue
            cost = used * rate
            total += cost
            tokens += [_op("+"), _box(f"{name}: {format_number(used, 0)} × {_kr(rate, 2)}", _kr(cost), "step")]
        units = float(product.get("units") or 1.0)
        tokens += [_op("="), _box(t("Total kostnad"), _kr(total), "total")]
        if units != 1:
            tokens += [_op("÷"), _box(t("Enheter"), format_number(units, 0)), _op("="),
                       _box(t("Per styck"), _kr(total / units, 2), "total")]
        rows.append((t("Produkt: {0}", product["name"]), tokens))
    return chain_html(rows, caption=t("Aktivitetens kostnad per drivare gånger produktens förbrukning ger produktens andel."))
