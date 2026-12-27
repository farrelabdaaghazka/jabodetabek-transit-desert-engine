from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
FIGURES_DIR = ROOT_DIR / "reports" / "figures"
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

SWEEP_CSV = PROCESSED_DIR / "mclp_pareto_sweep.csv"
STRESS_CSV = PROCESSED_DIR / "policy_bts_stress_test.csv"

PROFILE_ORDER = ["baseline_peak", "moderate_offpeak", "conservative_feeder"]
PROFILE_LABELS = {
    "baseline_peak": "Baseline Peak\n(Rp3.500)",
    "moderate_offpeak": "Moderate Off-Peak\n(Rp3.500)",
    "conservative_feeder": "Conservative Feeder\n(Rp3.500)",
}

# Palet selaras referensi visual: slate netral, navy utama, terakota kontras
NAVY = "#1B365D"
RUST = "#C25928"
SLATE_LIGHT = "#94A3B8"
SLATE_MID = "#64748B"
INK = "#0F172A"
GRID = "#E2E8F0"
SPINE = "#CBD5E1"

plt.rcParams.update(
    {
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.edgecolor": SPINE,
        "axes.linewidth": 0.8,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
    }
)


def _style_ax(ax, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, linestyle="-", linewidth=0.6, color=GRID, zorder=0)
    ax.set_axisbelow(True)


