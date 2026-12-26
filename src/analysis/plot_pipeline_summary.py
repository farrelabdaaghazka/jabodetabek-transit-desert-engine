from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
FIGURES_DIR = ROOT_DIR / "reports" / "figures"
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

SWEEP_CSV = PROCESSED_DIR / "mclp_pareto_sweep.csv"
STRESS_CSV = PROCESSED_DIR / "policy_bts_stress_test.csv"

PROFILE_ORDER = ["baseline_peak", "moderate_offpeak", "conservative_feeder"]
PROFILE_NAMES = {
    "baseline_peak": "Baseline Peak",
    "moderate_offpeak": "Moderate Off-Peak",
    "conservative_feeder": "Conservative Feeder",
}


def plot_mclp_pareto(sweep_df: pd.DataFrame, out_path: Path) -> None:
    df = sweep_df.sort_values("p_hubs").reset_index(drop=True)
    x = df["p_hubs"].astype(str)
    pop_k = df["covered_pop"] / 1_000.0
    pct = df["covered_pop_pct_of_desert"]

    fig, ax1 = plt.subplots(figsize=(8.8, 4.9), dpi=220)
    fig.patch.set_facecolor("white")

    colors = ["#64748B" if int(p) != 15 else "#0F766E" for p in df["p_hubs"]]
    bars = ax1.bar(x, pop_k, width=0.55, color=colors, label="Populasi tercakup (ribu)")
    ax1.set_xlabel("Jumlah zona hub prioritas (p)")
    ax1.set_ylabel("Populasi desert tercakup (ribu jiwa)")
    ax1.set_ylim(0, max(pop_k) * 1.28)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)

    for idx, (bar, val, p_val) in enumerate(zip(bars, pop_k, pct)):
        p_num = int(df.loc[idx, "p_hubs"])
        if p_num == 15:
            label = f"{val:.0f}k ({p_val:.1f}%)"
            weight = "bold"
            color = "#0F766E"
            y_offset = 18
        else:
            label = f"{val:.0f}k"
            weight = "normal"
            color = "#0F172A"
            y_offset = 8

        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val + y_offset,
            label,
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight=weight,
            color=color,
        )

    ax2 = ax1.twinx()
    ax2.plot(
        x, pct, color="#D97706", marker="o", linewidth=2.0, label="% desert tercakup"
    )
    ax2.set_ylabel("% populasi desert tercakup")
    ax2.set_ylim(0, max(pct) * 1.35)
    ax2.spines["top"].set_visible(False)

    p15_idx = df.index[df["p_hubs"] == 15].tolist()
    if p15_idx:
        ax1.axvline(
            x=p15_idx[0], color="#0F766E", linestyle=":", linewidth=1.1, alpha=0.65
        )

    ax1.set_title(
        "Kurva Pareto MCLP — Residual Transit Desert Tangsel (209 sel)", pad=28
    )
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(
        h1 + h2,
        l1 + l2,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.12),
        ncol=2,
        frameon=False,
    )

    fig.tight_layout()
    fig.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plot_bts_stress(stress_df: pd.DataFrame, out_path: Path) -> None:
    sub = stress_df[
        (stress_df["p_hubs"] == 15)
        & (stress_df["fare_cap_rp"] == 3_500)
        & (stress_df["base_capture_pct"] == 5.0)
        & (stress_df["stress_profile"].isin(PROFILE_ORDER))
    ].copy()

    sub["stress_profile"] = pd.Categorical(
        sub["stress_profile"], categories=PROFILE_ORDER, ordered=True
    )
    sub = sub.sort_values("stress_profile").reset_index(drop=True)

    x = list(range(len(sub)))
    labels = [
        f"{PROFILE_NAMES[p]}\n({int(u)} unit)"
        for p, u in zip(sub["stress_profile"], sub["fleet_units"])
    ]
    farebox = sub["annual_farebox_bn_rp"].to_numpy()
    subsidy = sub["annual_subsidy_bn_rp"].to_numpy()
    opex = farebox + subsidy
    fbr = sub["farebox_recovery_pct"].to_numpy()

    fig, (ax_left, ax_right) = plt.subplots(1, 2, figsize=(10.6, 4.7), dpi=220)
    fig.patch.set_facecolor("white")

    ax_left.bar(x, farebox, width=0.52, color="#2563EB", label="Farebox")
    ax_left.bar(
        x, subsidy, width=0.52, bottom=farebox, color="#F97316", label="Subsidi BTS"
    )
    for i, tot in enumerate(opex):
        ax_left.text(
            i,
            tot + 1.8,
            f"Rp{tot:.1f} Miliar",
            ha="center",
            va="bottom",
            fontsize=8.2,
            color="#0F172A",
        )

    ax_left.set_xticks(x)
    ax_left.set_xticklabels(labels, fontsize=8.5)
    ax_left.set_ylabel("Miliar Rp / tahun")
    ax_left.set_ylim(0, max(opex) * 1.18)
    ax_left.grid(axis="y", linestyle="--", alpha=0.35)
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)
    ax_left.set_title("OpEx vs Farebox & Subsidi (p=15, Rp3.500)")
    ax_left.legend(loc="upper left", fontsize=8.5, frameon=True)

    ax_right.plot(x, fbr, color="#0D9488", marker="s", linewidth=2.2)
    for i, val in enumerate(fbr):
        ax_right.text(i, val + 3.0, f"{val:.1f}%", ha="center", fontsize=9)

    ax_right.set_xticks(x)
    ax_right.set_xticklabels(labels, fontsize=8.5)
    ax_right.set_ylabel("Farebox recovery (%)")
    ax_right.set_ylim(0, 118)
    ax_right.grid(axis="y", linestyle="--", alpha=0.35)
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_visible(False)
    ax_right.set_title("Sensitivitas Farebox Recovery")

    fig.tight_layout()
    fig.savefig(out_path, dpi=220, bbox_inches="tight", facecolor="white")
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
