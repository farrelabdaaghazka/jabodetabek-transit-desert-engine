# Jabodetabek Transit Desert Engine

End-to-end spatial data engineering, generalized cost diagnostics, MILP feeder hub placement optimization, and Buy-the-Service (BTS) fiscal stress-testing for **South Tangerang (Tangsel)** first-mile commuter gaps toward **MRT Lebak Bulus**.

## Key Takeaways

- **Residual Transit Deserts:** Out of 269 H3 hexagonal cells inside Tangsel, **209 cells (1,546,005 residents)** remain classified as `transit_desert` after accounting for existing access tiers.
- **Generalized Cost Asymmetry (one-way, pop-weighted mean):** **Motor Pribadi** leads at **Rp20,641** (~2.26x lower than transit), followed by **Ojol** at **Rp43,774** and **Angkot+Transit** at **Rp46,697** (Rp50,338 inside `transit_desert` vs. Rp31,262 inside `walk_400m`).
- **Feeder Hub Optimization (`p = 15` baseline):** Using per-cell OSMnx circuity-adjusted Euclidean radii (`target_walk_radius_m = 1,200 m`, median effective Euclidean radius `740.7 m`), **15 priority hubs** cover **324,157 residents (20.97%)** with zero overlap across the top 10 hubs (`888c1061d5fffff` covers 46,816 residents across 4 desert cells).
- **Realistic BTS Fiscal Envelope (`p = 15`, Rp3,500 fare cap, 5% capture):** Supply-side stress-testing shifts farebox recovery from an unrealistic **99.52%** (`baseline_peak`, Rp0.18B subsidy) to **59.33%** (`moderate_offpeak`, **Rp25.67B/yr** subsidy, Rp2,399/boarding) and **43.54%** (`conservative_feeder`, **Rp48.55B/yr** subsidy, Rp4,538/boarding).

## MCLP Pareto Sweep (`target_walk_radius_m = 1200`, Median Effective Radius `740.7 m`)

Solved with Pyomo + HiGHS (`appsi_highs`) across 209 residual desert demand cells (1,546,005 pop) and 269 Tangsel candidate hub cells.

| `p_hubs` | Covered Cells | Covered Pop | Share of Desert (%) | Marginal Gain vs. Prev Step |
| :---: | :---: | :---: | :---: | :---: |
| 5 | 15 | 146,566 | 9.48% | 146,566 (baseline) |
| 10 | 28 | 246,017 | 15.91% | +99,451 (+6.43 pp) |
| **15** | **39** | **324,157** | **20.97%** | **+78,140 (+5.06 pp)** |
| 20 | 48 | 388,884 | 25.15% | +64,727 (+4.18 pp) |
| 25 | 53 | 446,051 | 28.85% | +57,167 (+3.70 pp) |
| 30 | 58 | 500,499 | 32.37% | +54,448 (+3.52 pp) |

![MCLP Pareto Curve](reports/figures/mclp_pareto_curve.png)

## BTS Fiscal Simulation & Stress-Test (`p = 15`, Fare Cap Rp3,500, Base Capture 5%)

Evaluated at **Rp9,500/km** all-in contract cost, **330 equivalent operating days/year**, asymmetric fare elasticity, and fleet sizing with off-peak capacity and deadhead multipliers (`B Rp` = Miliar Rupiah).

| Stress Profile | Fleet Units | Annual OpEx (B Rp) | Annual Farebox (B Rp) | Annual Subsidy (B Rp) | Subsidy / Boarding | Farebox Recovery |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline_peak` | 80 | 37.62 | 37.44 | 0.18 | Rp17 | 99.52% |
| `moderate_offpeak` | 122 | 63.11 | 37.44 | 25.67 | Rp2,399 | 59.33% |
| `conservative_feeder` | 159 | 85.99 | 37.44 | 48.55 | Rp4,538 | 43.54% |
| `fare_cap = 0` (upper bound) | 91 | 42.79 | 0.00 | 42.79 | Rp3,509 | 0.00% |

![BTS Subsidy Stress-Test](reports/figures/bts_subsidy_stress_p15.png)

## Repository Structure

```text
jabodetabek-transit-desert-engine/
├── app/                              # Application / dashboard layer
├── data/
│   ├── processed/                    # mclp_pareto_sweep.csv, mclp_selected_hubs_default.csv, policy_bts_stress_test.csv
│   └── raw/                          # Raw spatial & tabular inputs (gitignored if large)
├── dbt_transit/
│   ├── models/
│   │   ├── intermediate/
│   │   ├── marts/                    # mart_h3_transit_desert.sql, mart_transit_stops_unified.sql
│   │   └── staging/                  # stg_h3_population.sql, stg_tj_*, stg_rail_nodes.sql, etc.
│   ├── seeds/                        # first_mile_samples.csv, manual_angkot_all_stops.csv, policy_parameters.csv
│   └── dbt_project.yml
├── reports/figures/
│   ├── bts_subsidy_stress_p15.png
│   └── mclp_pareto_curve.png
├── sql/                              # Standalone SQL scripts / migrations
├── src/
│   ├── analysis/                     # calibrate_walk_circuitry_osmnx.py, generalized_cost_comparison.py, plot_pipeline_summary.py
│   ├── ingestion/                    # fetch_osm_angkot.py, geocode_manual_angkot.py, load_*.py
│   ├── optimization/                 # mclp_feeder_placement.py
│   └── policy/                       # bts_subsidy_simulation.py
├── .gitignore
└── README.md
```

## Data Sources & Stack

- **Spatial & Network:** PostgreSQL/PostGIS, H3 hexagonal indexing, OSMnx (`tangsel_walk_buffer3km.graphml`), `dbt_transit`.
- **Optimization & Policy:** Python, NumPy, Pandas, SQLAlchemy, Pyomo, HiGHS (`appsi_highs`), Matplotlib.
- **Fiscal Reference:** Illustrative Buy-the-Service (BTS) operating parameters (calibrate against Kemenhub/Dishub contracts and commuter stated-preference surveys before budget adoption).

## Reproduction

```bash
# Install dependencies
pip install numpy pandas pyarrow sqlalchemy psycopg2-binary python-dotenv pyomo highspy matplotlib

# Run analysis, optimization, stress-test & plotting pipeline
python src/analysis/generalized_cost_comparison.py
python src/optimization/mclp_feeder_placement.py
python src/policy/bts_subsidy_simulation.py
python src/analysis/plot_pipeline_summary.py
```

## Limitations

- **Single-OD Anchor:** Generalized Cost comparisons anchor on **MRT Lebak Bulus** rather than all trip destinations across South Tangerang.
- **Motorized Cost Scope:** Motor Pribadi GC reflects perceived out-of-pocket costs and excludes depreciation, STNK/tax, and insurance.
- **Supply-Side Stress Equilibrium:** `moderate_offpeak` and `conservative_feeder` hold baseline farebox constant while stressing fleet floors, off-peak load factors, and deadhead distances rather than re-solving joint fare-demand equilibrium.
- **Service Zones vs. Stops:** Selected H3 centroids denote priority feeder zones and require field right-of-way and headway validation before stop placement.
```
