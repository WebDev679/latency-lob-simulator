"""
Enhanced data visualization for Limit Order Book latency CSV.

- Preserves original logic/semantics for existing charts.
- Adds new charts (ECDF, box/violin, hexbin, correlation, running median, latency-per-trade).
- Applies a distinctly different global style.
- Fixes Matplotlib warning: "FixedFormatter should only be used together with FixedLocator"
  by setting ticks and labels together via set_xticks(..., labels=...).

CSV schema (no header in file; columns assigned programmatically):
  0: Order Type (str)
  1: Times (float, ns)
  2: Executed Orders (int)
  3: AVL Tree Balances (int)
"""

import os
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib import ticker
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

# ---------------------------
# Global style (completely different look)
# ---------------------------
plt.style.use('dark_background')
plt.rcParams.update({
    "figure.figsize": (10, 6),
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.facecolor": "#111111",
    "axes.edgecolor": "#BBBBBB",
    "axes.linewidth": 1.0,
    "axes.titlesize": 14,
    "axes.titleweight": "bold",
    "axes.labelsize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "font.family": "DejaVu Sans",
    "legend.frameon": False,
    "savefig.dpi": 140,
})

FIGDIR = "../figures_v2"

def _ensure_figdir():
    os.makedirs(FIGDIR, exist_ok=True)

def _read_csv(csv_filename: str) -> pd.DataFrame:
    # Keep the original contract: header=None with explicit names.
    df = pd.read_csv(csv_filename, header=None,
                     names=['Order Type', 'Times', 'Executed Orders', 'AVL Tree Balances'])
    # Basic hygiene
    df = df.dropna(subset=['Order Type', 'Times'])
    df['Times'] = pd.to_numeric(df['Times'], errors='coerce')
    df['Executed Orders'] = pd.to_numeric(df['Executed Orders'], errors='coerce').fillna(0).astype(int)
    df['AVL Tree Balances'] = pd.to_numeric(df['AVL Tree Balances'], errors='coerce').fillna(0).astype(int)
    df = df.dropna(subset=['Times'])
    return df

# ---------------------------
# Helpers
# ---------------------------
def _percentile(a, q):
    return np.percentile(a, q) if len(a) else np.nan

def _annotate_top_right(ax, text):
    ax.text(0.99, 0.98, text, transform=ax.transAxes, ha="right", va="top", fontsize=10, alpha=0.9)

# ---------------------------
# Existing visuals (same logic / semantics, new styling)
# ---------------------------

def plot_order_type_pie(df: pd.DataFrame):
    _ensure_figdir()
    counts = df['Order Type'].value_counts().sort_values(ascending=False)
    if counts.empty:
        return
    fig, ax = plt.subplots()
    ax.pie(counts.values, startangle=90)
    ax.set_title("Orders by Type (Count)")
    ax.legend([f"{k} ({v})" for k, v in counts.items()],
              loc="center left", bbox_to_anchor=(1, 0.5), fontsize=9)
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/order_types_pie.png")
    plt.close(fig)

def plot_latency_histogram(df: pd.DataFrame):
    _ensure_figdir()
    times = df['Times'].values
    if len(times) == 0:
        return
    avg = float(np.mean(times))
    # Preserve original <= 4000 ns filter and bins=40
    filtered = times[times <= 4000]
    fig, ax = plt.subplots()
    ax.hist(filtered, bins=40)
    title_suffix = f"mean={avg:.1f}ns"
    try:
        orders_per_s = 1e9 / avg if avg > 0 else float('nan')
        title_suffix += f" ({orders_per_s:,.0f} orders/s)"
    except Exception:
        pass
    ax.set_title(f"Orders by Latency Histogram - {title_suffix}")
    ax.set_xlabel("Latency (ns)")
    ax.set_ylabel("Number of Orders")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_histogram.png")
    plt.close(fig)

def plot_mean_latency_nontrading(df: pd.DataFrame):
    _ensure_figdir()
    excluded = {"Market", "AddMarketLimit"}
    d2 = df[~df['Order Type'].isin(excluded)]
    if d2.empty:
        return
    grouped = d2.groupby('Order Type')['Times']
    means = grouped.mean().sort_values(ascending=False)
    p15 = grouped.quantile(0.15).reindex(means.index)
    p85 = grouped.quantile(0.85).reindex(means.index)

    fig, ax = plt.subplots()
    # --- FIX: use numeric positions, and set ticks with labels to avoid FixedFormatter warning ---
    x = np.arange(len(means))
    y = means.values
    yerr_low = (means - p15).values
    yerr_high = (p85 - means).values
    ax.bar(x, y, yerr=[yerr_low, yerr_high], capsize=3)
    ax.set_xticks(x, labels=means.index)
    ax.tick_params(axis='x', labelrotation=45)
    ax.set_title("Mean Latency by Non-Trading Order Type (15th/85th percentile bars)")
    ax.set_ylabel("Latency (ns)")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/mean_latency_nontrading.png")
    plt.close(fig)

