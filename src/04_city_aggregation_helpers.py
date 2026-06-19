from pathlib import Path
import csv
import importlib.util
import json
import math
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Polygon as MplPolygon, Rectangle
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
import shapefile
from shapely.geometry import LineString, Point, mapping, shape
from shapely.ops import transform as shapely_transform
from shapely.strtree import STRtree
from pyproj import CRS, Transformer
from scipy import stats


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
DATA = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data")
CITY_SHP = DATA / "shapefile" / "GS2020" / "city.shp"
OUT = BASE / "outputs" / "nature_cities_city_figures"
OUT.mkdir(parents=True, exist_ok=True)

COUNTY_METRICS = BASE / "outputs" / "plp_slp_ilp_county" / "county_plp_slp_ilp_metrics.csv"
COUNTY_HAZARD = BASE / "outputs" / "fig3_multirisk_dominance" / "fig3_county_hazard_losses_adapted_yuan.csv"
COUNTY_GDP = BASE / "outputs" / "fig4_gdp_loss_correlations" / "county_gdp_ssp245_2081_2100_usd2005yr.csv"
SERVICE_SCEN = BASE / "outputs" / "plp_slp_ilp_county" / "service_flow_county_scenarios.csv"
STATION_SCORE = BASE / "outputs" / "plp_slp_ilp_county" / "station_service_connectivity_scores.csv"
STOPS = BASE / "outputs" / "integrated_train_routes" / "train_route_stops_1108_filtered_reasonable.csv"
EDGES = BASE / "outputs" / "integrated_train_routes" / "train_route_edges_1108_spatial_matching_ready.csv"

GDP_DIR = DATA / "SSPs" / "GDP(SSP1-5)_grid" / "result(GDP)_SSP2"

HAZARDS = ["River flooding", "Coastal flooding", "Landslides"]
METRICS = [("PLP", "plp_yuan", "#3288bd"), ("SLP", "slp_yuan", "#66bd63"), ("ILP", "ilp_yuan", "#d53e4f")]
REGION_COLORS = {
    "North China": "#8dd3c7", "Northeast": "#bebada", "East China": "#80b1d3",
    "Central China": "#fb8072", "South China": "#fdb462", "Southwest": "#b3de69",
    "Northwest": "#fccde5", "Other": "#d9d9d9",
}
AGGLOMERATIONS = {
    "京津冀": {"北京市", "天津市", "石家庄市", "唐山市", "保定市", "廊坊市", "沧州市", "邯郸市", "邢台市", "秦皇岛市", "张家口市", "承德市", "衡水市"},
    "长三角": {"上海市", "南京市", "苏州市", "无锡市", "常州市", "镇江市", "南通市", "扬州市", "泰州市", "杭州州市", "杭州市", "宁波市", "嘉兴市", "湖州市", "绍兴市", "金华市", "舟山市", "台州市", "合肥市", "芜湖市", "马鞍山市", "滁州市", "宣城市"},
    "珠三角": {"广州市", "深圳市", "珠海市", "佛山市", "惠州市", "东莞市", "中山市", "江门市", "肇庆市"},
    "成渝": {"成都市", "重庆市", "德阳市", "绵阳市", "眉山市", "资阳市", "内江市", "自贡市", "泸州市", "宜宾市", "遂宁市", "南充市", "广安市", "达州市"},
    "长江中游": {"武汉市", "黄石市", "鄂州市", "黄冈市", "孝感市", "咸宁市", "长沙市", "株洲市", "湘潭市", "岳阳市", "南昌市", "九江市", "宜春市", "上饶市", "抚州市"},
    "中原": {"郑州市", "洛阳市", "开封市", "许昌市", "新乡市", "焦作市", "平顶山市", "漯河市", "商丘市", "周口市"},
    "关中": {"西安市", "咸阳市", "宝鸡市", "渭南市", "铜川市", "杨凌示范区"},
}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


calc = load_module("calc_county", BASE / "work" / "calculate_plp_slp_ilp_county_and_plot.py")
rcp = load_module("rcp_new", BASE / "work" / "produce_rcp_loss_with_new_methods.py")


def setup_style():
    calc.setup_font()
    plt.rcParams.update({
        "font.size": 8,
        "axes.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
    })


def patches_for_geom(geom, simplify=0.03):
    patches = []
    g = geom.simplify(simplify, preserve_topology=True)
    if g.geom_type == "Polygon":
        patches.append(MplPolygon(np.asarray(g.exterior.coords), closed=True))
    elif g.geom_type == "MultiPolygon":
        for part in g.geoms:
            if not part.is_empty:
                patches.append(MplPolygon(np.asarray(part.exterior.coords), closed=True))
    return patches


def load_city_geometries():
    reader = shapefile.Reader(str(CITY_SHP), encoding="utf-8", encodingErrors="replace")
    prj = CITY_SHP.with_suffix(".prj")
    transformer = None
    if prj.exists():
        src_crs = CRS.from_wkt(prj.read_text(encoding="utf-8"))
        transformer = Transformer.from_crs(src_crs, CRS.from_epsg(4326), always_xy=True)
    rows, geoms = [], []
    for i, sr in enumerate(reader.iterShapeRecords()):
        rec = sr.record.as_dict()
        geom = shape(sr.shape.__geo_interface__)
        if transformer is not None:
            geom = shapely_transform(transformer.transform, geom)
        if not geom.is_valid:
            geom = geom.buffer(0)
        name = rec.get("市名", "") or f"city_{i}"
        prov = rec.get("省", "")
        row = {
            "city_id": str(rec.get("OBJECTID", i)),
            "city": name,
            "province": prov,
            "type": rec.get("类型", ""),
            "region": calc.REGION.get(prov, "Other"),
            "geometry": geom,
            "lon": float(geom.representative_point().x),
            "lat": float(geom.representative_point().y),
        }
        for ag, members in AGGLOMERATIONS.items():
            if name in members:
                row["urban_cluster"] = ag
                break
        else:
            row["urban_cluster"] = "其他城市"
        rows.append(row)
        geoms.append(geom)
    return rows, geoms, STRtree(geoms)


