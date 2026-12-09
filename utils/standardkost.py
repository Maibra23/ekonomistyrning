"""Standard cost variance analysis functions.

Covers variance decomposition for variable direct costs (volume,
price, efficiency) and fixed overhead variance, plus two statistical
tools around them: an OLS regression that splits overhead into a fixed
part and a variable rate, and control charts (Shewhart and EWMA) that
separate random variance from variance worth investigating.

Pure functions, no streamlit imports.
"""
from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy import stats


def variance_decomposition_rorlig(
    standard_volym: float,
    standard_pris: float,
    standard_forbrukning_per_styck: float,
    verklig_volym: float,
    verkligt_pris: float,
    verklig_forbrukning_per_styck: float,
) -> dict:
    """Decompose total cost variance into volume, price, and efficiency.

    Convention: Positive = unfavorable (actual > standard), Negative = favorable.

    The three components sum to the total variance (actual cost - standard cost):
        Volymavvikelse        = (Verklig volym - Standard volym) * Standard pris * Standard forbrukning per styck
        Prisavvikelse         = (Verkligt pris - Standard pris) * Verklig forbrukning per styck * Verklig volym
        Effektivitetsavvikelse = (Verklig forbrukning per styck - Standard forbrukning per styck) * Standard pris * Verklig volym

    Args:
        standard_volym: Budgeted production volume (units).
        standard_pris: Standard price per unit of input (e.g. kr/kg).
        standard_forbrukning_per_styck: Standard input consumption per unit produced (e.g. kg/unit).
        verklig_volym: Actual production volume (units).
        verkligt_pris: Actual price per unit of input.
        verklig_forbrukning_per_styck: Actual input consumption per unit produced.

    Returns:
        Dict with keys: volymavvikelse, prisavvikelse, effektivitetsavvikelse, total,
        volymavvikelse_favorable (bool), prisavvikelse_favorable (bool),
        effektivitetsavvikelse_favorable (bool), reconciliation_ok (bool),
        standard_kostnad, verklig_kostnad.
    """
    # Total costs
    standard_kostnad = standard_volym * standard_pris * standard_forbrukning_per_styck
    verklig_kostnad = verklig_volym * verkligt_pris * verklig_forbrukning_per_styck

    # Variance components per METHODOLOGY.md section 5.1
    volymavvikelse = (
        (verklig_volym - standard_volym)
        * standard_pris
        * standard_forbrukning_per_styck
    )
    prisavvikelse = (
        (verkligt_pris - standard_pris)
        * verklig_forbrukning_per_styck
        * verklig_volym
    )
    effektivitetsavvikelse = (
        (verklig_forbrukning_per_styck - standard_forbrukning_per_styck)
        * standard_pris
        * verklig_volym
    )

    total = verklig_kostnad - standard_kostnad
    component_sum = volymavvikelse + prisavvikelse + effektivitetsavvikelse

    # Allow small floating-point rounding differences
    reconciliation_ok = abs(component_sum - total) < 1e-6

    return {
        "volymavvikelse": volymavvikelse,
        "prisavvikelse": prisavvikelse,
        "effektivitetsavvikelse": effektivitetsavvikelse,
        "total": total,
        "volymavvikelse_favorable": volymavvikelse < 0,
        "prisavvikelse_favorable": prisavvikelse < 0,
        "effektivitetsavvikelse_favorable": effektivitetsavvikelse < 0,
        "reconciliation_ok": reconciliation_ok,
        "standard_kostnad": standard_kostnad,
        "verklig_kostnad": verklig_kostnad,
    }


def variance_fixed_overhead(
    standard_belopp: float,
    verkligt_belopp: float,
) -> dict:
    """Compute fixed overhead variance.

    Simple difference: Verklig - Budget.
    Positive = unfavorable, Negative = favorable.

    Args:
        standard_belopp: Budgeted fixed overhead amount.
        verkligt_belopp: Actual fixed overhead amount.

    Returns:
        Dict with keys: avvikelse, favorable (bool), standard_belopp, verkligt_belopp.
    """
    avvikelse = verkligt_belopp - standard_belopp

    return {
        "avvikelse": avvikelse,
        "favorable": avvikelse < 0,
        "standard_belopp": standard_belopp,
        "verkligt_belopp": verkligt_belopp,
    }