def plot_latency_vs_trades(df: pd.DataFrame):
    _ensure_figdir()
    if df.empty:
        return
    fig, ax = plt.subplots()
    ax.scatter(df['Executed Orders'].values, df['Times'].values, s=8, alpha=0.6)
    ax.set_xlabel("Number of Trades Executed (per order)")
    ax.set_ylabel("Latency (ns)")
    ax.set_title("Latency vs Number of Trades Executed")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_vs_trades.png")
    plt.close(fig)

def plot_latency_vs_avl(df: pd.DataFrame):
    _ensure_figdir()
    if df.empty:
        return
    fig, ax = plt.subplots()
    ax.scatter(df['AVL Tree Balances'].values, df['Times'].values, s=8, alpha=0.6)
    ax.set_xlabel("AVL Tree Balances (rotations during op)")
    ax.set_ylabel("Latency (ns)")
    ax.set_title("Latency vs AVL Tree Balances")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_vs_avl.png")
    plt.close(fig)

def plot_latency_3d_by_bins(df: pd.DataFrame):
    _ensure_figdir()
    if df.empty:
        return
    # Mean latency across (Executed Orders, AVL Balances)
    trades = df['Executed Orders'].values
    avl    = df['AVL Tree Balances'].values
    lat    = df['Times'].values

    grid = {}
    for t, a, l in zip(trades, avl, lat):
        grid.setdefault((int(max(t, 0))), {}).setdefault(int(max(a, 0)), []).append(l)

    xs, ys, zs = [], [], []
    for t in sorted(grid.keys()):
        for a in sorted(grid[t].keys()):
            xs.append(t); ys.append(a); zs.append(float(np.mean(grid[t][a])))

    if not xs:
        return

    dx = np.ones_like(xs, dtype=float) * 0.8
    dy = np.ones_like(ys, dtype=float) * 0.8
    dz = np.array(zs, dtype=float)

    fig = plt.figure(figsize=(12, 6))
    ax = fig.add_subplot(111, projection="3d")
    ax.bar3d(xs, ys, np.zeros_like(dz), dx, dy, dz, shade=True)
    ax.set_xlabel("Trades per Order")
    ax.set_ylabel("AVL Balances")
    ax.set_zlabel("Mean Latency (ns)")
    ax.set_title("Latency by Number of Trades and AVL Tree Balances (3D)")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_trades_avl_3d.png")
    plt.close(fig)

# ---------------------------
# New, additional visuals
# ---------------------------

def plot_latency_ecdf(df: pd.DataFrame):
    _ensure_figdir()
    x = np.sort(df['Times'].values)
    if len(x) == 0:
        return
    y = np.arange(1, len(x)+1) / len(x)
    fig, ax = plt.subplots()
    ax.step(x, y, where="post")
    ax.set_xlabel("Latency (ns)")
    ax.set_ylabel("ECDF")
    ax.set_title("Empirical Cumulative Distribution of Latency")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_ecdf.png")
    plt.close(fig)

def plot_latency_box_violin_by_type(df: pd.DataFrame):
    _ensure_figdir()
    excluded = {"Market", "AddMarketLimit"}
    d2 = df[~df['Order Type'].isin(excluded)]
    if d2.empty:
        return
    grouped = list(d2.groupby('Order Type'))
    labels = [name for name, _ in grouped]
    groups = [g['Times'].values for _, g in grouped]

    # Box plot
    fig1, ax1 = plt.subplots(figsize=(12, 6))
    ax1.boxplot(groups, showmeans=True, meanline=True)
    # --- FIX: set ticks with labels (positions are 1..N for boxplot) ---
    ax1.set_xticks(np.arange(1, len(labels)+1), labels=labels)
    ax1.tick_params(axis='x', labelrotation=45)
    ax1.set_ylabel("Latency (ns)")
    ax1.set_title("Latency by Order Type — Box Plot")
    fig1.tight_layout()
    fig1.savefig(f"{FIGDIR}/latency_by_type_box.png")
    plt.close(fig1)

    # Violin plot
    fig2, ax2 = plt.subplots(figsize=(12, 6))
    ax2.violinplot(groups, showmeans=True, showextrema=False, showmedians=True)
    ax2.set_xticks(np.arange(1, len(labels)+1), labels=labels)
    ax2.tick_params(axis='x', labelrotation=45)
    ax2.set_ylabel("Latency (ns)")
    ax2.set_title("Latency by Order Type — Violin Plot")
    fig2.tight_layout()
    fig2.savefig(f"{FIGDIR}/latency_by_type_violin.png")
    plt.close(fig2)

