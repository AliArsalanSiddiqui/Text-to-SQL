"""Statistical analysis of results/results.csv.

    python -m evaluation.analyze

Produces tables in results/tables/*.csv and figures in images/*.png:
  * execution accuracy per configuration with 95% bootstrap CI (resampling QUESTIONS)
  * run-to-run variability (repeated runs)
  * accuracy by difficulty level
  * exact McNemar tests (paired, per question, majority vote across runs) + Holm correction
  * accuracy vs latency vs token usage
"""
from __future__ import annotations

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

from src import config  # noqa: E402
from src.pipeline import CONFIGS  # noqa: E402

ORDER = [c.name for c in CONFIGS]
LEVELS = ["easy", "medium", "hard", "special"]
TABLES = os.path.join(config.RESULTS_DIR, "tables")


def load(path: str | None = None, language: str | None = "roman_urdu") -> pd.DataFrame:
    df = pd.read_csv(path or os.path.join(config.RESULTS_DIR, "results.csv"))
    if "language" not in df:
        df["language"] = "roman_urdu"
    if language:
        df = df[df["language"] == language]
    df["config"] = pd.Categorical(df["config"], [c for c in ORDER if c in set(df["config"])], ordered=True)
    return df


def language_table(path: str | None = None) -> pd.DataFrame:
    """Accuracy per configuration for each language + paired exact McNemar (Roman Urdu vs English)."""
    allr = load(path, language=None)
    pq = (allr.groupby(["config", "language", "qid"], observed=True)["correct"].mean().rename("q_acc").reset_index())
    rows = []
    for cfg, g in pq.groupby("config", observed=True):
        w = g.pivot(index="qid", columns="language", values="q_acc").dropna()
        if {"roman_urdu", "english"} <= set(w.columns):
            b, c, p = mcnemar_exact((w["roman_urdu"] >= .5).values, (w["english"] >= .5).values)
            rows.append(dict(config=cfg, roman_urdu=w["roman_urdu"].mean(), english=w["english"].mean(),
                             ru_only_right=b, en_only_right=c, p_value=p))
    return pd.DataFrame(rows)


def per_question(df: pd.DataFrame) -> pd.DataFrame:
    """Mean correctness over repeated runs for each (config, question)."""
    return (df.groupby(["config", "qid", "level"], observed=True)["correct"].mean()
              .rename("q_acc").reset_index())


def bootstrap_ci(values, n_boot: int = 10_000, seed: int = 42, alpha: float = 0.05):
    v = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(v), size=(n_boot, len(v)))
    means = v[idx].mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def mcnemar_exact(a_correct: np.ndarray, b_correct: np.ndarray):
    """Exact McNemar test. b = A right & B wrong, c = A wrong & B right."""
    b = int(np.sum(a_correct & ~b_correct))
    c = int(np.sum(~a_correct & b_correct))
    n = b + c
    p = 1.0 if n == 0 else float(stats.binomtest(min(b, c), n, 0.5).pvalue)
    return b, c, p


def holm(pvals):
    order = np.argsort(pvals)
    m, adj, running = len(pvals), np.zeros(len(pvals)), 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvals[i])
        adj[i] = min(1.0, running)
    return adj


def ablation_table(df, pq):
    rows = []
    for cfg, g in pq.groupby("config", observed=True):
        lo, hi = bootstrap_ci(g["q_acc"])
        run_acc = df[df["config"] == cfg].groupby("run")["correct"].mean()
        rows.append(dict(config=cfg, n_questions=len(g), n_runs=df[df["config"] == cfg]["run"].nunique(),
                         accuracy=g["q_acc"].mean(), ci_low=lo, ci_high=hi,
                         run_sd=run_acc.std(ddof=1) if len(run_acc) > 1 else np.nan,
                         run_min=run_acc.min(), run_max=run_acc.max()))
    return pd.DataFrame(rows)


def level_table(pq):
    t = pq.pivot_table(index="config", columns="level", values="q_acc", aggfunc="mean", observed=True)
    return t[[l for l in LEVELS if l in t.columns]].reset_index()


def mcnemar_table(pq):
    wide = pq.pivot(index="qid", columns="config", values="q_acc") >= 0.5   # majority vote
    cfgs = [c for c in ORDER if c in wide.columns]
    rows = []
    for a, b in zip(cfgs, cfgs[1:]):
        bb, cc, p = mcnemar_exact(wide[a].values, wide[b].values)
        rows.append(dict(comparison=f"{a} -> {b}", kind="consecutive", a_only_right=bb, b_only_right=cc, p_value=p))
    cons = [r for r in rows]
    adj = holm([r["p_value"] for r in cons]) if cons else []
    for r, ap in zip(cons, adj):
        r["p_holm"] = ap
    for b in cfgs[1:]:
        bb, cc, p = mcnemar_exact(wide[cfgs[0]].values, wide[b].values)
        rows.append(dict(comparison=f"{cfgs[0]} -> {b}", kind="vs_baseline", a_only_right=bb, b_only_right=cc, p_value=p, p_holm=np.nan))
    out = pd.DataFrame(rows)
    out["significant_0.05"] = np.where(out["p_holm"].notna(), out["p_holm"] < 0.05, out["p_value"] < 0.05)
    return out