def variance_summary(component_results: list[dict]) -> pd.DataFrame:
    """Summarize multiple variance decompositions into one DataFrame.

    Each dict in the list must have been produced by variance_decomposition_rorlig
    and should additionally contain a 'komponent' key with the component name.
    If 'komponent' is missing, a default name "Komponent {i+1}" is used.

    Args:
        component_results: List of dicts from variance_decomposition_rorlig,
            optionally enriched with a 'komponent' key.

    Returns:
        DataFrame with columns: komponent, volymavvikelse, prisavvikelse,
        effektivitetsavvikelse, total.
    """
    rows = []
    for i, result in enumerate(component_results):
        rows.append(
            {
                "komponent": result.get("komponent", f"Komponent {i + 1}"),
                "volymavvikelse": result["volymavvikelse"],
                "prisavvikelse": result["prisavvikelse"],
                "effektivitetsavvikelse": result["effektivitetsavvikelse"],
                "total": result["total"],
            }
        )

    columns = [
        "komponent",
        "volymavvikelse",
        "prisavvikelse",
        "effektivitetsavvikelse",
        "total",
    ]
    return pd.DataFrame(rows, columns=columns)


def variance_fixed_overhead_volume(
    budget_belopp: float,
    verkligt_belopp: float,
    normal_volym: float,
    verklig_volym: float,
) -> dict:
    """Split the fixed-overhead variance into budget and volume parts.

    Fixed overhead is absorbed into products at budget / normalvolym per
    unit. When the actual volume differs from the normal volume, more or
    less than the budget is absorbed; that difference is the volume
    variance (sysselsättningsavvikelse).

        Budgetavvikelse  = verkligt - budget
        Fördelat         = budget / normalvolym × verklig volym
        Volymavvikelse   = budget - fördelat
        Total            = verkligt - fördelat = budget- + volymavvikelse

    Positive = unfavorable, negative = favorable.
    """
    rate = budget_belopp / normal_volym if normal_volym else 0.0
    absorberat = rate * verklig_volym
    budgetavvikelse = verkligt_belopp - budget_belopp
    volymavvikelse = budget_belopp - absorberat if normal_volym else 0.0
    return {
        "satser_per_styck": rate,
        "absorberat": absorberat,
        "budgetavvikelse": budgetavvikelse,
        "volymavvikelse": volymavvikelse,
        "total": budgetavvikelse + volymavvikelse,
        "budgetavvikelse_favorable": budgetavvikelse < 0,
        "volymavvikelse_favorable": volymavvikelse < 0,
    }


# ---------------------------------------------------------------------------
# Splitting overhead into fixed and variable: OLS regression
# ---------------------------------------------------------------------------