def locate_unit(point, rows, geoms, tree):
    idxs = tree.query(point)
    for idx in idxs:
        idx = int(idx)
        if geoms[idx].contains(point) or geoms[idx].touches(point):
            return rows[idx]
    if len(idxs) == 0:
        idx = int(tree.nearest(point))
        return rows[idx]
    return rows[int(idxs[0])]


def city_map_from_counties(city_rows, city_geoms, city_tree):
    cache = OUT / "county_to_city_crosswalk.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype={"county_id": str, "city_id": str})
    county_rows, county_geoms, _ = calc.county_geometries()
    out = []
    for row, geom in zip(county_rows, county_geoms):
        pt = geom.representative_point()
        city = locate_unit(pt, city_rows, city_geoms, city_tree)
        out.append({
            "county_id": str(row["unit_id"]),
            "county": row["name"],
            "prefecture": row["prefecture"],
            "province": row["province"],
            "city_id": city["city_id"],
            "city": city["city"],
            "city_province": city["province"],
            "region": city["region"],
            "urban_cluster": city["urban_cluster"],
        })
    df = pd.DataFrame(out)
    df.to_csv(cache, index=False, encoding="utf-8-sig")
    return df


def city_gdp_from_grid(city_rows, city_geoms):
    cache = OUT / "city_gdp_ssp245_2081_2100_usd2005yr.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype={"city_id": str})
    arrays = []
    profile = None
    for year in [2090, 2100]:
        with rasterio.open(GDP_DIR / f"gdp{year}.tif") as src:
            arr = src.read(1).astype("float64")
            if src.nodata is not None:
                arr[np.isclose(arr, src.nodata)] = 0
            arr[~np.isfinite(arr)] = 0
            arr[arr < 0] = 0
            arrays.append(arr)
            profile = (src.shape, src.transform)
    gdp = np.mean(np.stack(arrays, axis=0), axis=0)
    zones = rasterize(
        ((mapping(g), i + 1) for i, g in enumerate(city_geoms)),
        out_shape=profile[0],
        transform=profile[1],
        fill=0,
        dtype="int32",
    )
    sums = np.bincount(zones.ravel(), weights=gdp.ravel(), minlength=len(city_rows) + 1)
    df = pd.DataFrame({
        "city_id": [r["city_id"] for r in city_rows],
        "city": [r["city"] for r in city_rows],
        "province": [r["province"] for r in city_rows],
        "gdp_ssp245_2081_2100_usd2005yr": sums[1:],
    })
    df.to_csv(cache, index=False, encoding="utf-8-sig")
    return df


def approximate_grid_id(lon, lat):
    x = lon * 111320.0 * math.cos(math.radians(lat))
    y = lat * 110540.0
    return f"{int(math.floor(x / 1000.0))}_{int(math.floor(y / 1000.0))}"


