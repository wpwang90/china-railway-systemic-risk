from pathlib import Path
import importlib.util
import json
import time
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd
import rasterio
import shapefile
from shapely.geometry import Point, shape
from shapely.strtree import STRtree


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
DATA = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data")
OUT_BASE = BASE / "outputs" / "plp_slp_ilp_county"
OUT = BASE / "outputs" / "rcp_new_plp_slp_ilp"
OUT.mkdir(parents=True, exist_ok=True)


def load_calc_module():
    path = BASE / "work" / "calculate_plp_slp_ilp_county_and_plot.py"
    spec = importlib.util.spec_from_file_location("calc_county", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


calc = load_calc_module()

SSP_FILE = ["ssp126", "ssp245", "ssp585"]
SSP_NAME = ["ssp1", "ssp2", "ssp5"]
RCP_CODE = [1, 2, 5]
RCP_COAST = [26, 45, 85]
MODEL_NAMES = ["MPI-ESM1-2-LR", "KIOST-ESM", "NorESM2-LM"]
MODEL_EXCLUDE = {"ssp126": set(), "ssp245": set(), "ssp585": {"NorESM2-LM"}}
HAZARDS = ["Landslides", "River flooding", "Coastal flooding"]


def read_osm_midpoints_and_counties(rows, geoms, tree):
    cache = OUT / "osm_mainline_county_midpoints.csv"
    if cache.exists():
        df = pd.read_csv(cache)
        if "mid_lon" not in df.columns or "mid_lat" not in df.columns:
            mid_lons, mid_lats = [], []
            for s in df["sample_points_json"]:
                pts = json.loads(s)
                lon, lat = pts[len(pts) // 2]
                mid_lons.append(float(lon))
                mid_lats.append(float(lat))
            df["mid_lon"] = mid_lons
            df["mid_lat"] = mid_lats
            df.to_csv(cache, index=False, encoding="utf-8-sig")
        return df
    records = []
    for chunk in pd.read_csv(calc.OSM_MAINLINE, chunksize=20000):
        for _, r in chunk.iterrows():
            try:
                coords = json.loads(r["coordinates_json"])
            except Exception:
                continue
            if not coords or len(coords) < 2:
                continue
            mid = coords[len(coords) // 2]
            km = calc.line_length_km(coords)
            if km <= 0:
                continue
            unit = calc.locate_county(Point(float(mid[0]), float(mid[1])), rows, geoms, tree)
            records.append({
                "osm_way_id": int(r["osm_way_id"]),
                "county_id": unit["unit_id"],
                "county": unit["name"],
                "prefecture": unit["prefecture"],
                "province": unit["province"],
                "length_km": km,
                "mid_lon": float(mid[0]),
                "mid_lat": float(mid[1]),
                "sample_points_json": json.dumps(sample_points_from_coords(coords), ensure_ascii=False),
            })
    df = pd.DataFrame(records)
    df.to_csv(cache, index=False, encoding="utf-8-sig")
    return df


def sample_points_from_coords(coords, n=5):
    if len(coords) <= n:
        pts = coords
    else:
        idx = np.linspace(0, len(coords) - 1, n).round().astype(int)
        pts = [coords[i] for i in idx]
    return [[float(x), float(y)] for x, y in pts]


def raster_sample_mean(path, points, clamp_min=None, clamp_max=None):
    if not Path(path).exists() or not points:
        return 0.0
    with rasterio.open(path) as ds:
        vals = []
        nodata = ds.nodata
        for val in ds.sample(points):
            v = float(val[0])
            if nodata is not None and np.isclose(v, nodata):
                continue
            if not np.isfinite(v):
                continue
            vals.append(v)
    if not vals:
        return 0.0
    out = float(np.mean(vals))
    if clamp_min is not None:
        out = max(out, clamp_min)
    if clamp_max is not None:
        out = min(out, clamp_max)
    return out


def raster_sample_values(path, points):
    if not Path(path).exists() or not points:
        return np.zeros(len(points), dtype=float)
    if len(points) < 10000:
        vals = []
        with rasterio.open(path) as ds:
            nodata = ds.nodata
            for val in ds.sample(points):
                v = float(val[0])
                if nodata is not None and np.isclose(v, nodata):
                    v = 0.0
                if not np.isfinite(v):
                    v = 0.0
                vals.append(v)
        return np.asarray(vals, dtype=float)
    with rasterio.open(path) as ds:
        arr = ds.read(1, masked=True).filled(np.nan)
        nodata = ds.nodata
        coords = np.asarray(points, dtype=float)
        cols, rows = (~ds.transform) * (coords[:, 0], coords[:, 1])
        rows = np.floor(rows).astype(int)
        cols = np.floor(cols).astype(int)
        vals = np.zeros(len(points), dtype=float)
        mask = (rows >= 0) & (rows < arr.shape[0]) & (cols >= 0) & (cols < arr.shape[1])
        vals[mask] = arr[rows[mask], cols[mask]]
        if nodata is not None:
            vals[np.isclose(vals, nodata)] = 0.0
        vals[~np.isfinite(vals)] = 0.0
    return vals


def flood_damage(depth):
    d = np.asarray(depth, dtype=float)
    y = np.zeros_like(d, dtype=float)
    xp = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 5], dtype=float)
    fp = np.array([0, 0.25, 0.42, 0.55, 0.65, 0.80, 0.90, 1.0], dtype=float)
    pos = d > 0
    y[pos] = np.interp(d[pos], xp, fp, left=0, right=1)
    return y


def river_damage_sampler(ssp_file):
    arrays = []
    transform = None
    for model in MODEL_NAMES:
        if model in MODEL_EXCLUDE.get(ssp_file, set()):
            continue
        p = DATA / "CaMa-flood" / f"{model}_{ssp_file}_o_flddph2100return100.nc"
        if not p.exists():
            continue
        with rasterio.open(p) as ds:
            arr = ds.read(1, masked=True).filled(np.nan).astype(float)
            arrays.append(arr)
            transform = ds.transform
    if not arrays:
        return lambda points: 0.0
    mean_depth = np.nanmean(np.stack(arrays, axis=0), axis=0)
    damage = flood_damage(mean_depth)

    def sample(points):
        vals = []
        for lon, lat in points:
            col, row = ~transform * (lon, lat)
            row = int(np.floor(row))
            col = int(np.floor(col))
            if 0 <= row < damage.shape[0] and 0 <= col < damage.shape[1]:
                v = float(damage[row, col])
                if np.isfinite(v):
                    vals.append(v)
        return float(np.mean(vals)) if vals else 0.0

    return sample


def river_damage_values(ssp_file, points):
    if len(points) < 10000:
        model_vals = []
        for model in MODEL_NAMES:
            if model in MODEL_EXCLUDE.get(ssp_file, set()):
                continue
            p = DATA / "CaMa-flood" / f"{model}_{ssp_file}_o_flddph2100return100.nc"
            if not p.exists():
                continue
            vals = []
            with rasterio.open(p) as ds:
                nodata = ds.nodata
                for val in ds.sample(points):
                    v = float(val[0])
                    if nodata is not None and np.isclose(v, nodata):
                        v = 0.0
                    if not np.isfinite(v):
                        v = 0.0
                    vals.append(v)
            model_vals.append(np.asarray(vals, dtype=float))
        if not model_vals:
            return np.zeros(len(points), dtype=float)
        return flood_damage(np.nanmean(np.stack(model_vals, axis=0), axis=0))
    arrays = []
    transform = None
    for model in MODEL_NAMES:
        if model in MODEL_EXCLUDE.get(ssp_file, set()):
            continue
        p = DATA / "CaMa-flood" / f"{model}_{ssp_file}_o_flddph2100return100.nc"
        if not p.exists():
            continue
        with rasterio.open(p) as ds:
            arrays.append(ds.read(1, masked=True).filled(np.nan).astype(float))
            transform = ds.transform
    if not arrays:
        return np.zeros(len(points), dtype=float)
    damage = flood_damage(np.nanmean(np.stack(arrays, axis=0), axis=0))
    coords = np.asarray(points, dtype=float)
    cols, rows = (~transform) * (coords[:, 0], coords[:, 1])
    rows = np.floor(rows).astype(int)
    cols = np.floor(cols).astype(int)
    vals = np.zeros(len(points), dtype=float)
    mask = (rows >= 0) & (rows < damage.shape[0]) & (cols >= 0) & (cols < damage.shape[1])
    vals[mask] = damage[rows[mask], cols[mask]]
    vals[~np.isfinite(vals)] = 0.0
    return vals


def load_coastal_tree(rcp_coast):
    shp = DATA / "slr_scenario_dem_rc_rg_rtp_sbl" / f"slr{rcp_coast}_dem_rc_rg_rtp_sbl.shp"
    reader = shapefile.Reader(str(shp), encoding="utf-8", encodingErrors="replace")
    bboxes = np.asarray([s.bbox for s in reader.shapes()], dtype=float)
    if len(bboxes):
        total_bounds = (
            float(bboxes[:, 0].min()), float(bboxes[:, 1].min()),
            float(bboxes[:, 2].max()), float(bboxes[:, 3].max()),
        )
    else:
        total_bounds = (np.inf, np.inf, -np.inf, -np.inf)
    return bboxes, None, total_bounds


def coastal_sample(points, geoms, tree):
    for lon, lat in points:
        pt = Point(lon, lat)
        idxs = tree.query(pt)
        for idx in idxs:
            geom = geoms[int(idx)] if isinstance(idx, (np.integer, int)) else idx
            if geom.intersects(pt):
                return 1.0
    return 0.0


def coastal_values(points, geoms, tree, total_bounds):
    vals = np.zeros(len(points), dtype=float)
    minx, miny, maxx, maxy = total_bounds
    bboxes = geoms
    for i, (lon, lat) in enumerate(points):
        if lon < minx or lon > maxx or lat < miny or lat > maxy:
            continue
        hit = (
            (bboxes[:, 0] <= lon) & (lon <= bboxes[:, 2]) &
            (bboxes[:, 1] <= lat) & (lat <= bboxes[:, 3])
        )
        vals[i] = 1.0 if hit.any() else 0.0
    return vals


def expanded_sample_points(mainline_df):
    seg_ids = []
    pts = []
    for idx, r in mainline_df.iterrows():
        samples = json.loads(r["sample_points_json"])
        lon, lat = samples[len(samples) // 2]
        seg_ids.append(idx)
        pts.append((float(lon), float(lat)))
    return np.asarray(seg_ids, dtype=int), pts


def aggregate_point_values_to_segments(seg_ids, values, n_segments, method="mean"):
    sums = np.zeros(n_segments, dtype=float)
    counts = np.zeros(n_segments, dtype=float)
    if method == "max":
        out = np.zeros(n_segments, dtype=float)
        for sid, val in zip(seg_ids, values):
            out[sid] = max(out[sid], float(val))
        return out
    for sid, val in zip(seg_ids, values):
        sums[sid] += float(val)
        counts[sid] += 1
    return np.divide(sums, counts, out=np.zeros_like(sums), where=counts > 0)


def build_county_damage_rates(mainline_df):
    rows = []
    df = mainline_df.copy()
    df["county_id"] = df["county_id"].astype(str)
    df["lon_w"] = df["mid_lon"] * df["length_km"]
    df["lat_w"] = df["mid_lat"] * df["length_km"]
    county_rep = df.groupby("county_id", as_index=False).agg(
        county=("county", "first"),
        prefecture=("prefecture", "first"),
        province=("province", "first"),
        railway_length_km=("length_km", "sum"),
        lon_w=("lon_w", "sum"),
        lat_w=("lat_w", "sum"),
    )
    county_rep["lon"] = county_rep["lon_w"] / county_rep["railway_length_km"].replace(0, np.nan)
    county_rep["lat"] = county_rep["lat_w"] / county_rep["railway_length_km"].replace(0, np.nan)
    county_rep = county_rep.dropna(subset=["lon", "lat"]).reset_index(drop=True)
    sample_points = list(zip(county_rep["lon"], county_rep["lat"]))
    for ssp_file, ssp_name, rcp, coast in zip(SSP_FILE, SSP_NAME, RCP_CODE, RCP_COAST):
        t0 = time.time()
        print(f"Sampling hazards for {ssp_name} ({ssp_file})...", flush=True)
        landslide_freq = DATA / "landslides" / f"freq_s{rcp}f_median.tif"
        landslide_sus = DATA / "landslides" / f"suscep_ca2_s{rcp}f_median.tif"
        coast_geoms, coast_tree, coast_bounds = load_coastal_tree(coast)
        print(f"  coastal polygons loaded in {time.time() - t0:.1f}s", flush=True)
        freq_vals = raster_sample_values(landslide_freq, sample_points)
        print(f"  landslide freq sampled in {time.time() - t0:.1f}s", flush=True)
        sus_vals = raster_sample_values(landslide_sus, sample_points)
        print(f"  landslide susceptibility sampled in {time.time() - t0:.1f}s", flush=True)
        landslide_county = np.clip(freq_vals * sus_vals / 100.0, 0, 1)
        river_county = np.clip(river_damage_values(ssp_file, sample_points), 0, 1)
        print(f"  river flood sampled in {time.time() - t0:.1f}s", flush=True)
        coast_cache = OUT / f"coastal_point_values_slr{coast}.npy"
        if coast_cache.exists():
            coast_county = np.load(coast_cache)
        else:
            coast_county = coastal_values(sample_points, coast_geoms, coast_tree, coast_bounds)
            np.save(coast_cache, coast_county)
        print(f"  coastal flood sampled in {time.time() - t0:.1f}s", flush=True)
        print(f"Aggregating county damages for {ssp_name}...", flush=True)
        for idx, r in county_rep.iterrows():
            for hazard, damage in [
                ("Landslides", float(landslide_county[idx])),
                ("River flooding", float(river_county[idx])),
                ("Coastal flooding", float(coast_county[idx])),
            ]:
                rows.append({
                    "ssp": ssp_name,
                    "ssp_file": ssp_file,
                    "rcp_code": rcp,
                    "period": 2100,
                    "hazard": hazard,
                    "county_id": str(r["county_id"]),
                    "county": r["county"],
                    "prefecture": r["prefecture"],
                    "province": r["province"],
                    "railway_length_km": float(r["railway_length_km"]),
                    "segment_damage_rate": damage,
                    "length_damage_km": float(r["railway_length_km"]) * damage,
                })
    seg = pd.DataFrame(rows)
    county = seg.groupby(["ssp", "ssp_file", "rcp_code", "period", "hazard", "county_id", "county", "prefecture", "province"], as_index=False).agg(
        railway_length_km=("railway_length_km", "sum"),
        length_damage_km=("length_damage_km", "sum"),
    )
    county["damage_rate"] = np.where(county["railway_length_km"] > 0, county["length_damage_km"] / county["railway_length_km"], 0.0)
    county["damage_rate"] = county["damage_rate"].clip(0, 1)
    seg.to_csv(OUT / "rcp_hazard_county_representative_damage_rates.csv", index=False, encoding="utf-8-sig")
    county.to_csv(OUT / "rcp_hazard_county_damage_rates.csv", index=False, encoding="utf-8-sig")
    return county


def calculate_rcp_losses(county_damage):
    metrics = pd.read_csv(OUT_BASE / "county_plp_slp_ilp_metrics.csv", dtype={"county_id": str})
    base_cols = ["county_id", "plp", "slp", "ilp", "railway_length_km"]
    out = county_damage.merge(metrics[base_cols], on="county_id", how="left", suffixes=("", "_base")).fillna({"plp": 0, "slp": 0, "ilp": 0})
    for metric in ["plp", "slp", "ilp"]:
        out[f"{metric}_yuan"] = out[metric] * out["damage_rate"]
    out.rename(columns={"plp": "plp_potential_yuan", "slp": "slp_potential_yuan", "ilp": "ilp_potential_yuan"}, inplace=True)
    out.to_csv(OUT / "rcp_hazard_county_losses_yuan.csv", index=False, encoding="utf-8-sig")

    long_rows = []
    for metric, label in [("plp_yuan", "PLP"), ("slp_yuan", "SLP"), ("ilp_yuan", "ILP")]:
        tmp = out[["ssp", "period", "hazard", "county_id", "county", "prefecture", "province", "damage_rate", metric]].copy()
        tmp.rename(columns={metric: "loss_yuan"}, inplace=True)
        tmp["type"] = label
        long_rows.append(tmp)
    long_df = pd.concat(long_rows, ignore_index=True)
    long_df.to_csv(OUT / "rcp_loss_distribution_long_yuan.csv", index=False, encoding="utf-8-sig")

    national = long_df.groupby(["ssp", "period", "hazard", "type"], as_index=False).agg(
        national_loss_yuan=("loss_yuan", "sum"),
        affected_counties=("loss_yuan", lambda s: int((s > 0).sum())),
    )
    national.to_csv(OUT / "rcp_national_loss_summary_yuan.csv", index=False, encoding="utf-8-sig")

    multi = out.groupby(["ssp", "period", "county_id", "county", "prefecture", "province"], as_index=False).agg(
        damage_rate_mean=("damage_rate", "mean"),
        plp_yuan=("plp_yuan", "mean"),
        slp_yuan=("slp_yuan", "mean"),
        ilp_yuan=("ilp_yuan", "mean"),
    )
    max_rows = []
    for keys, g in out.groupby(["ssp", "period", "county_id", "county", "prefecture", "province"]):
        rec = dict(zip(["ssp", "period", "county_id", "county", "prefecture", "province"], keys))
        for metric in ["plp_yuan", "slp_yuan", "ilp_yuan"]:
            idx = g[metric].idxmax()
            rec[f"dominant_{metric.replace('_yuan','')}_hazard"] = g.loc[idx, "hazard"]
            rec[f"max_{metric}"] = g.loc[idx, metric]
        max_rows.append(rec)
    dom = pd.DataFrame(max_rows)
    multi = multi.merge(dom, on=["ssp", "period", "county_id", "county", "prefecture", "province"], how="left")
    multi.to_csv(OUT / "rcp_multihazard_county_losses_yuan.csv", index=False, encoding="utf-8-sig")
    return out, long_df, national, multi


def patches_for_geom(geom):
    patches = []
    if geom.geom_type == "Polygon":
        patches.append(MplPolygon(np.asarray(geom.exterior.coords), closed=True))
    elif geom.geom_type == "MultiPolygon":
        for part in geom.geoms:
            patches.append(MplPolygon(np.asarray(part.exterior.coords), closed=True))
    return patches


def draw_county_map(ax, rows, value_by_county, title, cmap_name):
    patches, vals = [], []
    for r in rows:
        ps = patches_for_geom(r["geometry"].simplify(0.03, preserve_topology=True))
        patches.extend(ps)
        vals.extend([value_by_county.get(str(r["unit_id"]), np.nan)] * len(ps))
    arr = np.asarray(vals, dtype=float)
    positive = arr[np.isfinite(arr) & (arr > 0)]
    if len(positive):
        qs = np.nanpercentile(positive, [5, 25, 50, 100])
        bounds = np.array([0, *qs], dtype=float)
        max_bound = max(bounds[-1], 1.0)
        for i in range(1, len(bounds)):
            if bounds[i] <= bounds[i - 1]:
                bounds[i] = bounds[i - 1] + max_bound * 1e-6
    else:
        bounds = np.array([0, 1, 2, 3, 4], dtype=float)
    cmap = plt.get_cmap(cmap_name)
    discrete = ListedColormap([cmap(0.18), cmap(0.40), cmap(0.62), cmap(0.86)])
    discrete.set_bad("#f0f0f0")
    masked = np.ma.masked_invalid(arr)
    masked = np.ma.masked_where(masked <= 0, masked)
    pc = PatchCollection(patches, cmap=discrete, norm=BoundaryNorm(bounds, discrete.N, clip=True), edgecolor="#777777", linewidth=0.05)
    pc.set_array(masked)
    ax.add_collection(pc)
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=10, fontweight="bold")
    ax.set_xticks([])
    ax.set_yticks([])
    return pc


def plot_multihazard_maps(rows, multi):
    calc.setup_font()
    for ssp in SSP_NAME:
        d = multi[multi["ssp"] == ssp]
        fig, axes = plt.subplots(1, 3, figsize=(14, 4.2), constrained_layout=True)
        for ax, metric, cmap, title in zip(
            axes,
            ["plp_yuan", "slp_yuan", "ilp_yuan"],
            ["Blues", "Greens", "Reds"],
            ["PLP", "SLP", "ILP"],
        ):
            value_map = dict(zip(d["county_id"].astype(str), d[metric]))
            pc = draw_county_map(ax, rows, value_map, f"{ssp} 2100 multi-hazard mean {title}", cmap)
            cbar = fig.colorbar(pc, ax=ax, fraction=0.03, pad=0.01)
            cbar.ax.set_ylabel("yuan", fontsize=8)
            cbar.ax.tick_params(labelsize=7)
        png = OUT / f"{ssp}_2100_multihazard_plp_slp_ilp_yuan.png"
        pdf = OUT / f"{ssp}_2100_multihazard_plp_slp_ilp_yuan.pdf"
        fig.savefig(png, dpi=300)
        fig.savefig(pdf)
        plt.close(fig)


def plot_distribution(long_df):
    calc.setup_font()
    fig, axes = plt.subplots(3, 3, figsize=(13, 10), constrained_layout=True)
    for i, hazard in enumerate(HAZARDS):
        for j, typ in enumerate(["PLP", "SLP", "ILP"]):
            ax = axes[i, j]
            for ssp in SSP_NAME:
                vals = long_df[(long_df["hazard"] == hazard) & (long_df["type"] == typ) & (long_df["ssp"] == ssp)]["loss_yuan"]
                vals = vals[vals > 0]
                if len(vals):
                    ax.hist(np.log10(vals), bins=35, alpha=0.45, label=ssp)
            ax.set_title(f"{hazard} - {typ}", fontsize=9, fontweight="bold")
            ax.set_xlabel("log10(loss yuan)")
            ax.set_ylabel("counties")
            ax.grid(color="#dddddd", linewidth=0.5)
            if i == 0 and j == 0:
                ax.legend(frameon=False, fontsize=8)
    png = OUT / "rcp_loss_distribution_histograms_yuan.png"
    pdf = OUT / "rcp_loss_distribution_histograms_yuan.pdf"
    fig.savefig(png, dpi=300)
    fig.savefig(pdf)
    plt.close(fig)


def write_method_note():
    txt = """# RCP/SSP Hazard Scenario Recalculation With Revised PLP, SLP and ILP

This calculation reads the logic of `produceRCPList.R` but replaces the old loss bases with the revised yuan-based county PLP, SLP and ILP indicators. The R script constructs three scenario hazards for 2100: landslides, river flooding and coastal flooding under SSP/RCP conditions. Here, each hazard is converted into a railway-county damage rate and multiplied by the revised county loss potential.

For county `c`, scenario `s` and hazard `h`:

```text
DR_{c,s,h} = hazard_damage(rep_point_{c}, s, h)
Loss_{k,c,s,h} = Potential_{k,c} * DR_{c,s,h}
```

where `k` is PLP, SLP or ILP, and `rep_point_c` is the length-weighted representative coordinate of railways in county `c`. PLP, SLP and ILP potentials are the revised outputs in yuan. Landslide damage follows `freq * susceptibility / 100`, clipped to [0,1]. River flood depth is averaged across available CaMa-Flood models for each SSP and converted to damage using the piecewise `flood_damage` function in the R code. Coastal flooding is binary: the county railway representative point inside the corresponding SLR grid receives damage 1.

This preserves the revised service-flow definitions of SLP and ILP. The hazard scenario only controls whether the county-level railway trigger is activated and by what intensity; it does not replace SLP with the old `Ollval` topology metric or ILP with the old `TFulLlval` functional-loss proxy.
"""
    (OUT / "rcp_recalculation_method_note.md").write_text(txt, encoding="utf-8")


def main():
    rows, geoms, tree = calc.county_geometries()
    mainline = read_osm_midpoints_and_counties(rows, geoms, tree)
    county_damage = build_county_damage_rates(mainline)
    losses, long_df, national, multi = calculate_rcp_losses(county_damage)
    plot_multihazard_maps(rows, multi)
    plot_distribution(long_df)
    write_method_note()
    zip_path = OUT / "rcp_new_plp_slp_ilp_outputs.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(OUT.glob("*")):
            if p.name != zip_path.name and p.is_file():
                zf.write(p, arcname=p.name)
    print(national.to_string(index=False))
    print(zip_path)


if __name__ == "__main__":
    main()