def ols_cost_split(
    activity: Sequence[float] | Sequence[Sequence[float]],
    cost: Sequence[float],
) -> dict:
    """Fit total overhead = a + b·activity by ordinary least squares.

    ``activity`` is one driver per observation, or a row of drivers per
    observation for multiple regression (cost = a + b1·x1 + b2·x2 ...).
    ``a`` estimates the fixed overhead per period and each ``b`` the
    variable rate per driver unit. R² tells how much of the cost variation
    the drivers explain; each slope gets a t-value and p-value, so the
    student can tell whether a driver matters at all.

    Returns a dict with ``a``, ``b`` (list), ``r2``, ``adj_r2``, ``n``,
    ``se_b``, ``t_b``, ``p_b`` (lists), ``fitted`` and ``residuals``.
    Raises ValueError with fewer observations than coefficients + 1 or
    when a driver does not vary.
    """
    x = np.asarray(activity, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    y = np.asarray(cost, dtype=float)
    n, k = x.shape
    if n != len(y):
        raise ValueError("Lika många observationer krävs för drivare och kostnad.")
    if n < k + 2:
        raise ValueError("För få observationer för regressionen.")
    if np.any(np.ptp(x, axis=0) == 0):
        raise ValueError("En kostnadsdrivare varierar inte mellan perioderna.")
    design = np.column_stack([np.ones(n), x])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    fitted = design @ coef
    resid = y - fitted
    ss_res = float(resid @ resid)
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    dof = n - k - 1
    adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / dof if dof > 0 else r2
    sigma2 = ss_res / dof
    cov = sigma2 * np.linalg.inv(design.T @ design)
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    with np.errstate(divide="ignore", invalid="ignore"):
        t_vals = np.where(se > 0, coef / se, np.inf)
    p_vals = 2 * stats.t.sf(np.abs(t_vals), dof)
    return {
        "a": float(coef[0]),
        "b": [float(v) for v in coef[1:]],
        "r2": float(r2),
        "adj_r2": float(adj_r2),
        "n": int(n),
        "se_b": [float(v) for v in se[1:]],
        "t_b": [float(v) for v in t_vals[1:]],
        "p_b": [float(v) for v in p_vals[1:]],
        "fitted": [float(v) for v in fitted],
        "residuals": [float(v) for v in resid],
    }


def high_low_split(activity: Sequence[float], cost: Sequence[float]) -> dict:
    """The high-low method: a line through the lowest and highest activity.

    Uses only two observations, which is why it is compared with OLS.
    Returns ``a``, ``b``, and the indexes ``low`` and ``high`` it used.
    """
    x = [float(v) for v in activity]
    y = [float(v) for v in cost]
    low = min(range(len(x)), key=lambda i: x[i])
    high = max(range(len(x)), key=lambda i: x[i])
    if x[high] == x[low]:
        raise ValueError("Aktiviteten varierar inte.")
    b = (y[high] - y[low]) / (x[high] - x[low])
    return {"a": y[high] - b * x[high], "b": b, "low": low, "high": high}


# ---------------------------------------------------------------------------
# Which variances to investigate: control charts (SPC)
# ---------------------------------------------------------------------------


def individuals_chart(
    values: Sequence[float],
    *,
    baseline: int,
    k: float = 3.0,
    center: float = 0.0,
) -> dict:
    """Shewhart chart for individual values (one variance per period).

    σ is estimated from the average moving range of the first ``baseline``
    periods (σ ≈ MR̄ / 1,128), the usual estimate when each period has one
    observation. Limits are ``center ± k·σ``; with a correct standard the
    expected variance, and so the centre line, is zero.

    Returns ``center``, ``sigma``, ``ucl`` and ``lcl`` (one value each per
    period, constant here) and ``stat`` (the plotted values).
    """
    v = np.asarray(values, dtype=float)
    base = v[: max(2, min(int(baseline), len(v)))]
    if len(base) < 2:
        raise ValueError("Minst två perioder behövs för att skatta spridningen.")
    sigma = float(np.abs(np.diff(base)).mean() / 1.128)
    n = len(v)
    return {
        "center": float(center),
        "sigma": sigma,
        "ucl": [center + k * sigma] * n,
        "lcl": [center - k * sigma] * n,
        "stat": [float(x) for x in v],
    }


def ewma_chart(
    values: Sequence[float],
    *,
    baseline: int,
    k: float = 3.0,
    lam: float = 0.2,
    center: float = 0.0,
) -> dict:
    """EWMA chart: a weighted average that reacts to small, lasting shifts.

    z_t = λ·x_t + (1 − λ)·z_{t−1}, starting at the centre line. The limits
    widen over the first periods towards center ± k·σ·√(λ / (2 − λ)). σ is
    estimated as in :func:`individuals_chart`.
    """
    base = individuals_chart(values, baseline=baseline, k=k, center=center)
    sigma = base["sigma"]
    z = float(center)
    stat, ucl, lcl = [], [], []
    for i, x in enumerate(values, start=1):
        z = lam * float(x) + (1 - lam) * z
        width = k * sigma * math.sqrt(lam / (2 - lam) * (1 - (1 - lam) ** (2 * i)))
        stat.append(z)
        ucl.append(center + width)
        lcl.append(center - width)
    return {"center": float(center), "sigma": sigma, "ucl": ucl, "lcl": lcl, "stat": stat}


def control_signals(chart: dict, *, run: int = 7) -> list[dict]:
    """Periods that call for an investigation.

    Two rules: a point outside the control limits, and ``run`` consecutive
    points on the same side of the centre line (a non-random trend; above
    the line is a run of unfavourable variances). Returns one dict per
    flagged period with ``index`` (0-based), ``rule`` ("utanför" or
    "serie") and ``side`` ("ofördelaktig" above the centre line,
    "fördelaktig" below).
    """
    stat, center = chart["stat"], chart["center"]
    flagged: dict[int, dict] = {}
    for i, x in enumerate(stat):
        if x > chart["ucl"][i] or x < chart["lcl"][i]:
            flagged[i] = {
                "index": i,
                "rule": "utanför",
                "side": "ofördelaktig" if x > center else "fördelaktig",
            }
    streak_side, streak = 0, 0
    for i, x in enumerate(stat):
        side = 1 if x > center else -1 if x < center else 0
        streak = streak + 1 if side != 0 and side == streak_side else (1 if side else 0)
        streak_side = side
        if streak >= run and i not in flagged:
            flagged[i] = {
                "index": i,
                "rule": "serie",
                "side": "ofördelaktig" if side > 0 else "fördelaktig",
            }
    return [flagged[i] for i in sorted(flagged)]
