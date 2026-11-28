"""Part 4 results: tables + figures for the README and poster, from an official run (p4_from_agent.py).

Run after p4_from_agent.py (same --out-dir). Re-run whenever labels change: the figures update.
  python part4/src/p4_results.py --out-dir part4/out_10k

Writes <out-dir>/results/:
  density_by_firm_year.csv        AI sentences per 1,000 sentences of each 10-K (label-free, real now)
  mentions_vs_use.csv             mention score vs client-informed index (+ equal-weight, peer-relative) per firm-year
  sector_summary.csv              mean density, mention score and client-informed index per sector and year
  fig1_density_heatmap.png        AI sentences per 1,000 sentences, firms x fiscal years
  fig2_mention_score.png          mention score (Part 3 density formula on ALL AI sentences, 0-100), per firm
  fig3_mentions_vs_use.png        mention score vs client-informed index (..._PLACEHOLDER.png while labels are stand-in)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import split_sectors  # noqa: E402

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE = "#257de0", "#f47230"
RAMP = LinearSegmentedColormap.from_list("blue", ["#f4f8fe", "#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0f4a96", "#0e3d7e"])
NAMES = {"jpm": "JPMorgan", "bac": "Bank of America", "trow": "T. Rowe Price", "blk": "BlackRock",
         "voya": "Voya", "pfg": "Principal", "met": "MetLife", "schw": "Schwab"}


def _style(ax):
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def fig_density(dens: pd.DataFrame, path: Path):
    order = dens.mean(axis=1).sort_values(ascending=False).index
    d = dens.loc[order]
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=200)
    im = ax.imshow(d.values, cmap=RAMP, aspect="auto", vmin=0, vmax=max(10, np.nanmax(d.values)))
    for i in range(d.shape[0]):
        for j in range(d.shape[1]):
            v = d.values[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8,
                    color="#ffffff" if v > 4.5 else INK)
    ax.set_xticks(range(d.shape[1]), [f"FY{c}" for c in d.columns])
    ax.set_yticks(range(d.shape[0]), [NAMES.get(f, f) for f in d.index])
    ax.tick_params(colors=INK, labelsize=8.5, length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xticks(np.arange(-.5, d.shape[1]), minor=True)
    ax.set_yticks(np.arange(-.5, d.shape[0]), minor=True)
    ax.grid(which="minor", color="#ffffff", linewidth=2)
    ax.tick_params(which="minor", length=0)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=7, colors=INK2, length=0)
    cb.set_label("AI sentences per 1,000 sentences", fontsize=7.5, color=INK2)
    ax.set_title("AI disclosure in 10-Ks: AI sentences per 1,000 sentences", fontsize=10.5, color=INK, loc="left", pad=10)
    fig.text(0.01, 0.01, "Source: SEC EDGAR 10-K filings FY2021-FY2025; one passage per AI sentence (Part 1 extractor).",
             fontsize=6.5, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def small_multiples(df: pd.DataFrame, cols: list[tuple[str, str, str, str]], title: str, path: Path,
                    note: str, placeholder: bool = False, ylim=(-3, 105), ref=None, ylabel="Score (0-100)"):
    firms = df.groupby("firm_id")[cols[0][0]].max().sort_values(ascending=False).index.tolist()
    fig, axes = plt.subplots(2, 4, figsize=(10, 4.8), dpi=200, sharex=True, sharey=True)
    for ax, firm in zip(axes.flat, firms):
        g = df[df.firm_id == firm].sort_values("fiscal_year")
        _style(ax)
        if ref is not None:
            ax.axhline(ref, color=AXIS, linewidth=1, linestyle=(0, (2, 2)))
        for col, label, color, ls in cols:
            ax.plot(g.fiscal_year, g[col], color=color, linewidth=2, linestyle=ls, marker="o", markersize=3.5)
            last = g.dropna(subset=[col]).iloc[-1] if g[col].notna().any() else None  # noqa
            if last is not None and len(cols) == 1:
                ax.annotate(f"{last[col]:.0f}", (last.fiscal_year, last[col]), xytext=(4, 0),
                            textcoords="offset points", fontsize=7.5, color=INK, va="center")
        ax.set_title(NAMES.get(firm, firm), fontsize=9, color=INK, loc="left")
        ax.set_ylim(*ylim)
        ax.set_xticks([2021, 2023, 2025], ["FY21", "FY23", "FY25"])
    axes.flat[0].set_ylabel(ylabel, fontsize=7.5, color=INK2)
    axes.flat[4].set_ylabel(ylabel, fontsize=7.5, color=INK2)
    if len(cols) > 1:  # legend + direct labels in the first panel (identity never by colour alone)
        handles = [plt.Line2D([], [], color=c, linewidth=2, linestyle=ls) for _, _, c, ls in cols]
        fig.legend(handles, [l for _, l, _, _ in cols], loc="upper right", ncol=len(cols), fontsize=8, frameon=False)
        g = df[df.firm_id == firms[0]].sort_values("fiscal_year")
        for col, label, color, ls in cols:
            if g[col].notna().any():
                last = g.dropna(subset=[col]).iloc[-1]
                axes.flat[0].annotate(label.split()[0], (last.fiscal_year, last[col]), xytext=(-4, 6),
                                      textcoords="offset points", fontsize=7, color=INK, ha="right")
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.01, note, fontsize=6.5, color=INK2)
    if placeholder:
        fig.text(0.5, 0.5, "PLACEHOLDER - stand-in labels, not results", ha="center", va="center", rotation=18,
                 fontsize=28, color="#dc3c3d", alpha=0.35, weight="bold")
    fig.tight_layout(rect=(0, 0.03, 1, 0.93))
    fig.savefig(path)
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", default="part4/out_10k")
    a = ap.parse_args(argv)
    out = Path(a.out_dir)
    res = out / "results"
    res.mkdir(parents=True, exist_ok=True)
    placeholder = (out / "STAND_IN_LABELS_NOT_RESULTS.txt").exists()

    cx = pd.read_csv(out / "firm_quarter_index.csv")
    mv = pd.read_csv(out / "mentions_vs_use.csv")
    cx["ai_per_1000_sentences"] = 1000 * cx.all_ai_sentences / cx.total_sentences
    dens = cx.pivot(index="firm_id", columns="fiscal_year", values="ai_per_1000_sentences")
    dens.round(2).to_csv(res / "density_by_firm_year.csv")
    mv.round(2).to_csv(res / "mentions_vs_use.csv", index=False)

    rows = [{"sector": t, "firm_id": f} for f, tags in cx.drop_duplicates("firm_id").set_index("firm_id")["sector"].items()
            for t in split_sectors(tags)]
    sec = pd.DataFrame(rows).merge(cx.drop(columns="sector"), on="firm_id")
    summ = sec.groupby(["sector", "fiscal_year"]).agg(
        n_firms=("firm_id", "nunique"), mean_ai_per_1000_sentences=("ai_per_1000_sentences", "mean"),
        mean_mention_score=("mention_score_all_ai", "mean"),
        mean_client_informed_index=("client_informed_index", "mean")).round(2).reset_index()
    if placeholder:
        summ["mean_client_informed_index"] = np.nan  # never publish stand-in scores
    summ.to_csv(res / "sector_summary.csv", index=False)

    for old in list(res.glob("fig2_*.png")) + list(res.glob("fig3_mentions_vs_use*.png")):
        old.unlink()
    fig_density(dens, res / "fig1_density_heatmap.png")
    small_multiples(cx, [("mention_score_all_ai", "Mention score", BLUE, "-")],
                    "Mention score: how much each firm's 10-K talks about AI (0-100)",
                    res / "fig2_mention_score.png",
                    "Mention score = 100 x min(1, AI sentences per 1,000 sentences / 10), Part 3 density formula applied to all AI sentences.")
    name = "fig3_mentions_vs_use_PLACEHOLDER.png" if placeholder else "fig3_mentions_vs_use.png"
    small_multiples(mv, [("mention_score_all_ai", "Mention score", BLUE, "-"),
                         ("client_informed_index", "Client-informed AI index", ORANGE, (0, (4, 2)))],
                    "Mentions vs. real use: does more AI talk mean more AI in operation?",
                    res / name, "Client-informed index = .30 deployment + .25 specificity + .20 breadth + .15 investment + "
                                ".10 mention density (Part 3 rules), from the agent's verified labels.",
                    placeholder=placeholder)
    print(f"results -> {res} ({'PLACEHOLDER: stand-in labels' if placeholder else 'real labels'})")


if __name__ == "__main__":
    main()
