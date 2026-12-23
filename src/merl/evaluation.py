"""The analysis fixed in docs/merl/pre-analysis-plan.md: difference-in-differences on a facility panel."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
from scipy import stats

from merl import store
from merl.config import TRUTH, programme
from merl.estimate import analysis_table

DOMAINS = ["amenities", "equipment", "precautions", "diagnostics", "medicines"]
OUTCOMES = {
    "OC1": ("readiness_index", "Mean readiness index"),
    "OC2": ("is_ready", "Index of 70 or more"),
    "OC3": ("has_all_tracers", "All tracer medicines in stock"),
    "OC4": ("has_all_equipment", "All basic equipment working"),
} | {d: (f"score_{d}", f"{d.capitalize()} score") for d in DOMAINS}


def wls(y: np.ndarray, x: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    root = np.sqrt(w)[:, None]
    xs, ys = x * root, y * root[:, 0]
    bread = np.linalg.inv(xs.T @ xs)
    beta = bread @ xs.T @ ys
    return beta, ys - xs @ beta, bread


def cr2(x: np.ndarray, w: np.ndarray, resid: np.ndarray, bread: np.ndarray, cluster: np.ndarray) -> np.ndarray:
    """Cluster-robust covariance with the CR2 correction (Bell and McCaffrey), for weighted residuals."""
    xs = x * np.sqrt(w)[:, None]
    meat = np.zeros((x.shape[1], x.shape[1]))
    for g in np.unique(cluster):
        k = cluster == g
        hat = xs[k] @ bread @ xs[k].T
        values, vectors = np.linalg.eigh(np.eye(k.sum()) - hat)
        adjust = vectors @ np.diag([1 / np.sqrt(v) if v > 1e-10 else 0.0 for v in values]) @ vectors.T
        u = xs[k].T @ adjust @ resid[k]
        meat += np.outer(u, u)
    return bread @ meat @ bread


def did(panel: pd.DataFrame, change: str = "change", weight: str | None = "weight", regions: bool = True, extra: str | None = None) -> dict:
    """Effect on the change, with CR2 errors by district."""
    y = panel[change].to_numpy(float)
    treated = (panel["arm"] == "intervention").to_numpy(float)
    columns = [np.ones(len(panel)), treated]
    if regions:
        columns += [(panel["region"] == r).to_numpy(float) for r in sorted(panel["region"].unique())[1:]]
    between = len(columns)
    if extra:
        columns.append(panel[extra].to_numpy(float))
    x = np.column_stack(columns)
    w = panel[weight].to_numpy(float) if weight else np.ones(len(panel))
    cluster = panel["district_code"].to_numpy()
    beta, resid, bread = wls(y, x, w)
    se = float(np.sqrt(cr2(x, w, resid, bread, cluster)[1, 1]))
    df = len(np.unique(cluster)) - between
    half = float(stats.t.ppf(0.975, df) * se)
    p = float(2 * stats.t.sf(abs(beta[1] / se), df))
    return {"estimate": float(beta[1]), "se": se, "ci_low": float(beta[1]) - half, "ci_high": float(beta[1]) + half,
            "p_value": p, "df": df, "n": len(panel), "clusters": len(np.unique(cluster))}


def wild_bootstrap_p(panel: pd.DataFrame, draws: int = 4999, seed: int = 11) -> float:
    """Wild cluster bootstrap p-value for no effect: Rademacher weights, the null imposed."""
    rng = np.random.default_rng(seed)
    y, w = panel["change"].to_numpy(float), panel["weight"].to_numpy(float)
    treated = (panel["arm"] == "intervention").to_numpy(float)
    null = np.column_stack([np.ones(len(panel))] + [(panel["region"] == r).to_numpy(float) for r in sorted(panel["region"].unique())[1:]])
    full = np.column_stack([null[:, 0], treated, null[:, 1:]])
    codes, cluster = np.unique(panel["district_code"], return_inverse=True)
    root = np.sqrt(w)[:, None]
    xs = full * root
    bread = np.linalg.inv(xs.T @ xs)
    project = bread @ xs.T
    # The CR2 matrices do not depend on y, so work them out once.
    pieces = []
    for g in range(len(codes)):
        k = cluster == g
        values, vectors = np.linalg.eigh(np.eye(k.sum()) - xs[k] @ bread @ xs[k].T)
        adjust = vectors @ np.diag([1 / np.sqrt(v) if v > 1e-10 else 0.0 for v in values]) @ vectors.T
        pieces.append((k, (bread @ xs[k].T @ adjust)[1]))

    def t_value(ys: np.ndarray) -> float:
        beta = project @ ys
        resid = ys - xs @ beta
        return beta[1] / np.sqrt(sum((row @ resid[k]) ** 2 for k, row in pieces))

    ys = y * root[:, 0]
    observed = abs(t_value(ys))
    beta0, resid0, _ = wls(y, null, w)
    fitted0 = null @ beta0 * root[:, 0]
    signs = rng.choice([-1.0, 1.0], size=(draws, len(codes)))
    extreme = sum(abs(t_value(fitted0 + resid0 * s[cluster])) >= observed - 1e-12 for s in signs)
    return (1 + extreme) / (1 + draws)


def holm(p: list[float]) -> list[float]:
    order = np.argsort(p)
    out, running = [0.0] * len(p), 0.0
    for rank, k in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[k]))
        out[k] = running
    return out


def panel_table(table: pd.DataFrame, column: str) -> pd.DataFrame:
    """Facilities with data in both rounds, their change, and the weight from the plan."""
    keep = ["facility_id", "arm", "region", "district_code", "facility_type", "stratum", "stratum_frame_n"]
    base = table[table["survey_round"] == "baseline"][[*keep, column, "flagged"]]
    end = table[table["survey_round"] == "endline"][["facility_id", column, "flagged"]]
    p = base.merge(end, on="facility_id", suffixes=("_0", "_1"))
    p["change"] = p[f"{column}_1"] - p[f"{column}_0"]
    p["weight"] = p["stratum_frame_n"] / p.groupby("stratum")["facility_id"].transform("size")
    p["flagged"] = p["flagged_0"] | p["flagged_1"]
    return p


def pre_trends(history: pd.DataFrame, reference_year: int = 2025) -> tuple[pd.DataFrame, dict]:
    """Event study on the routine assessments before the programme, and the trend difference per year."""
    d = history.sort_values(["facility_id", "assessment_year"]).copy()
    treated = (d["arm"] == "intervention").to_numpy(float)
    years = sorted(d["assessment_year"].unique())
    others = [y for y in years if y != reference_year]
    cluster = d["district_code"].to_numpy()
    weight = d["design_weight"].to_numpy(float)

    def fit(columns: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        x = np.column_stack(columns)
        y = d["readiness_index"].to_numpy(float)
        # Facility effects come out by demeaning. The panel is balanced and weights are fixed per facility.
        means = pd.DataFrame(np.column_stack([y, x])).groupby(d["facility_id"].to_numpy()).transform("mean").to_numpy()
        y, x = y - means[:, 0], x - means[:, 1:]
        beta, resid, bread = wls(y, x, weight)
        return beta, cr2(x, weight, resid, bread, cluster)

    year_dummies = [(d["assessment_year"] == y).to_numpy(float) for y in others]
    beta, cov = fit([*year_dummies, *[treated * z for z in year_dummies]])
    k, groups = len(others), len(np.unique(cluster))
    df = groups - 2
    gamma, block = beta[k:], cov[k:, k:]
    f_value = float(gamma @ np.linalg.inv(block) @ gamma / k)
    joint_p = float(stats.f.sf(f_value, k, df))
    rows = [{"assessment_year": y, "difference": float(g), "se": float(np.sqrt(v)),
             "ci_low": float(g - stats.t.ppf(0.975, df) * np.sqrt(v)), "ci_high": float(g + stats.t.ppf(0.975, df) * np.sqrt(v))}
            for y, g, v in zip(others, gamma, np.diag(block), strict=True)]
    rows.append({"assessment_year": reference_year, "difference": 0.0, "se": 0.0, "ci_low": 0.0, "ci_high": 0.0})
    slope, slope_cov = fit([*year_dummies, treated * (d["assessment_year"].to_numpy(float) - reference_year)])
    s, s_se = float(slope[-1]), float(np.sqrt(slope_cov[-1, -1]))
    half = float(stats.t.ppf(0.95, df) * s_se)
    summary = {"joint_f": f_value, "joint_p": joint_p, "slope": s, "slope_low90": s - half, "slope_high90": s + half,
               "passes": bool(joint_p > 0.10 and s - half > -1.5 and s + half < 1.5)}
    return pd.DataFrame(rows).sort_values("assessment_year"), summary


def variance_shares(scores: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Exact split of the variance of the mean of the columns. The shares add up to 1."""
    w = weight / weight.sum()
    centred = scores - w @ scores
    index = centred.mean(axis=1)
    return (w * index) @ (centred / scores.shape[1]) / (w @ index**2)


