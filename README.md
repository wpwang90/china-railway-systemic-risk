# China railway systemic risk

This repository contains the workflow used to reconstruct passenger railway service flows, estimate physical asset loss potential (PLP), systemic function loss potential (SLP), infrastructure service loss potential (ILP), and generate the five main figures for the manuscript:

**Climate hazards amplify systemic railway service risks across Chinese cities**

The code is organized as a reproducible research project. Raw timetable, railway, socioeconomic and hazard datasets are not redistributed here unless they are derived summary tables, because several inputs must be downloaded from their original public repositories.

## Repository structure

```text
src/
  01_merge_train_routes_with_stations.py   Match 12306 train routes to station coordinates.
  01_filter_train_routes.py                Remove spatially or temporally implausible route records.
  02_calculate_plp_slp_ilp.py              Calculate PLP, SLP and ILP at county/city units.
  03_hazard_conditioned_losses.py          Convert loss potentials to hazard-conditioned PL, SL and IL.
  04_city_aggregation_helpers.py           Shared city aggregation and plotting helpers.
  05_generate_main_figures.py              Generate Figs. 1-5 and supplementary diagnostics.
  figure*_*.py                             Figure-specific scripts kept for transparency.
  build_manuscript_docx.py                 Build the manuscript draft with embedded figures.
docs/
  data_availability.md                     Public data sources and derived-data policy.
  methods_overview.md                      Short description of PLP, SLP and ILP calculations.
figures/
  fig1-fig5 PNG previews and supplementary Fig. S4 panels.
data/derived/
  Derived calibration and city-level hazard-loss tables used by the figure scripts.
```

## Minimal environment

The workflow was run with Python 3.11. Install the packages listed in `requirements.txt`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Spatial processing additionally requires GDAL/GEOS/PROJ compatible with `geopandas`, `rasterio` and `pyogrio`.

## Configuration

The research workflow was developed on a local workstation where raw data were stored outside this repository. Before running the scripts, either:

1. edit the path constants near the top of each script, or
2. create local symlinks so the following data roots exist:

```text
ForRailway/Data/
ForRailway/Code/
outputs/nature_cities_city_figures_v2/
```

The scripts are intentionally kept close to the analysis version used for the manuscript so that each figure can be traced back to the calculations used in the draft.

## Figure workflow

After raw data paths are configured, run:

```bash
python src/01_merge_train_routes_with_stations.py
python src/01_filter_train_routes.py
python src/02_calculate_plp_slp_ilp.py
python src/03_hazard_conditioned_losses.py
python src/05_generate_main_figures.py
```

The figure-generation script exports the five main figures:

- Fig. 1: baseline passenger rail service intensity and intercity service structure.
- Fig. 2: PLP, SLP and ILP as city-level maximum disruption potentials.
- Fig. 3: service-flow mechanisms behind systemic and infrastructure service losses.
- Fig. 4: city socioeconomic exposure and service-loss inequality under independent hazards.
- Fig. 5: city adaptation priorities and dominant-hazard strategy classes.

## Citation and license

Please cite the associated manuscript when using this workflow. The code is prepared for public release under the GNU Affero General Public License v3.0, consistent with the previous project license used by the author group.

## Public-event validation and uncertainty supplement

The revision adds a conservative public-event spatial validation and uncertainty analysis.
The script is available at `scripts/validation/supplement_event_validation_and_uncertainty.py`.
It produces:

- `data/validation/public_event_validation_summary.csv`: top-k hit rates and rank tests for public disruption cases.
- `data/validation/public_event_validation_city_ranks.csv`: affected-city ranks for each event.
- `data/validation/public_event_evidence_manifest.csv`: reported event/corridor labels used for validation.
- `data/validation/sensitivity_ratios_to_baseline.csv`: SLP/ILP sensitivity ratios.
- `data/validation/city_service_loss_inequality_summary.csv`: top-city concentration and Gini coefficients for PL, SL and IL.

The validation supports spatial prioritization of high-risk cities and corridors. It is not intended to reconstruct exact observed cancellation counts, passenger volumes or event-specific welfare losses.