def plot_latency_vs_trades_hexbin(df: pd.DataFrame):
    _ensure_figdir()
    x = df['Executed Orders'].values
    y = df['Times'].values
    if len(x) == 0:
        return
    fig, ax = plt.subplots()
    hb = ax.hexbin(x, y, gridsize=30, bins='log')
    ax.set_xlabel("Trades per Order")
    ax.set_ylabel("Latency (ns)")
    ax.set_title("Latency vs Trades — Hexbin (log density)")
    cb = fig.colorbar(hb, ax=ax)
    cb.set_label("log10(N)")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_vs_trades_hexbin.png")
    plt.close(fig)

def plot_numeric_correlation(df: pd.DataFrame):
    _ensure_figdir()
    num = df[['Times', 'Executed Orders', 'AVL Tree Balances']].copy()
    if num.empty:
        return
    corr = num.corr(numeric_only=True)
    fig, ax = plt.subplots()
    im = ax.imshow(corr, vmin=-1, vmax=1, origin="upper")
    ax.set_xticks(range(corr.shape[1])); ax.set_xticklabels(corr.columns, rotation=30, ha="right")
    ax.set_yticks(range(corr.shape[0])); ax.set_yticklabels(corr.index)
    ax.set_title("Correlation Heatmap (Numeric Fields)")
    cb = fig.colorbar(im, ax=ax)
    cb.set_label("Correlation")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/correlation_heatmap.png")
    plt.close(fig)

def plot_running_median(df: pd.DataFrame, window: int = 5000):
    _ensure_figdir()
    times = df['Times'].reset_index(drop=True).astype(float)
    if len(times) == 0:
        return
    window = max(5, int(window))
    med = times.rolling(window=window, min_periods=max(1, window//10)).median()
    fig, ax = plt.subplots()
    ax.plot(times.index, med.values, linewidth=1.8)
    ax.set_xlabel("Order index")
    ax.set_ylabel("Latency (ns) — running median")
    ax.set_title(f"Running Median of Latency (window={window})")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_running_median.png")
    plt.close(fig)

def plot_latency_per_trade(df: pd.DataFrame):
    _ensure_figdir()
    m = df['Executed Orders'] > 0
    if not m.any():
        return
    x = df.loc[m, 'Executed Orders'].astype(float)
    y = (df.loc[m, 'Times'] / x).astype(float)
    fig, ax = plt.subplots()
    ax.scatter(x.values, y.values, s=8, alpha=0.6)
    ax.set_xlabel("Trades per Order")
    ax.set_ylabel("Latency per Trade (ns)")
    ax.set_title("Latency Per Trade vs Trades per Order")
    fig.tight_layout()
    fig.savefig(f"{FIGDIR}/latency_per_trade.png")
    plt.close(fig)

# ---------------------------
# Public API
# ---------------------------
def create_bar_chart_from_csv(csv_filename: str):
    """
    Preserve the original function name so existing scripts can call it.
    We keep the same core logic/semantics of the original visuals and add more charts.
    """
    df = _read_csv(csv_filename)

    # === Existing visuals (same semantics, new style) ===
    plot_order_type_pie(df)
    plot_latency_histogram(df)
    plot_mean_latency_nontrading(df)
    plot_latency_vs_trades(df)
    plot_latency_vs_avl(df)
    plot_latency_3d_by_bins(df)

    # === New visuals ===
    plot_latency_ecdf(df)
    plot_latency_box_violin_by_type(df)
    plot_latency_vs_trades_hexbin(df)
    plot_numeric_correlation(df)
    plot_running_median(df, window=10000 if len(df) > 20000 else 2000)
    plot_latency_per_trade(df)

if __name__ == "__main__":
    # Default path used by the original script
    csv_filename = "../order_processing_times.csv"
    create_bar_chart_from_csv(csv_filename)