def research(table: pd.DataFrame, draws: int = 2000, seed: int = 12) -> tuple[pd.DataFrame, dict]:
    end = table[table["survey_round"] == "endline"]
    scores, weight = end[[f"score_{d}" for d in DOMAINS]].to_numpy(float), end["weight"].to_numpy(float)
    codes, cluster = np.unique(end["district_code"], return_inverse=True)
    rows = [np.flatnonzero(cluster == g) for g in range(len(codes))]
    rng = np.random.default_rng(seed)
    point = variance_shares(scores, weight)
    boot = np.array([
        variance_shares(scores[k], weight[k]) for k in (np.concatenate([rows[g] for g in rng.integers(0, len(codes), len(codes))]) for _ in range(draws))
    ])
    low, high = np.percentile(boot, [2.5, 97.5], axis=0)
    out = pd.DataFrame({"domain": DOMAINS, "share": point, "ci_low": low, "ci_high": high}).sort_values("share", ascending=False)
    target = DOMAINS.index("diagnostics")
    rest = [k for k in range(len(DOMAINS)) if k != target]
    gap = boot[:, target] - boot[:, rest].max(axis=1)
    gap_low, gap_high = np.percentile(gap, [2.5, 97.5])
    return out, {"largest": out["domain"].iloc[0], "gap": float(point[target] - point[rest].max()),
                 "gap_low": float(gap_low), "gap_high": float(gap_high), "settled": bool(gap_low > 0)}


