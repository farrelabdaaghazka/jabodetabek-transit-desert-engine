from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
SWEEP_CSV = PROCESSED_DIR / "mclp_pareto_sweep.csv"
OUTPUT_CSV = PROCESSED_DIR / "policy_bts_subsidy_scenarios.csv"
STRESS_CSV = PROCESSED_DIR / "policy_bts_stress_test.csv"

BASE_PARAMS = {
    "veh_km_per_unit_day": 150.0,
    "unit_capacity_peak_riders": 45.0,
    "peak_hour_demand_share": 0.22,
    "operating_cost_rp_per_km": 9_500.0,
    "operating_days_per_year": 330.0,
    "trips_per_rider_day": 2.0,
    "base_capture_rates": [0.03, 0.05, 0.10],
    "fare_caps_rp": [0, 3_500, 5_000, 7_000],
    "reference_fare_rp": 3_500.0,
    "elasticity_up_per_1k": 0.09,
    "elasticity_down_per_1k": 0.04,
}

# Profil stress-test: off-peak load factor + batas minimal headway/unit per hub
STRESS_PROFILES = [
    {
        "profile": "baseline_peak",
        "min_units_per_hub": 1,
        "offpeak_capacity_factor": 1.00,
        "deadhead_km_factor": 1.00,
    },
    {
        "profile": "moderate_offpeak",
        "min_units_per_hub": 2,
        "offpeak_capacity_factor": 0.65,
        "deadhead_km_factor": 1.10,
    },
    {
        "profile": "conservative_feeder",
        "min_units_per_hub": 3,
        "offpeak_capacity_factor": 0.50,
        "deadhead_km_factor": 1.15,
    },
]


def adjusted_capture(base_capture: float, fare_rp: float, p: dict) -> float:
    delta_k = (fare_rp - p["reference_fare_rp"]) / 1_000.0
    if delta_k >= 0:
        factor = max(0.2, 1.0 - p["elasticity_up_per_1k"] * delta_k)
    else:
        factor = min(1.3, 1.0 - p["elasticity_down_per_1k"] * delta_k)
    return base_capture * factor


def simulate_bts(sweep_df: pd.DataFrame, p: dict, profiles: list[dict]) -> pd.DataFrame:
    rows = []
    for prof in profiles:
        eff_unit_cap = p["unit_capacity_peak_riders"] * prof["offpeak_capacity_factor"]
        eff_km_per_unit = p["veh_km_per_unit_day"] * prof["deadhead_km_factor"]

        for _, r in sweep_df.iterrows():
            p_hubs = int(r["p_hubs"])
            cov_pop = float(r["covered_pop"])
            min_units = p_hubs * prof["min_units_per_hub"]

            for cap in p["fare_caps_rp"]:
                for base_cap in p["base_capture_rates"]:
                    eff_capture = adjusted_capture(base_cap, cap, p)
                    daily_riders_total = cov_pop * eff_capture
                    peak_hour_riders = daily_riders_total * p["peak_hour_demand_share"]

                    peak_units = int(np.ceil(peak_hour_riders / eff_unit_cap))
                    total_units = max(min_units, peak_units)
                    total_veh_km_day = total_units * eff_km_per_unit

                    annual_op_cost_rp = (
                        total_veh_km_day
                        * p["operating_cost_rp_per_km"]
                        * p["operating_days_per_year"]
                    )
                    annual_boardings = (
                        daily_riders_total
                        * p["trips_per_rider_day"]
                        * p["operating_days_per_year"]
                    )
                    annual_farebox_rp = annual_boardings * cap
                    annual_subsidy_rp = max(0.0, annual_op_cost_rp - annual_farebox_rp)

                    rows.append(
                        {
                            "stress_profile": prof["profile"],
                            "min_units_per_hub": prof["min_units_per_hub"],
                            "offpeak_capacity_factor": prof["offpeak_capacity_factor"],
                            "p_hubs": p_hubs,
                            "covered_pop": round(cov_pop, 0),
                            "fare_cap_rp": cap,
                            "base_capture_pct": round(base_cap * 100, 1),
                            "eff_capture_pct": round(eff_capture * 100, 2),
                            "daily_riders": round(daily_riders_total, 0),
                            "fleet_units": total_units,
                            "annual_op_cost_bn_rp": round(annual_op_cost_rp / 1e9, 2),
                            "annual_farebox_bn_rp": round(annual_farebox_rp / 1e9, 2),
                            "annual_subsidy_bn_rp": round(annual_subsidy_rp / 1e9, 2),
                            "subsidy_per_boarding_rp": round(
                                annual_subsidy_rp / annual_boardings, 0
                            )
                            if annual_boardings > 0
                            else np.nan,
                            "farebox_recovery_pct": round(
                                100.0 * annual_farebox_rp / annual_op_cost_rp, 2
                            ),
                        }
                    )

    return pd.DataFrame(rows)


def main():
    sweep_df = pd.read_csv(SWEEP_CSV)
    full_res = simulate_bts(sweep_df, BASE_PARAMS, STRESS_PROFILES)

    full_res.to_csv(STRESS_CSV, index=False)
    baseline_res = full_res[full_res["stress_profile"] == "baseline_peak"].drop(
        columns=["stress_profile", "min_units_per_hub", "offpeak_capacity_factor"]
    )
    baseline_res.to_csv(OUTPUT_CSV, index=False)

    print(f"Saved: {STRESS_CSV} & {OUTPUT_CSV}\n")
    print("=== Stress-Test p = 15 Hub | Fare Cap Rp3.500 | Base Capture 5% ===")
    sub = full_res[
        (full_res["p_hubs"] == 15)
        & (full_res["fare_cap_rp"] == 3_500)
        & (full_res["base_capture_pct"] == 5.0)
    ]
    cols = [
        "stress_profile",
        "fleet_units",
        "annual_op_cost_bn_rp",
        "annual_farebox_bn_rp",
        "annual_subsidy_bn_rp",
        "subsidy_per_boarding_rp",
        "farebox_recovery_pct",
    ]
    print(sub[cols].to_string(index=False))

    print(
        "\n=== Sensitivitas Capture Rate (p = 15 Hub | Fare Cap Rp3.500 | moderate_offpeak) ==="
    )
    sub2 = full_res[
        (full_res["p_hubs"] == 15)
        & (full_res["fare_cap_rp"] == 3_500)
        & (full_res["stress_profile"] == "moderate_offpeak")
    ]
    print(
        sub2[
            [
                "base_capture_pct",
                "daily_riders",
                "fleet_units",
                "annual_subsidy_bn_rp",
                "subsidy_per_boarding_rp",
                "farebox_recovery_pct",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