def efficiency_table(df):
    g = df.groupby("config", observed=True)
    return pd.DataFrame({
        "mean_latency_s": g["latency_s"].mean(),
        "p95_latency_s": g["latency_s"].quantile(0.95),
        "mean_total_tokens": g["total_tokens"].mean(),
        "mean_prompt_tokens": g["prompt_tokens"].mean(),
        "mean_completion_tokens": g["completion_tokens"].mean(),
        "mean_retries": g["retries"].mean(),
        "sql_error_rate": g["status"].apply(lambda s: (s == "error").mean()),
        "blocked_rate": g["status"].apply(lambda s: (s == "blocked").mean()),
        "abstain_rate": g["status"].apply(lambda s: (s == "unanswerable").mean()),
    }).reset_index()


def make_figures(abl, lvl, eff):
    os.makedirs(config.IMAGES_DIR, exist_ok=True)
    x = np.arange(len(abl))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(x, abl["accuracy"] * 100, yerr=[(abl["accuracy"] - abl["ci_low"]) * 100, (abl["ci_high"] - abl["accuracy"]) * 100],
           capsize=4, color="#3b6ea5")
    ax.set_xticks(x, [c.split("_", 1)[1] for c in abl["config"]], rotation=20)
    ax.set_ylabel("Execution accuracy (%)"); ax.set_ylim(0, 100)
    ax.set_title("Ablation: accuracy per configuration (95% bootstrap CI)")
    fig.tight_layout(); fig.savefig(os.path.join(config.IMAGES_DIR, "ablation_accuracy.png"), dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    lv = lvl.set_index("config")
    lv.plot(kind="bar", ax=ax, rot=20)
    ax.set_ylabel("Accuracy"); ax.set_ylim(0, 1.05); ax.set_title("Accuracy by difficulty level")
    ax.set_xticklabels([c.split("_", 1)[1] for c in lv.index])
    fig.tight_layout(); fig.savefig(os.path.join(config.IMAGES_DIR, "accuracy_by_level.png"), dpi=150); plt.close(fig)

    m = abl.merge(eff, on="config")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    for ax, col, lab in [(axes[0], "mean_latency_s", "Mean latency per question (s)"),
                         (axes[1], "mean_total_tokens", "Mean tokens per question")]:
        ax.scatter(m[col], m["accuracy"] * 100, s=60, color="#c0504d")
        for _, r in m.iterrows():
            ax.annotate(r["config"].split("_")[0], (r[col], r["accuracy"] * 100), xytext=(5, 4), textcoords="offset points")
        ax.set_xlabel(lab); ax.set_ylabel("Accuracy (%)"); ax.grid(alpha=.3)
    fig.suptitle("Accuracy vs cost trade-off"); fig.tight_layout()
    fig.savefig(os.path.join(config.IMAGES_DIR, "accuracy_vs_cost.png"), dpi=150); plt.close(fig)


def main(path: str | None = None, language: str = "roman_urdu"):
    df = load(path, language)
    pq = per_question(df)
    abl, lvl, mc, eff = ablation_table(df, pq), level_table(pq), mcnemar_table(pq), efficiency_table(df)
    os.makedirs(TABLES, exist_ok=True)
    for name, t in [("ablation", abl), ("by_level", lvl), ("mcnemar", mc), ("efficiency", eff)]:
        t.to_csv(os.path.join(TABLES, f"{name}.csv"), index=False)
    make_figures(abl, lvl, eff)
    lang = language_table(path)
    if len(lang):
        lang.to_csv(os.path.join(TABLES, "language_comparison.csv"), index=False)
        print("\n== Roman Urdu vs English =="); print(lang.round(3).to_string(index=False))
    pd.set_option("display.width", 200); pd.set_option("display.max_columns", 20)
    print("\n== Ablation (accuracy with 95% CI) =="); print(abl.round(3).to_string(index=False))
    print("\n== By level =="); print(lvl.round(3).to_string(index=False))
    print("\n== McNemar exact tests =="); print(mc.round(4).to_string(index=False))
    print("\n== Efficiency =="); print(eff.round(3).to_string(index=False))
    print(f"\nTables -> {TABLES}\nFigures -> {config.IMAGES_DIR}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--language", default="roman_urdu", choices=["roman_urdu", "english"])
    main(language=ap.parse_args().language)