def build_city_grid_plp(city_rows, city_geoms, city_tree):
    cache = OUT / "rail_1km_grid_city_plp.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype={"city_id": str, "grid_id": str})
    tag_map = calc.load_osm_engineering_tags()
    rows = []
    with rasterio.open(calc.DEM_TIF) as dem_src, calc.OSM_MAINLINE.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        nodata = dem_src.nodata
        for r in reader:
            try:
                coords = json.loads(r["coordinates_json"])
            except Exception:
                continue
            if len(coords) < 2:
                continue
            km = calc.line_length_km(coords)
            if km <= 0:
                continue
            mid = coords[len(coords) // 2]
            pt = Point(float(mid[0]), float(mid[1]))
            city = locate_unit(pt, city_rows, city_geoms, city_tree)
            sample_points = [coords[0], mid, coords[-1]]
            dem_vals = []
            for val in dem_src.sample(sample_points):
                v = float(val[0])
                if nodata is not None and np.isclose(v, nodata):
                    continue
                if np.isfinite(v):
                    dem_vals.append(v)
            way_id = int(float(r["osm_way_id"]))
            unit_cost, comp = calc.replacement_cost_per_km(r, tag_map.get(way_id, {}), dem_vals, city["province"])
            rows.append({
                "grid_id": approximate_grid_id(float(mid[0]), float(mid[1])),
                "lon": float(mid[0]),
                "lat": float(mid[1]),
                "osm_way_id": way_id,
                "city_id": city["city_id"],
                "city": city["city"],
                "province": city["province"],
                "region": city["region"],
                "urban_cluster": city["urban_cluster"],
                "length_km": km,
                "asset_class": comp["asset_class"],
                "unit_cost_billion_rmb_per_km": unit_cost,
                "plp_yuan": km * unit_cost * calc.YUAN_PER_BILLION_RMB,
            })
    df = pd.DataFrame(rows)
    grid = df.groupby(["grid_id", "city_id", "city", "province", "region", "urban_cluster"], as_index=False).agg(
        lon=("lon", "mean"),
        lat=("lat", "mean"),
        railway_length_km=("length_km", "sum"),
        plp_yuan=("plp_yuan", "sum"),
        high_speed_km=("length_km", lambda s: float(s[df.loc[s.index, "asset_class"].eq("high_speed").sum()]) if False else 0.0),
    )
    # Add line-class lengths with stable groupby columns.
    class_len = df.pivot_table(index="grid_id", columns="asset_class", values="length_km", aggfunc="sum").fillna(0)
    grid = grid.merge(class_len, on="grid_id", how="left").fillna(0)
    grid.to_csv(cache, index=False, encoding="utf-8-sig")
    return grid


def build_station_network(city_rows, city_geoms, city_tree):
    node_cache = OUT / "station_to_city.csv"
    edge_cache = OUT / "city_train_service_edges.csv"
    if node_cache.exists() and edge_cache.exists():
        return pd.read_csv(node_cache, dtype={"city_id": str}), pd.read_csv(edge_cache, dtype={"city_id_a": str, "city_id_b": str})
    station_rows = {}
    for chunk in pd.read_csv(STOPS, usecols=["station_name", "lon", "lat", "train_code"], chunksize=100000):
        chunk = chunk.dropna(subset=["lon", "lat"])
        for _, r in chunk.iterrows():
            name = str(r["station_name"])
            if name not in station_rows:
                pt = Point(float(r["lon"]), float(r["lat"]))
                city = locate_unit(pt, city_rows, city_geoms, city_tree)
                station_rows[name] = {
                    "station_name": name,
                    "lon": float(r["lon"]),
                    "lat": float(r["lat"]),
                    "city_id": city["city_id"],
                    "city": city["city"],
                    "province": city["province"],
                    "region": city["region"],
                    "urban_cluster": city["urban_cluster"],
                    "weighted_stops": 0.0,
                }
            station_rows[name]["weighted_stops"] += calc.train_weight(r["train_code"])
    station = pd.DataFrame(station_rows.values())
    pair = {}
    edge_cols = ["train_code", "from_lon", "from_lat", "to_lon", "to_lat"]
    for chunk in pd.read_csv(EDGES, usecols=edge_cols, chunksize=100000):
        chunk = chunk.dropna(subset=["from_lon", "from_lat", "to_lon", "to_lat"])
        for _, r in chunk.iterrows():
            a = locate_unit(Point(float(r["from_lon"]), float(r["from_lat"])), city_rows, city_geoms, city_tree)
            b = locate_unit(Point(float(r["to_lon"]), float(r["to_lat"])), city_rows, city_geoms, city_tree)
            if a["city_id"] == b["city_id"]:
                continue
            key = tuple(sorted([str(a["city_id"]), str(b["city_id"])]))
            rec = pair.setdefault(key, {
                "city_id_a": key[0], "city_id_b": key[1],
                "service_weight": 0.0, "edge_count": 0,
            })
            rec["service_weight"] += calc.train_weight(r["train_code"])
            rec["edge_count"] += 1
    edge = pd.DataFrame(pair.values())
    if edge.empty:
        edge = pd.DataFrame(columns=["city_id_a", "city_id_b", "service_weight", "edge_count"])
    city_meta = station.groupby("city_id", as_index=False).agg(
        city=("city", "first"), province=("province", "first"), lon=("lon", "mean"), lat=("lat", "mean"),
        weighted_stops=("weighted_stops", "sum"), station_count=("station_name", "nunique"),
    )
    station.to_csv(node_cache, index=False, encoding="utf-8-sig")
    edge = edge.merge(city_meta[["city_id", "city", "province", "lon", "lat"]].rename(columns={"city_id": "city_id_a", "city": "city_a", "province": "province_a", "lon": "lon_a", "lat": "lat_a"}), on="city_id_a", how="left")
    edge = edge.merge(city_meta[["city_id", "city", "province", "lon", "lat"]].rename(columns={"city_id": "city_id_b", "city": "city_b", "province": "province_b", "lon": "lon_b", "lat": "lat_b"}), on="city_id_b", how="left")
    edge.to_csv(edge_cache, index=False, encoding="utf-8-sig")
    return station, edge


def build_city_metrics():
    city_rows, city_geoms, city_tree = load_city_geometries()
    cross = city_map_from_counties(city_rows, city_geoms, city_tree)
    gdp = city_gdp_from_grid(city_rows, city_geoms)
    grid = build_city_grid_plp(city_rows, city_geoms, city_tree)
    county = pd.read_csv(COUNTY_METRICS, dtype={"county_id": str})
    scen = pd.read_csv(SERVICE_SCEN, dtype={"county_id": str})
    station = pd.read_csv(STATION_SCORE, dtype={"county_id": str})
    hazard = pd.read_csv(COUNTY_HAZARD, dtype={"county_id": str})
    city_base = pd.DataFrame([{k: r[k] for k in ["city_id", "city", "province", "region", "urban_cluster", "lon", "lat"]} for r in city_rows])
    city_plp = grid.groupby("city_id", as_index=False).agg(
        railway_length_km=("railway_length_km", "sum"),
        plp_grid_yuan=("plp_yuan", "sum"),
        high_speed_km=("high_speed", "sum") if "high_speed" in grid.columns else ("railway_length_km", "sum"),
        electrified_conventional_km=("electrified_conventional", "sum") if "electrified_conventional" in grid.columns else ("railway_length_km", "sum"),
        conventional_km=("conventional", "sum") if "conventional" in grid.columns else ("railway_length_km", "sum"),
    )
    c2city = cross[["county_id", "city_id"]]
    county_city = county.merge(c2city, on="county_id", how="left")
    city_loss_potential = county_city.groupby("city_id", as_index=False).agg(
        slp_yuan=("slp", "sum"),
        ilp_yuan=("ilp", "sum"),
        service_km=("service_km", "sum"),
        weighted_stop_frequency=("weighted_stop_frequency", "sum"),
        unique_station_count=("unique_station_count", "sum"),
    )
    city_scen = scen.merge(c2city, on="county_id", how="left").groupby("city_id", as_index=False).agg(
        affected_leg_count=("affected_leg_count", "sum"),
        rerouted_leg_count=("rerouted_leg_count", "sum"),
        cancelled_leg_count=("cancelled_leg_count", "sum"),
        topological_cancelled_leg_count=("topological_cancelled_leg_count", "sum"),
        time_constraint_cancelled_leg_count=("time_constraint_cancelled_leg_count", "sum"),
        capacity_constraint_cancelled_leg_count=("capacity_constraint_cancelled_leg_count", "sum"),
        affected_passenger_km=("affected_passenger_km", "sum"),
        slp_passenger_km_loss=("slp_passenger_km_loss", "sum"),
        scenario_slp_yuan=("slp_yuan", "sum"),
        scenario_ilp_yuan=("ilp_yuan", "sum"),
    )
    city_station = station.merge(c2city, on="county_id", how="left").groupby("city_id", as_index=False).agg(
        station_service_score=("station_service_score", "sum"),
        max_station_score=("station_service_score", "max"),
    )
    city = city_base.merge(city_plp, on="city_id", how="left").merge(city_loss_potential, on="city_id", how="left")
    city = city.merge(city_scen, on="city_id", how="left").merge(city_station, on="city_id", how="left").merge(gdp[["city_id", "gdp_ssp245_2081_2100_usd2005yr"]], on="city_id", how="left")
    for col in city.columns:
        if col not in {"city_id", "city", "province", "region", "urban_cluster"}:
            if city[col].dtype.kind in "fcbi":
                city[col] = city[col].fillna(0.0)
    city["plp_yuan"] = city["plp_grid_yuan"].fillna(0)
    city["amplification_slp_plp"] = city["slp_yuan"] / city["plp_yuan"].replace(0, np.nan)
    city["amplification_ilp_plp"] = city["ilp_yuan"] / city["plp_yuan"].replace(0, np.nan)
    city["cancel_share"] = city["cancelled_leg_count"] / city["affected_leg_count"].replace(0, np.nan)
    city["reroute_share"] = city["rerouted_leg_count"] / city["affected_leg_count"].replace(0, np.nan)
    city["redundancy_index"] = np.clip(city["reroute_share"].fillna(0) * (1 - city["cancel_share"].fillna(0)), 0, 1)
    city["mismatch_slp_vs_plp"] = zscore_safe(np.log10(city["slp_yuan"].clip(lower=1))) - zscore_safe(np.log10(city["plp_yuan"].clip(lower=1)))
    city["mismatch_ilp_vs_plp"] = zscore_safe(np.log10(city["ilp_yuan"].clip(lower=1))) - zscore_safe(np.log10(city["plp_yuan"].clip(lower=1)))
    city["city_tier"] = pd.qcut(city["gdp_ssp245_2081_2100_usd2005yr"].rank(method="first"), q=[0, .25, .5, .75, .95, 1.0], labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    city.to_csv(OUT / "nature_cities_city_metrics.csv", index=False, encoding="utf-8-sig")

    hazard_city = hazard.merge(c2city, on="county_id", how="left")
    hazard_city = hazard_city.groupby(["city_id", "ssp", "ssp_file", "hazard"], as_index=False).agg(
        damage_rate=("damage_rate", "mean"),
        plp_yuan=("plp_yuan", "sum"),
        slp_yuan=("slp_yuan", "sum"),
        ilp_yuan=("ilp_yuan", "sum"),
    ).merge(city_base, on="city_id", how="left")
    hazard_city.to_csv(OUT / "nature_cities_city_hazard_losses.csv", index=False, encoding="utf-8-sig")
    return city_rows, city_geoms, city_tree, city, hazard_city, grid


def zscore_safe(s):
    arr = np.asarray(s, dtype=float)
    sd = np.nanstd(arr)
    if not np.isfinite(sd) or sd == 0:
        return np.zeros_like(arr)
    return (arr - np.nanmean(arr)) / sd


def draw_city_base(ax, city_rows, face="#f8f8f8", edge="#cccccc", lw=0.2):
    patches = []
    for r in city_rows:
        patches.extend(patches_for_geom(r["geometry"], simplify=0.04))
    pc = PatchCollection(patches, facecolor=face, edgecolor=edge, linewidth=lw, zorder=0)
    ax.add_collection(pc)
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def draw_city_choropleth(ax, city_rows, value_map, title, cmap_name, label=None, pct_bounds=(0, 5, 25, 50, 100)):
    patches, vals = [], []
    for r in city_rows:
        ps = patches_for_geom(r["geometry"], simplify=0.04)
        patches.extend(ps)
        vals.extend([value_map.get(str(r["city_id"]), np.nan)] * len(ps))
    arr = np.asarray(vals, dtype=float)
    pos = arr[np.isfinite(arr) & (arr > 0)]
    if len(pos):
        qs = np.nanpercentile(pos, pct_bounds)
        bounds = np.unique(qs)
        if len(bounds) < 5:
            mx = max(pos.max(), 1)
            bounds = np.array([0, mx * .05, mx * .25, mx * .50, mx])
    else:
        bounds = np.array([0, 1, 2, 3, 4], dtype=float)
    cmap = plt.get_cmap(cmap_name)
    discrete = ListedColormap([cmap(0.22), cmap(0.44), cmap(0.66), cmap(0.88)])
    discrete.set_bad("#eeeeee")
    masked = np.ma.masked_where(~np.isfinite(arr) | (arr <= 0), arr)
    pc = PatchCollection(patches, cmap=discrete, norm=BoundaryNorm(bounds, discrete.N, clip=True), edgecolor="#b5b5b5", linewidth=0.12)
    pc.set_array(masked)
    ax.add_collection(pc)
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=9, fontweight="bold")
    for s in ax.spines.values():
        s.set_visible(False)
    cbar = plt.colorbar(pc, ax=ax, fraction=0.025, pad=0.01)
    cbar.ax.tick_params(labelsize=6)
    if label:
        cbar.ax.set_ylabel(label, fontsize=7)
    return pc


def top_city_labels(ax, city, metric, n=8):
    top = city.nlargest(n, metric)
    for _, r in top.iterrows():
        ax.text(r["lon"], r["lat"], r["city"].replace("市", ""), fontsize=5.5, ha="center", va="center", zorder=5)


def fig1(city_rows, city, edge):
    fig = plt.figure(figsize=(12, 7.5), dpi=300)
    gs = fig.add_gridspec(2, 3, width_ratios=[1.4, 1.0, 1.0], height_ratios=[1, 1], wspace=0.25, hspace=0.28)
    ax = fig.add_subplot(gs[:, 0])
    draw_city_base(ax, city_rows)
    top_edges = edge.sort_values("service_weight", ascending=False).head(900).dropna(subset=["lon_a", "lat_a", "lon_b", "lat_b"])
    segs = [[(r.lon_a, r.lat_a), (r.lon_b, r.lat_b)] for r in top_edges.itertuples()]
    lw = 0.15 + 1.8 * np.sqrt(top_edges["service_weight"] / top_edges["service_weight"].max())
    lc = LineCollection(segs, colors="#3c78a8", linewidths=lw, alpha=0.18, zorder=1)
    ax.add_collection(lc)
    nodes = city[city["weighted_stop_frequency"] > 0].copy()
    ax.scatter(nodes["lon"], nodes["lat"], s=4 + 65 * np.sqrt(nodes["weighted_stop_frequency"] / max(nodes["weighted_stop_frequency"].max(), 1)), c="#d95f02", alpha=0.75, edgecolor="white", linewidth=0.25, zorder=2)
    top_city_labels(ax, city, "weighted_stop_frequency", 10)
    ax.set_title("a  China's intercity rail-service network", loc="left", fontsize=10, fontweight="bold")

    ax2 = fig.add_subplot(gs[0, 1:])
    ax2.axis("off")
    boxes = [
        (0.02, 0.62, "Climate hazards", "River flooding\nCoastal flooding\nLandslides", "#e8f1fb"),
        (0.28, 0.62, "Rail assets", "1-km rail grid\nreplacement cost\nsegment damage", "#eef6e8"),
        (0.54, 0.62, "Train services", "12306 timetable\nrerouting\ncapacity limits", "#fff3df"),
        (0.80, 0.62, "Cities", "accessibility loss\npassenger time loss\nurban inequality", "#fbe8ee"),
    ]
    for x, y, h, body, color in boxes:
        ax2.add_patch(Rectangle((x, y), 0.18, 0.24, facecolor=color, edgecolor="#555555", lw=0.7))
        ax2.text(x + 0.09, y + 0.17, h, ha="center", va="center", fontweight="bold")
        ax2.text(x + 0.09, y + 0.075, body, ha="center", va="center", fontsize=7)
    for x in [0.20, 0.46, 0.72]:
        ax2.add_patch(FancyArrowPatch((x, 0.74), (x + 0.07, 0.74), arrowstyle="-|>", mutation_scale=12, lw=1.0, color="#333333"))
    ax2.text(0.02, 0.35, "b  Rail-mediated urban climate-risk framework", fontweight="bold", fontsize=10)
    ax2.text(0.02, 0.23, "Bottom layer: 1-km rail grid exposure.  Narrative layer: city-level railway service and urban accessibility outcomes.", fontsize=8)
    ax2.text(0.02, 0.12, "PLP = physical rail-asset replacement loss; SLP = network-mediated service-function loss; ILP = passenger time-loss cost.", fontsize=8)

    ax3 = fig.add_subplot(gs[1, 1])
    degree = edge.groupby("city_id_a")["city_id_b"].nunique().add(edge.groupby("city_id_b")["city_id_a"].nunique(), fill_value=0)
    city = city.merge(degree.rename("degree"), left_on="city_id", right_index=True, how="left")
    city["degree"] = city["degree"].fillna(0)
    top = city.nlargest(20, "station_service_score").sort_values("station_service_score")
    ax3.barh(top["city"].str.replace("市", "", regex=False), top["station_service_score"], color="#74add1")
    ax3.set_title("c  Leading rail-service cities", loc="left", fontsize=10, fontweight="bold")
    ax3.set_xlabel("station service score")
    ax3.grid(axis="x", color="#e6e6e6", lw=0.6)

    ax4 = fig.add_subplot(gs[1, 2])
    typ = pd.qcut(city["station_service_score"].rank(method="first"), 4, labels=["Peripheral", "Corridor", "Regional hub", "National hub"])
    tmp = city.assign(typology=typ).groupby("typology", observed=False).agg(cities=("city", "count"), service=("station_service_score", "sum")).reset_index()
    ax4.bar(tmp["typology"].astype(str), tmp["service"] / tmp["service"].sum() * 100, color=["#d9d9d9", "#a6bddb", "#74a9cf", "#0570b0"])
    ax4.set_title("d  Service concentration by city role", loc="left", fontsize=10, fontweight="bold")
    ax4.set_ylabel("share of national station-service score (%)")
    ax4.tick_params(axis="x", rotation=25)
    ax4.grid(axis="y", color="#e6e6e6", lw=0.6)
    save_fig(fig, "fig1_rail_mediated_urban_framework")


def fig2(city_rows, city):
    fig = plt.figure(figsize=(12, 8), dpi=300)
    gs = fig.add_gridspec(2, 3, height_ratios=[1.15, 0.85], wspace=0.18, hspace=0.28)
    for i, (label, col, cmap) in enumerate([("PLP", "plp_yuan", "Blues"), ("SLP", "slp_yuan", "Greens"), ("ILP", "ilp_yuan", "Reds")]):
        ax = fig.add_subplot(gs[0, i])
        draw_city_choropleth(ax, city_rows, dict(zip(city["city_id"], city[col])), f"{chr(97+i)}  City-level {label}", cmap, "yuan")
        top_city_labels(ax, city, col, 8)
    ax4 = fig.add_subplot(gs[1, 0])
    shares = []
    for cluster, g in city.groupby("urban_cluster"):
        if cluster == "其他城市":
            continue
        shares.append({"cluster": cluster, "PLP": g["plp_yuan"].sum(), "SLP": g["slp_yuan"].sum(), "ILP": g["ilp_yuan"].sum()})
    sh = pd.DataFrame(shares)
    for c in ["PLP", "SLP", "ILP"]:
        sh[c] = sh[c] / max(city[c.lower() + "_yuan"].sum(), 1) * 100
    sh = sh.sort_values("SLP")
    y = np.arange(len(sh))
    ax4.barh(y - .22, sh["PLP"], height=.2, color="#9ecae1", label="PLP")
    ax4.barh(y, sh["SLP"], height=.2, color="#a1d99b", label="SLP")
    ax4.barh(y + .22, sh["ILP"], height=.2, color="#fcae91", label="ILP")
    ax4.set_yticks(y); ax4.set_yticklabels(sh["cluster"])
    ax4.set_xlabel("share of national loss potential (%)")
    ax4.set_title("d  Urban-cluster contributions", loc="left", fontsize=10, fontweight="bold")
    ax4.legend(frameon=False, fontsize=7)
    ax4.grid(axis="x", color="#e6e6e6", lw=0.6)
    ax5 = fig.add_subplot(gs[1, 1])
    x = np.log10(city["plp_yuan"].clip(lower=1))
    yv = np.log10(city["slp_yuan"].clip(lower=1))
    ax5.scatter(x, yv, s=16, c=city["region"].map(REGION_COLORS), alpha=0.75, edgecolor="white", lw=0.2)
    slope, intercept, r, p, _ = stats.linregress(x, yv)
    xx = np.linspace(x.min(), x.max(), 100)
    ax5.plot(xx, intercept + slope * xx, color="#333333", lw=1.0)
    ax5.set_xlabel("log10 PLP (yuan)")
    ax5.set_ylabel("log10 SLP (yuan)")
    ax5.set_title(f"e  Asset-service hotspot shift\nR={r:.2f}, p={p:.2g}", loc="left", fontsize=10, fontweight="bold")
    ax5.grid(color="#e6e6e6", lw=0.6)
    ax6 = fig.add_subplot(gs[1, 2])
    top = city.nlargest(20, "mismatch_slp_vs_plp").sort_values("mismatch_slp_vs_plp")
    ax6.barh(top["city"].str.replace("市", "", regex=False), top["mismatch_slp_vs_plp"], color="#2ca25f")
    ax6.set_title("f  Cities with high service loss\nrelative to local assets", loc="left", fontsize=10, fontweight="bold")
    ax6.set_xlabel("standardized SLP minus standardized PLP")
    ax6.grid(axis="x", color="#e6e6e6", lw=0.6)
    save_fig(fig, "fig2_city_loss_hotspot_shift")


def fig3(city):
    fig = plt.figure(figsize=(12, 7.5), dpi=300)
    gs = fig.add_gridspec(2, 3, wspace=0.30, hspace=0.35)
    ax = fig.add_subplot(gs[0, 0])
    ax.axis("off")
    pts = {"A": (0.08, 0.75), "B": (0.32, 0.75), "C": (0.58, 0.75), "D": (0.84, 0.75), "E": (0.45, 0.35), "F": (0.70, 0.35)}
    for a, b, color, lw in [("A", "B", "#333", 2), ("B", "C", "#d73027", 3), ("C", "D", "#333", 2), ("B", "E", "#4575b4", 2), ("E", "F", "#4575b4", 2), ("F", "D", "#4575b4", 2)]:
        ax.plot([pts[a][0], pts[b][0]], [pts[a][1], pts[b][1]], color=color, lw=lw)
    for n, (x, y) in pts.items():
        ax.add_patch(Circle((x, y), 0.045, facecolor="white", edgecolor="#333", lw=1))
        ax.text(x, y, n, ha="center", va="center", fontweight="bold")
    ax.text(0.32, 0.93, "failed segment", color="#d73027", fontweight="bold")
    ax.text(0.40, 0.18, "alternative path accepted only if it satisfies\nconnectivity, travel-time and residual-capacity constraints", ha="center")
    ax.set_title("a  Toy city network: direct failure to service loss", loc="left", fontsize=10, fontweight="bold")

    ax2 = fig.add_subplot(gs[0, 1])
    totals = city[["rerouted_leg_count", "topological_cancelled_leg_count", "time_constraint_cancelled_leg_count", "capacity_constraint_cancelled_leg_count"]].sum()
    labels = ["rerouted", "topological\ncancelled", "time\ncancelled", "capacity\ncancelled"]
    ax2.pie(totals, labels=labels, autopct="%1.0f%%", startangle=90, colors=["#74add1", "#d73027", "#fdae61", "#abd9e9"], textprops={"fontsize": 7})
    ax2.set_title("b  Decomposition of affected services", loc="left", fontsize=10, fontweight="bold")

    ax3 = fig.add_subplot(gs[0, 2])
    x = city["redundancy_index"].fillna(0)
    y = np.log10(city["slp_yuan"].clip(lower=1))
    ax3.scatter(x, y, s=18, c="#66c2a5", alpha=0.75, edgecolor="white", lw=0.2)
    if x.nunique() > 2:
        r, p = stats.pearsonr(x, y)
    else:
        r, p = np.nan, np.nan
    ax3.set_xlabel("rerouting redundancy index")
    ax3.set_ylabel("log10 SLP (yuan)")
    ax3.set_title(f"c  Redundancy constrains systemic loss\nR={r:.2f}, p={p:.2g}", loc="left", fontsize=10, fontweight="bold")
    ax3.grid(color="#e6e6e6", lw=0.6)

    ax4 = fig.add_subplot(gs[1, 0])
    x = np.log10(city["plp_yuan"].clip(lower=1))
    y = np.log10((city["slp_yuan"] / city["plp_yuan"].replace(0, np.nan)).replace([np.inf, -np.inf], np.nan).fillna(0).clip(lower=1e-8))
    ax4.scatter(x, y, s=18, c=city["region"].map(REGION_COLORS), alpha=0.75, edgecolor="white", lw=0.2)
    ax4.set_xlabel("log10 PLP (yuan)")
    ax4.set_ylabel("log10 SLP/PLP")
    ax4.set_title("d  Cascading amplification is uneven", loc="left", fontsize=10, fontweight="bold")
    ax4.grid(color="#e6e6e6", lw=0.6)

    ax5 = fig.add_subplot(gs[1, 1])
    top = city.nlargest(20, "cancelled_leg_count").sort_values("cancelled_leg_count")
    ax5.barh(top["city"].str.replace("市", "", regex=False), top["rerouted_leg_count"], color="#74add1", label="rerouted")
    ax5.barh(top["city"].str.replace("市", "", regex=False), top["cancelled_leg_count"], left=top["rerouted_leg_count"], color="#f46d43", label="cancelled")
    ax5.set_title("e  Leading cities by affected services", loc="left", fontsize=10, fontweight="bold")
    ax5.set_xlabel("affected train legs")
    ax5.legend(frameon=False, fontsize=7)
    ax5.grid(axis="x", color="#e6e6e6", lw=0.6)

    ax6 = fig.add_subplot(gs[1, 2])
    sens = pd.read_csv(BASE / "outputs" / "plp_slp_ilp_county" / "service_flow_sensitivity_scenarios.csv")
    if {"spare_capacity_factor", "reroute_time_threshold", "national_slp_yuan", "national_ilp_yuan"}.issubset(sens.columns):
        for key, g in sens.groupby("reroute_time_threshold"):
            ax6.plot(g["spare_capacity_factor"], g["national_slp_yuan"] / 1e9, marker="o", label=f"time≤{key}x")
        ax6.set_xlabel("spare-capacity factor")
        ax6.set_ylabel("national SLP (billion RMB)")
        ax6.legend(frameon=False, fontsize=7)
    else:
        ax6.text(0.1, 0.5, "Sensitivity file available\nfor SLP/ILP audit", transform=ax6.transAxes)
    ax6.set_title("f  Capacity-rerouting sensitivity", loc="left", fontsize=10, fontweight="bold")
    ax6.grid(color="#e6e6e6", lw=0.6)
    save_fig(fig, "fig3_rerouting_cascading_mechanism")


def fig4(city, hazard_city):
    ssp = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    fig = plt.figure(figsize=(12, 8), dpi=300)
    gs = fig.add_gridspec(3, 4, width_ratios=[0.8, 1, 1, 1], wspace=0.35, hspace=0.42)
    letters = list("abcdefghijkl")
    idx = 0
    for r, hazard in enumerate(HAZARDS):
        subh = ssp[ssp["hazard"] == hazard]
        merged = city[["city_id", "gdp_ssp245_2081_2100_usd2005yr", "city_tier"]].merge(subh[["city_id", "damage_rate", "plp_yuan", "slp_yuan", "ilp_yuan"]], on="city_id", how="left").fillna(0)
        ax = fig.add_subplot(gs[r, 0])
        no = np.log10(merged.loc[merged.damage_rate <= 0, "gdp_ssp245_2081_2100_usd2005yr"].clip(lower=1))
        yes = np.log10(merged.loc[merged.damage_rate > 0, "gdp_ssp245_2081_2100_usd2005yr"].clip(lower=1))
        parts = ax.violinplot([no, yes], positions=[0, 1], widths=.75, showextrema=False)
        for body, color in zip(parts["bodies"], ["#f4a582", "#5ab4ac"]):
            body.set_facecolor(color); body.set_edgecolor("#333"); body.set_alpha(.85); body.set_linewidth(.5)
        ax.boxplot([no, yes], positions=[0, 1], widths=.22, showfliers=False, patch_artist=True,
                   boxprops=dict(facecolor="white", color="#555", lw=.6), medianprops=dict(color="#333", lw=.7))
        ax.set_xticks([0, 1]); ax.set_xticklabels(["Without", "With"], fontsize=7)
        ax.set_ylabel("log10 GDP")
        ax.set_title(("Hazard" if r == 0 else ""), fontsize=10, fontweight="bold")
        ax.text(-0.52, .5, hazard, transform=ax.transAxes, rotation=90, ha="center", va="center", fontweight="bold")
        ax.text(-0.15, 1.03, letters[idx], transform=ax.transAxes, fontweight="bold"); idx += 1
        for c, (name, col, color) in enumerate(METRICS, start=1):
            ax = fig.add_subplot(gs[r, c])
            x = merged["gdp_ssp245_2081_2100_usd2005yr"].to_numpy(float)
            y = merged[col].to_numpy(float) / 1e9
            mask = (x > 0) & (y > 1e-9)
            ax.scatter(x[mask], y[mask], s=16, color=color, alpha=.65, edgecolor="white", lw=.2)
            ax.set_xscale("log"); ax.set_yscale("log")
            if mask.sum() > 3:
                lx, ly = np.log10(x[mask]), np.log10(y[mask])
                slope, intercept, rr, pp, _ = stats.linregress(lx, ly)
                xx = np.linspace(lx.min(), lx.max(), 100)
                ax.plot(10**xx, 10**(intercept + slope * xx), color="#2166ac", lw=1.2)
                lab = f"R={rr:.2f}, p<0.01" if pp < .01 else f"R={rr:.2f}, p={pp:.2f}"
                ax.text(.06, .08, lab, transform=ax.transAxes, fontsize=8)
            ax.grid(color="#e6e6e6", lw=.55)
            ax.set_xlabel("GDP")
            ax.set_ylabel("Loss")
            if r == 0:
                ax.set_title(name, fontsize=10, fontweight="bold")
            ax.text(-0.15, 1.03, letters[idx], transform=ax.transAxes, fontweight="bold"); idx += 1
    save_fig(fig, "fig4_city_socioeconomic_inequality")


def fig5(city_rows, city, hazard_city):
    d = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    wide = d.pivot_table(index="city_id", columns="hazard", values="ilp_yuan", aggfunc="sum").fillna(0)
    for h in HAZARDS:
        if h not in wide.columns:
            wide[h] = 0
    dom = wide[HAZARDS].idxmax(axis=1)
    total = wide[HAZARDS].sum(axis=1)
    dom_ratio = wide[HAZARDS].max(axis=1) / total.replace(0, np.nan)
    city = city.merge(dom.rename("dominant_ilp_hazard"), left_on="city_id", right_index=True, how="left")
    city = city.merge(dom_ratio.rename("dominance_ratio"), left_on="city_id", right_index=True, how="left")
    fig = plt.figure(figsize=(12, 8), dpi=300)
    gs = fig.add_gridspec(2, 3, wspace=0.25, hspace=0.32)
    ax = fig.add_subplot(gs[:, 0])
    color_map = {"River flooding": "#2b8cbe", "Coastal flooding": "#8856a7", "Landslides": "#31a354"}
    patches, colors = [], []
    dom_map = dict(zip(city["city_id"], city["dominant_ilp_hazard"]))
    for r in city_rows:
        ps = patches_for_geom(r["geometry"], simplify=0.04)
        patches.extend(ps)
        colors.extend([color_map.get(dom_map.get(r["city_id"]), "#eeeeee")] * len(ps))
    pc = PatchCollection(patches, facecolor=colors, edgecolor="#b5b5b5", linewidth=.12)
    ax.add_collection(pc); ax.set_xlim(73, 135.5); ax.set_ylim(18, 54.8); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("a  Dominant hazard for city-level ILP", loc="left", fontsize=10, fontweight="bold")
    ax.legend([Line2D([0], [0], marker="s", color="none", markerfacecolor=v, markersize=8) for v in color_map.values()], list(color_map), frameon=False, loc="lower left", fontsize=7)
    for s in ax.spines.values(): s.set_visible(False)

    ax2 = fig.add_subplot(gs[0, 1])
    city["asset_exposure_z"] = zscore_safe(np.log10(city["plp_yuan"].clip(lower=1)))
    city["service_criticality_z"] = zscore_safe(np.log10(city["ilp_yuan"].clip(lower=1)))
    ax2.axhline(0, color="#999", lw=.8); ax2.axvline(0, color="#999", lw=.8)
    ax2.scatter(city["asset_exposure_z"], city["service_criticality_z"], s=18, c=city["region"].map(REGION_COLORS), alpha=.75, edgecolor="white", lw=.2)
    ax2.text(-2.5, 2.2, "Improve redundancy", fontsize=8, fontweight="bold")
    ax2.text(1.0, 2.2, "Protect critical corridors", fontsize=8, fontweight="bold")
    ax2.text(1.0, -2.2, "Harden exposed assets", fontsize=8, fontweight="bold")
    ax2.text(-2.5, -2.2, "Monitor", fontsize=8, fontweight="bold")
    ax2.set_xlabel("physical rail-asset exposure")
    ax2.set_ylabel("urban service criticality")
    ax2.set_title("b  Adaptation priority matrix", loc="left", fontsize=10, fontweight="bold")
    ax2.grid(color="#e6e6e6", lw=.55)

    ax3 = fig.add_subplot(gs[0, 2])
    pr = []
    for cluster, g in city.groupby("urban_cluster"):
        if cluster == "其他城市":
            continue
        xhi = g["asset_exposure_z"] > 0
        yhi = g["service_criticality_z"] > 0
        pr.append({
            "cluster": cluster,
            "Protect critical corridors": int((xhi & yhi).sum()),
            "Improve redundancy": int((~xhi & yhi).sum()),
            "Harden assets": int((xhi & ~yhi).sum()),
            "Monitor": int((~xhi & ~yhi).sum()),
        })
    pr = pd.DataFrame(pr).set_index("cluster")
    pr_pct = pr.div(pr.sum(axis=1), axis=0) * 100
    pr_pct[["Protect critical corridors", "Improve redundancy", "Harden assets", "Monitor"]].plot(kind="bar", stacked=True, ax=ax3, color=["#d73027", "#4575b4", "#fdae61", "#d9d9d9"], width=.75)
    ax3.set_title("c  Adaptation portfolio by urban cluster", loc="left", fontsize=10, fontweight="bold")
    ax3.set_ylabel("share of cities (%)")
    ax3.tick_params(axis="x", rotation=35)
    ax3.legend(frameon=False, fontsize=6, loc="upper left")
    ax3.grid(axis="y", color="#e6e6e6", lw=.55)

    ax4 = fig.add_subplot(gs[1, 1])
    top = city.nlargest(20, "service_criticality_z").sort_values("service_criticality_z")
    ax4.barh(top["city"].str.replace("市", "", regex=False), top["service_criticality_z"], color="#d73027")
    ax4.set_title("d  Highest service-critical cities", loc="left", fontsize=10, fontweight="bold")
    ax4.set_xlabel("standardized ILP")
    ax4.grid(axis="x", color="#e6e6e6", lw=.55)

    ax5 = fig.add_subplot(gs[1, 2])
    top = city.nlargest(20, "dominance_ratio").sort_values("dominance_ratio")
    ax5.barh(top["city"].str.replace("市", "", regex=False), top["dominance_ratio"] * 100, color=top["dominant_ilp_hazard"].map(color_map))
    ax5.set_title("e  Single-hazard dominance", loc="left", fontsize=10, fontweight="bold")
    ax5.set_xlabel("dominant hazard share of ILP (%)")
    ax5.grid(axis="x", color="#e6e6e6", lw=.55)
    save_fig(fig, "fig5_multihazard_adaptation_priorities")
    city.to_csv(OUT / "nature_cities_city_adaptation_priority.csv", index=False, encoding="utf-8-sig")


def save_fig(fig, stem):
    fig.savefig(OUT / f"{stem}.png", dpi=300)
    fig.savefig(OUT / f"{stem}.pdf")
    plt.close(fig)


def write_method_note():
    txt = """# Nature Cities city-level figure package

This package reframes the railway-risk analysis as rail-mediated urban climate vulnerability.

Spatial units:
- Bottom calculation layer: OSM railway segments are assigned to approximate 1-km grid cells using segment midpoints and then intersected with the supplied city boundary shapefile.
- Narrative layer: all main indicators are aggregated to city level using `/ForRailway/Data/shapefile/GS2020/city.shp`.

Indicators:
- PLP is recomputed from OSM railway geometry and the revised 2025 replacement-cost model at the 1-km rail-grid layer, then aggregated to cities.
- SLP and ILP use the revised capacity-constrained service-flow outputs and are mapped from failed counties to cities through a county-centroid to city-boundary crosswalk.
- Hazard-specific city losses are aggregated from the county hazard-loss table used for Fig. 3. The source loss values remain in yuan.
- SSP2 gridded GDP, averaged over 2090 and 2100, is used as city GDP under SSP245 late-21st-century conditions.

Interpretation:
- The figures are designed as Nature Cities manuscript main-figure candidates: framework/network, urban hotspot shift, rerouting and cascading mechanism, socioeconomic inequality, and adaptation priority.
"""
    (OUT / "nature_cities_figure_methods.md").write_text(txt, encoding="utf-8")


def package_outputs():
    with zipfile.ZipFile(OUT / "nature_cities_main_figures_outputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in OUT.glob("*"):
            if p.name.endswith(".zip"):
                continue
            z.write(p, arcname=p.name)


def main():
    setup_style()
    city_rows, city_geoms, city_tree, city, hazard_city, grid = build_city_metrics()
    station, edge = build_station_network(city_rows, city_geoms, city_tree)
    fig1(city_rows, city, edge)
    fig2(city_rows, city)
    fig3(city)
    fig4(city, hazard_city)
    fig5(city_rows, city, hazard_city)
    write_method_note()
    package_outputs()
    print(f"Nature Cities figure package written to {OUT}")


if __name__ == "__main__":
    main()