def balance(table: pd.DataFrame, staff: pd.DataFrame) -> pd.DataFrame:
    base = table[table["survey_round"] == "baseline"].merge(staff, on="instance_id", how="left")
    for t in ("hc2", "hc3", "hc4"):
        base[f"type_{t}"] = 100.0 * (base["facility_type"] == t)
    rows = []
    for column, label in {"readiness_index": "Readiness index", **{f"score_{d}": f"{d.capitalize()} score" for d in DOMAINS},
                          "type_hc2": "Health Centre II (%)", "type_hc3": "Health Centre III (%)", "type_hc4": "Health Centre IV (%)",
                          "staff_clean": "Staff posted"}.items():
        g = base.dropna(subset=[column]).groupby("arm")
        mean = g.apply(lambda x, c=column: np.average(x[c].astype(float), weights=x["weight"]), include_groups=False)
        sd = np.sqrt(g[column].var().mean())
        diff = mean["intervention"] - mean["comparison"]
        rows.append({"variable": label, "intervention": mean["intervention"], "comparison": mean["comparison"],
                     "difference": diff, "standardised_difference": diff / sd})
    return pd.DataFrame(rows)


def run() -> dict:
    with store.connect() as con:
        con.execute("create schema if not exists evaluation")
        table = analysis_table(con)
        if "endline" not in set(table["survey_round"]):
            raise SystemExit("The evaluation needs the endline round.")
        flagged = set(con.execute("select instance_id from quality.hfc_flags").df()["instance_id"])
        table["flagged"] = table["instance_id"].isin(flagged)
        table["is_ready"] = 100.0 * (table["readiness_index"] >= 70)
        tracers = set(con.execute("select item from reference.readiness_items where is_tracer").df()["item"])
        equipment = set(con.execute("select item from reference.readiness_items where domain = 'equipment'").df()["item"])
        have = lambda col, need: 100.0 * table[col].fillna("").map(lambda v: need <= set(str(v).split()))  # noqa: E731
        table["has_all_tracers"], table["has_all_equipment"] = have("medicines", tracers), have("equipment_functional", equipment)
        out_of_range = set(con.execute("select instance_id from quality.hfc_flags where check_name = 'out_of_range'").df()["instance_id"])
        staff = table.loc[~table["instance_id"].isin(out_of_range), ["instance_id", "staff_total"]].rename(columns={"staff_total": "staff_clean"})
        history = con.execute(
            "select h.*, s.arm, s.district_code, s.design_weight from reference.routine_assessments h join reference.facility_sample s using (facility_id)"
        ).df()

        truth = json.loads((TRUTH / "endline.json").read_text())["injected_effect"]
        true_value = {"OC1": truth["att_points"]} | truth["att_by_domain"]
        rows = []
        for code, (column, label) in OUTCOMES.items():
            rows.append({"analysis": "primary" if code == "OC1" else "secondary", "outcome": code, "label": label,
                         **did(panel_table(table, column)), "injected": true_value.get(code)})
        for row, p in zip(rows[1:], holm([r["p_value"] for r in rows[1:]]), strict=True):
            row["p_holm"] = p
        main = panel_table(table, "readiness_index")
        rows[0]["p_wild"] = wild_bootstrap_p(main)
        main["endline_index"], main["baseline_index"] = main["readiness_index_1"], main["readiness_index_0"]
        checks = {
            "Unweighted": did(main, weight=None),
            "Without region dummies": did(main, regions=False),
            "Without flagged records": did(main[~main["flagged"]].assign(
                weight=lambda d: d["stratum_frame_n"] / d.groupby("stratum")["facility_id"].transform("size"))),
            "ANCOVA": did(main, change="endline_index", extra="baseline_index"),
        }
        rows += [{"analysis": "sensitivity", "outcome": "OC1", "label": k, **v, "injected": truth["att_points"]} for k, v in checks.items()]
        effects = pd.DataFrame(rows)
        covered = (effects["ci_low"] <= effects["injected"]) & (effects["injected"] <= effects["ci_high"])
        effects["covers_injected"] = covered.astype(object).where(effects["injected"].notna(), None)

        study, trend = pre_trends(history)
        shares, answer = research(table)
        balanced = balance(table, staff)
        base = table[table["survey_round"] == "baseline"]
        lost = ~base["facility_id"].isin(main["facility_id"])
        attrition = (
            base.assign(status=np.where(lost, "lost", "kept")).groupby(["arm", "status"])
            .agg(facilities=("facility_id", "size"), baseline_index=("readiness_index", "mean")).reset_index()
        )
        summary = pd.DataFrame([{"name": f"trend_{k}", "value": str(v)} for k, v in trend.items()]
                               + [{"name": f"research_{k}", "value": str(v)} for k, v in answer.items()])
        for name, df in {"effects": effects, "event_study": study, "balance": balanced, "research": shares,
                         "attrition": attrition, "summary": summary}.items():
            con.register("incoming_df", df)
            con.execute(f"create or replace table evaluation.{name} as select * from incoming_df")
            con.unregister("incoming_df")
    return {"primary": rows[0], "pre_trends": trend, "research": answer, "arms": list(programme()["rounds"])}