def plot_mclp_pareto(sweep_df: pd.DataFrame, out_path: Path) -> None:
    df = sweep_df.sort_values("p_hubs").reset_index(drop=True).copy()
    x = np.arange(len(df))
    x_labels = [f"p={int(p)}" for p in df["p_hubs"]]

    pop_k = df["covered_pop"] / 1_000.0
    pct = df["covered_pop_pct_of_desert"]
    marg_k = pop_k.diff().fillna(pop_k)
    has_cells = "covered_cells" in df.columns

    fig, (ax_cum, ax_marg) = plt.subplots(1, 2, figsize=(12.2, 4.9), dpi=300)
    fig.patch.set_facecolor("white")

    # Panel kiri: Bar chart cakupan kumulatif (satu sumbu Y)
    ax_cum.set_facecolor("white")
    colors_cum = [NAVY if int(p) == 15 else SLATE_LIGHT for p in df["p_hubs"]]
    bars_cum = ax_cum.bar(
        x, pop_k, width=0.58, color=colors_cum, edgecolor="none", zorder=3
    )

    for i, (bar, val, p_val) in enumerate(zip(bars_cum, pop_k, pct)):
        is_p15 = int(df.loc[i, "p_hubs"]) == 15
        cell_txt = f"\n{int(df.loc[i, 'covered_cells'])} sel" if has_cells else ""
        ax_cum.text(
            bar.get_x() + bar.get_width() / 2,
            val + max(pop_k) * 0.02,
            f"{val:.0f}k ({p_val:.1f}%){cell_txt}",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold" if is_p15 else "normal",
            color=NAVY if is_p15 else INK,
        )

    ax_cum.set_xticks(x)
    ax_cum.set_xticklabels(x_labels, fontsize=9.0)
    ax_cum.set_ylabel("Populasi Tercakup (ribu jiwa)", fontsize=9.5, fontweight="bold")
    ax_cum.set_ylim(0, max(pop_k) * 1.24)
    ax_cum.set_title(
        "Cakupan Kumulatif (dari 209 Sel Desert)",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    _style_ax(ax_cum, "y")

    # Panel kanan: Line + marker untuk marginal gain per +5 hub
    ax_marg.set_facecolor("white")
    ax_marg.plot(
        x, marg_k, color=RUST, marker="o", markersize=6.5, linewidth=2.2, zorder=3
    )

    p15_idx = df.index[df["p_hubs"] == 15].tolist()
    if p15_idx:
        idx15 = p15_idx[0]
        ax_marg.scatter(
            [x[idx15]],
            [marg_k.iloc[idx15]],
            s=190,
            facecolors="none",
            edgecolors=INK,
            linewidths=1.8,
            zorder=4,
            label="Baseline terpilih (p = 15)",
        )
        ax_marg.legend(
            loc="upper right",
            frameon=True,
            facecolor="white",
            edgecolor=GRID,
            fontsize=8.2,
        )

    for i, val in enumerate(marg_k):
        is_p15 = int(df.loc[i, "p_hubs"]) == 15
        prefix = "" if i == 0 else "+"
        ax_marg.annotate(
            f"{prefix}{val:.1f}k",
            xy=(x[i], val),
            xytext=(0, 11),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold" if is_p15 else "normal",
            color=RUST if is_p15 else INK,
        )

    ax_marg.set_xticks(x)
    ax_marg.set_xticklabels(x_labels, fontsize=9.0)
    ax_marg.set_ylabel(
        "Tambahan Populasi / +5 Hub (ribu jiwa)", fontsize=9.5, fontweight="bold"
    )
    ax_marg.set_ylim(0, max(marg_k) * 1.24)
    ax_marg.set_title(
        "Marginal Gain per +5 Hub (Diminishing Returns)",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    _style_ax(ax_marg, "y")

    fig.suptitle(
        "Optimasi Penempatan Feeder Hub (MCLP) — Residual Transit Desert Tangerang Selatan",
        fontsize=11.8,
        fontweight="bold",
        y=1.02,
        color=INK,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plot_bts_stress(stress_df: pd.DataFrame, out_path: Path) -> None:
    sub_paid = stress_df[
        (stress_df["p_hubs"] == 15)
        & (stress_df["fare_cap_rp"] == 3_500)
        & (stress_df["base_capture_pct"] == 5.0)
        & (stress_df["stress_profile"].isin(PROFILE_ORDER))
    ].copy()
    sub_paid["stress_profile"] = pd.Categorical(
        sub_paid["stress_profile"], categories=PROFILE_ORDER, ordered=True
    )
    sub_paid = sub_paid.sort_values("stress_profile").reset_index(drop=True)

    sub_free = stress_df[
        (stress_df["p_hubs"] == 15)
        & (stress_df["fare_cap_rp"] == 0)
        & (stress_df["base_capture_pct"] == 5.0)
        & (stress_df["stress_profile"] == "baseline_peak")
    ].copy()

    rows = []
    for _, r in sub_paid.iterrows():
        sub_pax = float(r["subsidy_per_boarding_rp"])
        fare_pax = float(r["fare_cap_rp"])
        rows.append(
            {
                "label": f"{PROFILE_LABELS[r['stress_profile']]}\n{int(r['fleet_units'])} unit",
                "short_label": f"{PROFILE_LABELS[r['stress_profile']].splitlines()[0]}\n({int(r['fleet_units'])} unit)",
                "fleet": int(r["fleet_units"]),
                "farebox": float(r["annual_farebox_bn_rp"]),
                "subsidy": float(r["annual_subsidy_bn_rp"]),
                "opex": float(r["annual_farebox_bn_rp"] + r["annual_subsidy_bn_rp"]),
                "fbr": float(r["farebox_recovery_pct"]),
                "fare_per_pax": fare_pax,
                "sub_per_pax": sub_pax,
                "total_per_pax": fare_pax + sub_pax,
            }
        )
    if not sub_free.empty:
        rf = sub_free.iloc[0]
        sub_pax = float(rf["subsidy_per_boarding_rp"])
        rows.append(
            {
                "label": f"Gratis (Peak-Only)\n{int(rf['fleet_units'])} unit",
                "short_label": f"Gratis (Peak-Only)\n({int(rf['fleet_units'])} unit)",
                "fleet": int(rf["fleet_units"]),
                "farebox": float(rf["annual_farebox_bn_rp"]),
                "subsidy": float(rf["annual_subsidy_bn_rp"]),
                "opex": float(rf["annual_farebox_bn_rp"] + rf["annual_subsidy_bn_rp"]),
                "fbr": float(rf["farebox_recovery_pct"]),
                "fare_per_pax": 0.0,
                "sub_per_pax": sub_pax,
                "total_per_pax": sub_pax,
            }
        )

    pdf = pd.DataFrame(rows)
    x = np.arange(len(pdf))

    fig, (ax_cost, ax_pax) = plt.subplots(1, 2, figsize=(13.6, 5.1), dpi=300)
    fig.patch.set_facecolor("white")

    # Panel kiri: Stacked bar OpEx tahunan = Farebox + Subsidi BTS
    ax_cost.set_facecolor("white")
    ax_cost.bar(
        x,
        pdf["farebox"],
        width=0.56,
        color=NAVY,
        label="Farebox (pendapatan tiket)",
        zorder=3,
    )
    ax_cost.bar(
        x,
        pdf["subsidy"],
        width=0.56,
        bottom=pdf["farebox"],
        color=RUST,
        label="Subsidi BTS (beban APBD)",
        zorder=3,
    )

    for i, r in pdf.iterrows():
        if r["farebox"] >= 14:
            ax_cost.text(
                i,
                r["farebox"] / 2,
                f"Rp{r['farebox']:.1f}M",
                ha="center",
                va="center",
                color="white",
                fontsize=8.0,
                fontweight="bold",
                zorder=4,
            )
        if r["subsidy"] >= 10:
            ax_cost.text(
                i,
                r["farebox"] + r["subsidy"] / 2,
                f"Sub\nRp{r['subsidy']:.1f}M",
                ha="center",
                va="center",
                color="white",
                fontsize=7.8,
                fontweight="bold",
                zorder=4,
            )
        ax_cost.text(
            i,
            r["opex"] + 1.8,
            f"OpEx {r['opex']:.1f}M",
            ha="center",
            va="bottom",
            color=INK,
            fontsize=8.1,
            fontweight="bold",
        )

    ax_cost.set_xticks(x)
    ax_cost.set_xticklabels(pdf["label"], fontsize=8.0)
    ax_cost.set_ylabel(
        "Miliar Rp / tahun (M = Miliar)", fontsize=9.5, fontweight="bold"
    )
    ax_cost.set_ylim(0, pdf["opex"].max() * 1.18)
    ax_cost.set_title(
        "Komposisi Biaya Tahunan: Farebox vs Subsidi BTS",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    ax_cost.legend(
        loc="upper left", frameon=True, facecolor="white", edgecolor=GRID, fontsize=8.1
    )
    _style_ax(ax_cost, "y")

    # Panel kanan: Stacked horizontal bar Biaya per Boarding (Tiket vs Subsidi)
    ax_pax.set_facecolor("white")
    y = np.arange(len(pdf))

    ax_pax.barh(
        y,
        pdf["fare_per_pax"],
        height=0.52,
        color=NAVY,
        label="Tiket penumpang",
        zorder=3,
    )
    ax_pax.barh(
        y,
        pdf["sub_per_pax"],
        left=pdf["fare_per_pax"],
        height=0.52,
        color=RUST,
        label="Subsidi BTS",
        zorder=3,
    )

    # Garis acuan tipis di tarif Rp3.500
    ax_pax.axvline(3_500, color=SLATE_LIGHT, linestyle="--", linewidth=1.0, zorder=2)

    max_total = pdf["total_per_pax"].max()
    for i, r in pdf.iterrows():
        if r["fare_per_pax"] >= 1_500:
            ax_pax.text(
                r["fare_per_pax"] / 2,
                i,
                f"Rp{r['fare_per_pax']:,.0f}",
                ha="center",
                va="center",
                color="white",
                fontsize=7.8,
                fontweight="bold",
                zorder=4,
            )
        if r["sub_per_pax"] >= 1_200:
            ax_pax.text(
                r["fare_per_pax"] + r["sub_per_pax"] / 2,
                i,
                f"Sub\nRp{r['sub_per_pax']:,.0f}",
                ha="center",
                va="center",
                color="white",
                fontsize=7.3,
                fontweight="bold",
                zorder=4,
            )
        ax_pax.text(
            r["total_per_pax"] + max_total * 0.025,
            i,
            f"Total Rp{r['total_per_pax']:,.0f}\n(FBR {r['fbr']:.1f}%)",
            ha="left",
            va="center",
            color=INK,
            fontsize=7.9,
            fontweight="bold" if i in (1, 2) else "normal",
        )

    ax_pax.set_yticks(y)
    ax_pax.set_yticklabels(pdf["short_label"], fontsize=8.3)
    ax_pax.invert_yaxis()
    ax_pax.set_xlabel("Biaya per Boarding (Rp)", fontsize=9.5, fontweight="bold")
    ax_pax.set_xlim(0, max_total * 1.40)
    ax_pax.set_title(
        "Biaya per Penumpang: Tiket vs Subsidi BTS",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    ax_pax.legend(
        loc="lower right", frameon=True, facecolor="white", edgecolor=GRID, fontsize=8.1
    )
    _style_ax(ax_pax, "x")

    fig.suptitle(
        "Stress-Test Fiskal BTS Feeder (p = 15 Hub, Capture Rate 5%, 330 Hari Ekuivalen)",
        fontsize=11.8,
        fontweight="bold",
        y=1.02,
        color=INK,
    )
    fig.tight_layout(w_pad=3.2)
    fig.savefig(out_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def main() -> None:
    sweep_df = pd.read_csv(SWEEP_CSV)
    stress_df = pd.read_csv(STRESS_CSV)

    pareto_out = FIGURES_DIR / "mclp_pareto_curve.png"
    bts_out = FIGURES_DIR / "bts_subsidy_stress_p15.png"

    plot_mclp_pareto(sweep_df, pareto_out)
    plot_bts_stress(stress_df, bts_out)

    print(f"Saved: {pareto_out}")
    print(f"Saved: {bts_out}")


if __name__ == "__main__":
    main()
