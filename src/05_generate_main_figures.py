from pathlib import Path
import importlib.util
import shutil
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle, Polygon as MplPolygon
from matplotlib.text import Text
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats

try:
    from adjustText import adjust_text
except Exception:
    adjust_text = None

try:
    from pypinyin import lazy_pinyin
except Exception:
    lazy_pinyin = None


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
SRC_OUT = BASE / "outputs" / "nature_cities_city_figures"
OUT = BASE / "outputs" / "nature_cities_city_figures_v2"
OUT.mkdir(parents=True, exist_ok=True)
FIG1_POP = BASE / "outputs" / "nature_cities_fig1_service_only_en" / "city_population_2025_ssp2_rcp45.csv"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v1 = load_module("nature_city_v1", BASE / "work" / "generate_nature_cities_main_figures.py")
try:
    fig1_service = load_module("fig1_service_only", BASE / "work" / "redesign_fig1_service_only_english.py")
except Exception:
    fig1_service = None
try:
    fig2_latest = load_module("fig2_nature_cities_v3", BASE / "work" / "redesign_fig2_nature_cities_v3.py")
except Exception:
    fig2_latest = None

REGION_COLORS = {
    "North China": "#77c8c2", "Northeast": "#9d95c9", "East China": "#6fa8dc",
    "Central China": "#e97873", "South China": "#f3ae5f", "Southwest": "#9cc96b",
    "Northwest": "#e7a6c8", "Other": "#cfcfcf",
}
HAZARD_COLORS = {"River flooding": "#2b8cbe", "Coastal flooding": "#8c6bb1", "Landslides": "#31a354"}
SERVICE_COLOR = "#087f5b"
SERVICE_LIGHT = "#74c7b8"
LINK_COLOR = "#2b6cb0"
METRIC_META = {
    "PLP": ("plp_yuan", "#2c7fb8", "physical rail-asset\nreplacement loss"),
    "SLP": ("slp_yuan", "#41ab5d", "network-mediated\nservice-function loss"),
    "ILP": ("ilp_yuan", "#d95f0e", "passenger time-loss\ncost"),
}

CITY_EN = {
    "北京": "Beijing", "天津": "Tianjin", "上海": "Shanghai", "重庆": "Chongqing",
    "广州": "Guangzhou", "深圳": "Shenzhen", "东莞": "Dongguan", "佛山": "Foshan",
    "惠州": "Huizhou", "肇庆": "Zhaoqing", "长沙": "Changsha", "湘潭": "Xiangtan",
    "郑州": "Zhengzhou", "苏州": "Suzhou", "镇江": "Zhenjiang", "常州": "Changzhou",
    "保定": "Baoding", "成都": "Chengdu", "杭州": "Hangzhou", "无锡": "Wuxi",
    "哈尔滨": "Harbin", "合肥": "Hefei", "武汉": "Wuhan", "福州": "Fuzhou",
    "秦皇岛": "Qinhuangdao", "葫芦岛": "Huludao", "漳州": "Zhangzhou",
    "青岛": "Qingdao", "南宁": "Nanning", "德州": "Dezhou", "长春": "Changchun",
    "西安": "Xi'an", "信阳": "Xinyang", "金华": "Jinhua", "沈阳": "Shenyang",
    "三门峡": "Sanmenxia", "廊坊": "Langfang", "滁州": "Chuzhou",
    "吉安": "Ji'an", "驻马店": "Zhumadian", "汉中": "Hanzhong",
    "汕尾": "Shanwei", "天水": "Tianshui", "鹤壁": "Hebi", "郴州": "Chenzhou",
    "荆州": "Jingzhou", "蚌埠": "Bengbu", "泸州": "Luzhou",
    "三明": "Sanming", "安康": "Ankang", "晋中": "Jinzhong",
    "怀化": "Huaihua", "温州": "Wenzhou",
    "南昌": "Nanchang", "孝感": "Xiaogan",
    "沧州": "Cangzhou", "漯河": "Luohe", "四平": "Siping",
    "许昌": "Xuchang", "贺州": "Hezhou", "邢台": "Xingtai",
    "盘锦": "Panjin", "淮南": "Huainan", "淄博": "Zibo",
    "莆田": "Putian", "亳州": "Bozhou", "洛阳": "Luoyang",
    "绵阳": "Mianyang", "遵义": "Zunyi", "长沙": "Changsha",
    "上饶": "Shangrao", "嘉兴": "Jiaxing", "定安": "Ding'an",
    "绍兴": "Shaoxing", "台州": "Taizhou", "泰州": "Taizhou",
    "连云港": "Lianyungang", "丽水": "Lishui", "宣城": "Xuancheng",
    "兰州": "Lanzhou", "黔南": "Qiannan", "黔东南": "Qiandongnan", "恩施": "Enshi",
    "白沙黎族": "Baisha", "白沙黎族自治": "Baisha",
    "陵水黎族": "Lingshui", "陵水黎族自治": "Lingshui", "天门": "Tianmen",
}


def city_en(name, city_id=None):
    s = str(name)
    if "自治州" in s or "自治县" in s:
        s = s.split("自治")[0]
        for ethnic in ["布依族苗族", "土家族苗族", "苗族侗族", "黎族", "苗族", "彝族", "藏族", "蒙古族", "回族", "壮族"]:
            s = s.replace(ethnic, "")
    for suffix in ["特别行政区", "自治州", "自治县", "地区", "林区", "盟", "市", "县"]:
        s = s.replace(suffix, "")
    if s in CITY_EN:
        return CITY_EN[s]
    if lazy_pinyin is not None and any("\u4e00" <= ch <= "\u9fff" for ch in s):
        return "".join(lazy_pinyin(s)).title()
    return f"City {city_id}" if city_id is not None else s


def fig1_population_sizes(pop):
    bins = [0, 1e5, 1e6, 1e7, np.inf]
    size_levels = np.array([1.8, 3.4, 7.2, 20.0], dtype=float)
    cls = pd.cut(pd.Series(pop).fillna(0).clip(lower=0), bins=bins,
                 labels=False, include_lowest=True).fillna(0).astype(int)
    return size_levels[cls.to_numpy()]


def setup():
    v1.setup_style()
    plt.rcParams.update({
        "font.size": 7.5,
        "axes.titlesize": 8.5,
        "axes.labelsize": 7.5,
        "xtick.labelsize": 6.5,
        "ytick.labelsize": 6.5,
        "legend.fontsize": 6.5,
        "figure.dpi": 300,
    })


def data():
    city_rows, city_geoms, city_tree = v1.load_city_geometries()
    city = pd.read_csv(SRC_OUT / "nature_cities_city_metrics.csv", dtype={"city_id": str})
    if FIG1_POP.exists():
        pop = pd.read_csv(FIG1_POP, dtype={"city_id": str})
        city = city.merge(pop[["city_id", "population_2025"]], on="city_id", how="left")
    city_hazard = pd.read_csv(SRC_OUT / "nature_cities_city_hazard_losses.csv", dtype={"city_id": str})
    grid = pd.read_csv(SRC_OUT / "rail_1km_grid_city_plp.csv", dtype={"city_id": str, "grid_id": str})
    edge = pd.read_csv(SRC_OUT / "city_train_service_edges.csv", dtype={"city_id_a": str, "city_id_b": str})
    priority = pd.read_csv(SRC_OUT / "nature_cities_city_adaptation_priority.csv", dtype={"city_id": str})
    return city_rows, city_geoms, city, city_hazard, grid, edge, priority


def inverse_original_flood_damage(damage_rate):
    """Recover the effective flood depth implied by the original piecewise curve."""
    damage = np.asarray(damage_rate, dtype=float)
    xp = np.array([0, 0.5, 1, 1.5, 2, 3, 4, 5], dtype=float)
    fp = np.array([0, 0.25, 0.42, 0.55, 0.65, 0.80, 0.90, 1.0], dtype=float)
    return np.interp(np.clip(damage, 0, 1), fp, xp, left=0, right=5)


def railway_threshold_flood_damage(effective_depth):
    """Railway-oriented depth-damage curve after adaptation-standard subtraction."""
    depth = np.asarray(effective_depth, dtype=float)
    xp = np.array([0, 0.25, 0.5, 1.5, 3.0, 5.0], dtype=float)
    fp = np.array([0, 0.00, 0.05, 0.30, 0.80, 1.0], dtype=float)
    return np.interp(np.clip(depth, 0, None), xp, fp, left=0, right=1)


def jiang2023_cluster_flood_benchmarks():
    """Mean inundated urban-land proportions from Jiang et al. 2023 Nat. Portfolio data."""
    path = BASE / "data" / "external_flood" / "jiang2023_zenodo" / "Inundated proportion.xlsx"
    if not path.exists():
        return {}
    df = pd.read_excel(path, header=[0, 1])
    scenario_col = df.columns[0]
    out = {}
    ssp_warming = {"ssp245": "2.5", "ssp585": "3.0"}
    cluster_map = {
        "Beijing-Tianjin-Hebei": "京津冀",
        "Central Plain": "中原",
        "Yangtze River Delta": "长三角",
        "Triangle of Central China": "长江中游",
        "Chengdu-Chongqing": "成渝",
        "Pearl River Delta": "珠三角",
        "All": "__fallback_mean__",
    }
    for ssp_file, warming in ssp_warming.items():
        sub = df[df[scenario_col].astype(str).str.contains(warming, regex=False, na=False)]
        if sub.empty:
            continue
        out[ssp_file] = {}
        for source_name, local_name in cluster_map.items():
            vals = []
            for col in df.columns:
                if col[0] == source_name and str(col[1]) in {"Po", "Pnew", "Inundated proportion of original urban land (Po)", "Inundated proportion of newly-built urban land (Pnew)"}:
                    vals.extend(pd.to_numeric(sub[col], errors="coerce").dropna().tolist())
            if vals:
                out[ssp_file][local_name] = float(np.nanmean(vals)) / 100.0
    return out


def calibrate_river_by_jiang2023_clusters(river_city):
    """Calibrate river-flood rates to Jiang et al. 2023 while preserving city contrasts.

    Jiang et al. report future fluvial inundation proportions for China's major
    urban agglomerations, not individual prefectures. Cities inside a reported
    agglomeration therefore use that agglomeration benchmark; the remaining
    cities use the all-agglomeration mean. Within each calibration group we use a
    common multiplicative factor on the existing non-zero railway flood rates.
    Zero-rate cities remain zero so the calibrated field preserves the spatial
    footprint implied by the railway-threshold flood overlay, while Jiang et al.
    controls the intensity of affected cities by urban agglomeration.
    """
    benchmarks = jiang2023_cluster_flood_benchmarks()
    if not benchmarks or "urban_cluster" not in river_city.columns:
        return river_city
    group_rows = []
    city_rows = []
    out = river_city.copy()

    metrics_path = SRC_OUT / "nature_cities_city_metrics.csv"
    if metrics_path.exists():
        city_metrics = pd.read_csv(metrics_path, dtype={"city_id": str})
        keep = [c for c in ["city_id", "railway_length_km", "station_service_score"] if c in city_metrics.columns]
        out = out.merge(city_metrics[keep], on="city_id", how="left")
    for col in ["railway_length_km", "station_service_score"]:
        if col not in out.columns:
            out[col] = np.nan

    def apply_group_calibration(mask, target, group_label, basis_label, ssp_label):
        pre_rate = out.loc[mask, "damage_rate"].fillna(0).clip(lower=0, upper=1).copy()
        if pre_rate.empty:
            return
        current = float(pre_rate.mean())
        if not np.isfinite(current):
            return
        target = float(np.clip(target, 0, 1))
        active = pre_rate.to_numpy(float) > 0
        active_mean = float(pre_rate[pre_rate > 0].mean()) if active.any() else 0.0
        scaling_factor = target / active_mean if active_mean > 0 else np.nan
        # Keep zero-rate cities zero; this avoids turning an urban-agglomeration
        # benchmark into a blanket exposure map and preserves the city-level
        # railway-flood overlay footprint.
        new_rate = pre_rate.to_numpy(float).copy()
        if active_mean > 0:
            new_rate[active] = np.clip(new_rate[active] * scaling_factor, 0, 1)
        weight_min = np.nan
        weight_max = np.nan
        out.loc[mask, "damage_rate"] = new_rate
        for base_col, loss_col in [("base_plp", "plp_yuan"), ("base_slp", "slp_yuan"), ("base_ilp", "ilp_yuan")]:
            if base_col in out.columns:
                out.loc[mask, loss_col] = out.loc[mask, base_col].fillna(0).to_numpy(float) * new_rate
            else:
                factor = np.divide(new_rate, pre_rate.replace(0, np.nan).to_numpy(float))
                factor = np.where(np.isfinite(factor), factor, 0.0)
                out.loc[mask, loss_col] = out.loc[mask, loss_col].fillna(0).to_numpy(float) * factor
        post = out.loc[mask, "damage_rate"]
        group_rows.append({
            "ssp_file": ssp_label,
            "urban_cluster": group_label,
            "jiang2023_target_mean_inundated_urban_land_share": float(target),
            "pre_calibration_mean_railway_damage_rate": current,
            "pre_calibration_mean_positive_railway_damage_rate": active_mean,
            "post_calibration_mean_railway_damage_rate": float(post.mean()),
            "post_calibration_mean_positive_railway_damage_rate": float(post[post > 0].mean()) if (post > 0).any() else 0.0,
            "multiplicative_scaling_factor": scaling_factor,
            "local_exposure_weight_min": weight_min,
            "local_exposure_weight_max": weight_max,
            "pre_calibration_cv": float(pre_rate.std() / pre_rate.mean()) if pre_rate.mean() > 0 else np.nan,
            "post_calibration_cv": float(post.std() / post.mean()) if post.mean() > 0 else np.nan,
            "n_cities": int(mask.sum()),
            "n_positive_cities": int(active.sum()),
            "calibration_basis": basis_label,
        })
        audit = out.loc[mask, [
            "city_id", "city", "province", "urban_cluster", "damage_rate",
            "plp_yuan", "slp_yuan", "ilp_yuan", "railway_length_km", "station_service_score"
        ]].copy()
        audit["ssp_file"] = ssp_label
        audit["calibration_group"] = group_label
        audit["calibration_basis"] = basis_label
        audit["jiang2023_target_mean_inundated_urban_land_share"] = float(target)
        audit["pre_calibration_damage_rate"] = pre_rate.to_numpy(float)
        audit["post_calibration_damage_rate"] = audit["damage_rate"].to_numpy(float)
        audit["city_scaling_factor"] = np.divide(
            audit["post_calibration_damage_rate"].to_numpy(float),
            audit["pre_calibration_damage_rate"].replace(0, np.nan).to_numpy(float),
        )
        audit["city_scaling_factor"] = audit["city_scaling_factor"].replace([np.inf, -np.inf], np.nan)
        city_rows.extend(audit.to_dict("records"))

    for ssp_file, cluster_targets in benchmarks.items():
        ssp_mask = out["ssp_file"] == ssp_file
        fallback_target = cluster_targets.get("__fallback_mean__")
        data_clusters = {k: v for k, v in cluster_targets.items() if k != "__fallback_mean__"}
        for cluster, target in data_clusters.items():
            cluster_mask = ssp_mask & (out["urban_cluster"] == cluster)
            if not cluster_mask.any():
                continue
            apply_group_calibration(
                cluster_mask,
                target,
                cluster,
                "Jiang et al. 2023 urban-agglomeration inundated urban-land benchmark",
                ssp_file,
            )
        if fallback_target is not None:
            other_mask = ssp_mask & (~out["urban_cluster"].isin(data_clusters.keys()))
            if other_mask.any():
                apply_group_calibration(
                    other_mask,
                    fallback_target,
                    "Other cities",
                    "Jiang et al. 2023 all-agglomeration mean benchmark",
                    ssp_file,
                )
    if group_rows:
        pd.DataFrame(group_rows).to_csv(
            OUT / "jiang2023_river_flood_cluster_calibration.csv",
            index=False,
            encoding="utf-8-sig",
        )
    if city_rows:
        pd.DataFrame(city_rows).to_csv(
            OUT / "jiang2023_river_flood_city_calibration.csv",
            index=False,
            encoding="utf-8-sig",
        )
    return out


def rogers2025_coastal_benchmarks():
    """City-name benchmarks from Rogers & Hacker 2025 coastal-flood admin table."""
    path = BASE / "data" / "external_flood" / "rogers_hacker_2025" / "all_coastalFlood_depth100yr_ssp245_2100_v2.csv"
    if not path.exists():
        return pd.DataFrame(), np.nan
    try:
        from pypinyin import lazy_pinyin
    except Exception:
        return pd.DataFrame(), np.nan
    dat = pd.read_csv(path)
    cn = dat[dat["country"].eq("China")].copy()
    cn["shape_key"] = cn["shapeName"].fillna("").str.lower().str.replace(r"[^a-z]", "", regex=True)
    cn["rogers_target"] = pd.to_numeric(cn["gdp_fraction_inundated"], errors="coerce").fillna(0).clip(0, 1)
    cn["rogers_area_fraction"] = pd.to_numeric(cn["area_fraction_inundated"], errors="coerce").fillna(0).clip(0, 1)
    cn["rogers_depth"] = pd.to_numeric(cn["average_flood_depth"], errors="coerce").fillna(0).clip(lower=0)
    bench = cn[cn["shape_key"] != ""].groupby("shape_key", as_index=False).agg(
        rogers_target=("rogers_target", "max"),
        rogers_area_fraction=("rogers_area_fraction", "max"),
        rogers_depth=("rogers_depth", "max"),
        rogers_shape=("shapeName", "first"),
    )
    positive_mean = float(cn.loc[cn["rogers_target"] > 0, "rogers_target"].mean())

    def city_base(name):
        s = str(name)
        for suffix in ["特别行政区", "自治州", "地区", "市", "县"]:
            s = s.replace(suffix, "")
        return s

    def to_shape_key(name):
        return "".join(lazy_pinyin(city_base(name))).lower() + "shi"

    bench.attrs["city_to_shape_key"] = to_shape_key
    return bench, positive_mean


def calibrate_coastal_by_rogers2025(city_hazard):
    """Partially calibrate SSP245 coastal flooding using Rogers & Hacker 2025."""
    bench, fallback = rogers2025_coastal_benchmarks()
    if bench.empty or not np.isfinite(fallback):
        return city_hazard.copy()
    to_shape_key = bench.attrs.get("city_to_shape_key")
    out = city_hazard.copy()
    mask = (out["hazard"] == "Coastal flooding") & (out["ssp_file"] == "ssp245")
    if not mask.any():
        return out
    coastal = out.loc[mask].copy()
    coastal["shape_key"] = coastal["city"].map(to_shape_key)
    coastal = coastal.merge(bench, on="shape_key", how="left")
    coastal["calibration_basis"] = np.where(
        coastal["rogers_target"].notna(),
        "Rogers & Hacker 2025 city ADM2 benchmark",
        "Rogers & Hacker 2025 China positive ADM2 mean",
    )
    coastal["target_damage_rate"] = coastal["rogers_target"].fillna(fallback).clip(0, 1)

    original = coastal["damage_rate"].fillna(0).astype(float).clip(0, 1)
    active = original > 0
    blend_weight = 0.75
    raw_factor = np.ones(len(coastal), dtype=float)
    raw_factor[active.to_numpy()] = (
        coastal.loc[active, "target_damage_rate"].to_numpy(float) /
        original.loc[active].replace(0, np.nan).to_numpy(float)
    )
    factor = np.where(active.to_numpy(), np.clip(np.power(np.clip(raw_factor, 0, None), blend_weight), 0.05, 2.0), 0.0)
    new_rate = np.clip(original.to_numpy(float) * factor, 0, 1)
    city_factor = np.divide(new_rate, original.replace(0, np.nan).to_numpy(float))
    city_factor = np.where(np.isfinite(city_factor), city_factor, 0.0)

    coastal["pre_calibration_damage_rate"] = original
    coastal["damage_rate"] = new_rate
    for col in ["plp_yuan", "slp_yuan", "ilp_yuan"]:
        coastal[col] = coastal[col].astype(float).to_numpy() * city_factor

    calib = coastal[[
        "city_id", "city", "urban_cluster", "shape_key", "rogers_shape", "calibration_basis",
        "pre_calibration_damage_rate", "target_damage_rate", "damage_rate",
        "rogers_area_fraction", "rogers_depth",
    ]].copy()
    calib["raw_full_scaling_factor"] = raw_factor
    calib["applied_partial_scaling_factor"] = factor
    calib["partial_calibration_weight"] = blend_weight
    calib.to_csv(OUT / "rogers2025_coastal_city_calibration.csv", index=False, encoding="utf-8-sig")

    replace_cols = ["city_id", "ssp", "ssp_file", "hazard", "damage_rate", "plp_yuan", "slp_yuan", "ilp_yuan",
                    "city", "province", "region", "urban_cluster", "lon", "lat"]
    out = pd.concat([out.loc[~mask, replace_cols], coastal[replace_cols]], ignore_index=True)
    out.to_csv(
        OUT / "nature_cities_city_hazard_losses_rogers2025_coastal_calibrated.csv",
        index=False,
        encoding="utf-8-sig",
    )
    return out


def river_threshold_adjusted_city_hazard(city_hazard):
    """Replace river-flood losses with a railway-threshold vulnerability curve."""
    county_path = BASE / "outputs" / "fig3_multirisk_dominance" / "fig3_county_hazard_losses_adapted_yuan.csv"
    cross_path = SRC_OUT / "county_to_city_crosswalk.csv"
    if not county_path.exists() or not cross_path.exists():
        return city_hazard.copy()

    county = pd.read_csv(county_path, dtype={"county_id": str})
    cross = pd.read_csv(cross_path, dtype={"county_id": str, "city_id": str})
    river = county[county["hazard"] == "River flooding"].copy()
    if river.empty:
        return city_hazard.copy()

    river["old_effective_depth_m"] = inverse_original_flood_damage(river["damage_rate"].fillna(0))
    river["damage_rate"] = railway_threshold_flood_damage(river["old_effective_depth_m"])
    for base_col, loss_col in [("plp", "plp_yuan"), ("slp", "slp_yuan"), ("ilp", "ilp_yuan")]:
        river[loss_col] = river[base_col].fillna(0) * river["damage_rate"]

    c2city = cross[["county_id", "city_id"]].drop_duplicates()
    city_meta = city_hazard[[
        "city_id", "city", "province", "region", "urban_cluster", "lon", "lat"
    ]].drop_duplicates("city_id")
    river_city = river.merge(c2city, on="county_id", how="left")
    river_city = river_city.groupby(["city_id", "ssp", "ssp_file", "hazard"], as_index=False).agg(
        damage_rate=("damage_rate", "mean"),
        base_plp=("plp", "sum"),
        base_slp=("slp", "sum"),
        base_ilp=("ilp", "sum"),
        plp_yuan=("plp_yuan", "sum"),
        slp_yuan=("slp_yuan", "sum"),
        ilp_yuan=("ilp_yuan", "sum"),
    ).merge(city_meta, on="city_id", how="left")
    river_city = calibrate_river_by_jiang2023_clusters(river_city)
    adjusted = pd.concat([
        city_hazard[city_hazard["hazard"] != "River flooding"].copy(),
        river_city,
    ], ignore_index=True)
    adjusted.to_csv(
        OUT / "nature_cities_city_hazard_losses_railway_threshold_river.csv",
        index=False,
        encoding="utf-8-sig",
    )
    return adjusted


def panel_label(ax, label):
    ax.text(-0.06, 1.04, label, transform=ax.transAxes, fontweight="bold", fontsize=9, va="bottom")


def clean_map(ax):
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def draw_city_outline(ax, city_rows, face="#f7f7f7", edge="#c9c9c9", lw=0.12):
    patches = []
    for r in city_rows:
        patches.extend(v1.patches_for_geom(r["geometry"], simplify=0.04))
    pc = PatchCollection(patches, facecolor=face, edgecolor=edge, linewidth=lw, zorder=0)
    ax.add_collection(pc)
    clean_map(ax)
    return pc


def city_choropleth(ax, city_rows, city, value_col, title, cmap, unit="yuan", label_top=True):
    value_map = dict(zip(city["city_id"], city[value_col]))
    patches, vals = [], []
    for r in city_rows:
        ps = v1.patches_for_geom(r["geometry"], simplify=0.04)
        patches.extend(ps)
        vals.extend([value_map.get(str(r["city_id"]), np.nan)] * len(ps))
    arr = np.asarray(vals, dtype=float)
    pos = arr[np.isfinite(arr) & (arr > 0)]
    if len(pos):
        bounds = np.nanpercentile(pos, [0, 5, 25, 50, 100])
        for i in range(1, len(bounds)):
            if bounds[i] <= bounds[i - 1]:
                bounds[i] = bounds[i - 1] + max(pos.max(), 1) * 1e-6
    else:
        bounds = np.array([0, 1, 2, 3, 4])
    cm = plt.get_cmap(cmap)
    disc = ListedColormap([cm(0.22), cm(0.45), cm(0.68), cm(0.88)])
    disc.set_bad("#eeeeee")
    masked = np.ma.masked_where(~np.isfinite(arr) | (arr <= 0), arr)
    pc = PatchCollection(patches, cmap=disc, norm=BoundaryNorm(bounds, disc.N, clip=True), edgecolor="#b0b0b0", linewidth=0.08)
    pc.set_array(masked)
    ax.add_collection(pc)
    clean_map(ax)
    ax.set_title(title, loc="left", fontweight="bold")
    cbar = plt.colorbar(pc, ax=ax, fraction=0.025, pad=0.01)
    cbar.ax.tick_params(labelsize=5.5)
    cbar.ax.set_ylabel(unit, fontsize=6)
    if label_top:
        top = city.nlargest(7, value_col)
        for _, r in top.iterrows():
            ax.text(r["lon"], r["lat"], r["city"].replace("市", ""), fontsize=5.1, ha="center", va="center", zorder=4)
    return pc


def service_edges(ax, city_rows, city, edge, max_edges=1100):
    draw_city_outline(ax, city_rows)
    top = edge.sort_values("service_weight", ascending=False).head(max_edges).dropna(subset=["lon_a", "lat_a", "lon_b", "lat_b"])
    segs = [[(r.lon_a, r.lat_a), (r.lon_b, r.lat_b)] for r in top.itertuples()]
    lw = 0.12 + 1.5 * np.sqrt(top["service_weight"] / max(top["service_weight"].max(), 1))
    lc = LineCollection(segs, colors="#2b6c9e", linewidths=lw, alpha=0.16, zorder=1)
    ax.add_collection(lc)
    nodes = city[city["weighted_stop_frequency"] > 0]
    size = 4 + 70 * np.sqrt(nodes["weighted_stop_frequency"] / max(nodes["weighted_stop_frequency"].max(), 1))
    ax.scatter(nodes["lon"], nodes["lat"], s=size, c="#f28e2b", alpha=0.78, edgecolor="white", linewidth=0.25, zorder=2)
    for _, r in city.nlargest(10, "station_service_score").iterrows():
        ax.text(r["lon"], r["lat"], r["city"].replace("市", ""), fontsize=5.2, ha="center", va="center", zorder=5)


def save(fig, stem):
    fig.savefig(OUT / f"{stem}.png", dpi=300)
    fig.savefig(OUT / f"{stem}.pdf")
    plt.close(fig)


def fig1(city_rows, city, grid, edge):
    fig = plt.figure(figsize=(12.5, 8.0))
    gs = fig.add_gridspec(3, 4, height_ratios=[1.05, 0.65, 0.95], width_ratios=[1.45, 1.0, 1.0, 1.0], wspace=0.35, hspace=0.48)
    ax = fig.add_subplot(gs[:, 0])
    service_edges(ax, city_rows, city, edge)
    ax.set_title("a  Rail-mediated urban connectivity in China", loc="left", fontweight="bold")
    ax.text(0.02, 0.02, "367 cities | 90,029 rail-grid cells | 1,235 city-to-city service links", transform=ax.transAxes,
            fontsize=6.8, bbox=dict(facecolor="white", edgecolor="#bbbbbb", pad=2.5))

    axb = fig.add_subplot(gs[0, 1:])
    axb.axis("off")
    steps = [
        ("Climate hazards", "river floods\ncoastal floods\nlandslides", "#e8f2fb"),
        ("Rail-grid exposure", "1-km grid\nsegment cost\nhazard damage", "#edf7ed"),
        ("Train-service flow", "12306 schedule\nk-path rerouting\ncapacity constraints", "#fff2df"),
        ("Urban outcomes", "connectivity loss\nservice-function loss\npassenger time cost", "#fde9ef"),
    ]
    for i, (head, body, color) in enumerate(steps):
        x = 0.02 + i * 0.245
        axb.add_patch(Rectangle((x, 0.43), 0.19, 0.40, facecolor=color, edgecolor="#555", lw=0.7))
        axb.text(x + 0.095, 0.70, head, ha="center", va="center", fontweight="bold", fontsize=8)
        axb.text(x + 0.095, 0.55, body, ha="center", va="center", fontsize=7)
        if i < 3:
            axb.add_patch(FancyArrowPatch((x + 0.195, 0.63), (x + 0.242, 0.63), arrowstyle="-|>", mutation_scale=12, color="#333", lw=0.9))
    axb.text(0.02, 0.18, "Narrative shift: from railway assets to rail-mediated urban climate vulnerability", fontsize=9, fontweight="bold")
    axb.text(0.02, 0.05, "The same exposed segment can generate very different city-level impacts depending on network position, alternative paths and residual service capacity.", fontsize=7.5)
    panel_label(axb, "b")

    axc = fig.add_subplot(gs[1, 1])
    totals = pd.Series({
        "Cities": len(city),
        "Rail-grid cells\n(1,000)": len(grid) / 1000,
        "Service links\n(100)": len(edge) / 100,
        "Service weight\n(1,000)": edge["service_weight"].sum() / 1000,
    })
    axc.bar(totals.index, totals.values, color=["#d8efeb", "#a8d8cf", SERVICE_LIGHT, SERVICE_COLOR])
    axc.set_title("c  Data coverage", loc="left", fontweight="bold")
    axc.grid(axis="y", color="#e6e6e6", lw=0.55)
    axc.tick_params(axis="x", rotation=30)

    axd = fig.add_subplot(gs[1:, 2])
    top = city.nlargest(25, "station_service_score").sort_values("station_service_score")
    axd.barh(top["city"].str.replace("市", "", regex=False), top["station_service_score"], color=SERVICE_COLOR)
    axd.set_title("d  Leading service hubs", loc="left", fontweight="bold")
    axd.set_xlabel("station service score")
    axd.grid(axis="x", color="#e6e6e6", lw=0.55)

    axe = fig.add_subplot(gs[1:, 3])
    cluster = city.groupby("urban_cluster", as_index=False).agg(
        service=("station_service_score", "sum"),
        hubs=("max_station_score", "sum"),
    )
    cluster = cluster[cluster["urban_cluster"] != "其他城市"].sort_values("service")
    y = np.arange(len(cluster))
    axe.barh(y - 0.18, cluster["service"] / cluster["service"].sum() * 100, height=0.32, color=SERVICE_COLOR, label="service intensity")
    axe.barh(y + 0.18, cluster["hubs"] / cluster["hubs"].sum() * 100, height=0.32, color=SERVICE_LIGHT, label="hub score")
    axe.set_yticks(y); axe.set_yticklabels(cluster["urban_cluster"])
    axe.set_xlabel("share within major urban clusters (%)")
    axe.set_title("e  Embedded in urban clusters", loc="left", fontweight="bold")
    axe.legend(frameon=False)
    axe.grid(axis="x", color="#e6e6e6", lw=0.55)
    save(fig, "fig1_v2_urban_rail_connectivity_framework")


def fig2(city_rows, city):
    fig = plt.figure(figsize=(12.5, 8.2))
    gs = fig.add_gridspec(3, 4, height_ratios=[1, 1, 0.95], width_ratios=[1.18, 1.18, 1.18, 1.05], wspace=0.25, hspace=0.35)
    maps = [("PLP", "plp_yuan", "Blues"), ("SLP", "slp_yuan", "Greens"), ("ILP", "ilp_yuan", "OrRd")]
    for i, (name, col, cmap) in enumerate(maps):
        ax = fig.add_subplot(gs[0:2, i])
        city_choropleth(ax, city_rows, city, col, f"{chr(97+i)}  City-level {name}", cmap)
    axd = fig.add_subplot(gs[0, 3])
    share_rows = []
    for metric, (col, color, desc) in METRIC_META.items():
        top10 = city.nlargest(10, col)[col].sum() / max(city[col].sum(), 1) * 100
        top30 = city.nlargest(30, col)[col].sum() / max(city[col].sum(), 1) * 100
        share_rows.append((metric, top10, top30, color))
    y = np.arange(len(share_rows))
    axd.barh(y - .16, [r[1] for r in share_rows], height=.28, color=[r[3] for r in share_rows], alpha=.95, label="top 10")
    axd.barh(y + .16, [r[2] for r in share_rows], height=.28, color=[r[3] for r in share_rows], alpha=.45, label="top 30")
    axd.set_yticks(y); axd.set_yticklabels([r[0] for r in share_rows])
    axd.set_xlabel("share of national total (%)")
    axd.set_title("d  Concentration of losses", loc="left", fontweight="bold")
    axd.legend(frameon=False)
    axd.grid(axis="x", color="#e6e6e6", lw=0.55)

    axe = fig.add_subplot(gs[1, 3])
    sh = []
    for cluster, g in city.groupby("urban_cluster"):
        if cluster == "其他城市":
            continue
        sh.append({"cluster": cluster, "PLP": g["plp_yuan"].sum(), "SLP": g["slp_yuan"].sum(), "ILP": g["ilp_yuan"].sum()})
    sh = pd.DataFrame(sh)
    for m in ["PLP", "SLP", "ILP"]:
        sh[m] = sh[m] / max(city[m.lower() + "_yuan"].sum(), 1) * 100
    sh = sh.sort_values("ILP")
    y = np.arange(len(sh))
    axe.barh(y - .22, sh["PLP"], height=.20, color="#9ecae1", label="PLP")
    axe.barh(y, sh["SLP"], height=.20, color="#a1d99b", label="SLP")
    axe.barh(y + .22, sh["ILP"], height=.20, color="#fdae6b", label="ILP")
    axe.set_yticks(y); axe.set_yticklabels(sh["cluster"])
    axe.set_xlabel("share (%)")
    axe.set_title("e  Urban-cluster contribution", loc="left", fontweight="bold")
    axe.legend(frameon=False, ncol=3, loc="lower right")
    axe.grid(axis="x", color="#e6e6e6", lw=0.55)

    axf = fig.add_subplot(gs[2, 0:2])
    x = np.log10(city["plp_yuan"].clip(lower=1))
    yv = np.log10(city["ilp_yuan"].clip(lower=1))
    axf.scatter(x, yv, s=18, c=city["region"].map(REGION_COLORS), alpha=.75, edgecolor="white", lw=.25)
    slope, intercept, r, p, _ = stats.linregress(x, yv)
    xx = np.linspace(x.min(), x.max(), 120)
    axf.plot(xx, intercept + slope * xx, color="#333", lw=1)
    axf.set_xlabel("log10 PLP (yuan)")
    axf.set_ylabel("log10 ILP (yuan)")
    axf.set_title(f"f  Hotspots shift from local assets to urban services (R={r:.2f}, p={p:.1e})", loc="left", fontweight="bold")
    axf.grid(color="#e6e6e6", lw=0.55)

    axg = fig.add_subplot(gs[2, 2:])
    top = city.nlargest(22, "mismatch_ilp_vs_plp").sort_values("mismatch_ilp_vs_plp")
    axg.barh(top["city"].str.replace("市", "", regex=False), top["mismatch_ilp_vs_plp"], color="#d95f0e")
    axg.set_xlabel("standardized ILP minus standardized PLP")
    axg.set_title("g  High service loss despite lower local asset exposure", loc="left", fontweight="bold")
    axg.grid(axis="x", color="#e6e6e6", lw=0.55)
    save(fig, "fig2_v2_city_hotspot_shift_and_contributions")


def fig3(city, edge):
    fig = plt.figure(figsize=(15.6, 14.6))
    gs = fig.add_gridspec(
        2, 6,
        height_ratios=[0.95, 2.70],
        width_ratios=[1.0, 1.0, 1.25, 1.25, 0.95, 0.95],
        hspace=0.36,
        wspace=0.48,
    )
    reroute_color = "#67a9cf"
    topo_color = "#fdbb84"
    time_color = "#ef6548"
    cap_color = "#b30000"
    pending_panel_labels = []

    def panel_label(ax, label, use_grid=True):
        pending_panel_labels.append((ax, label, use_grid))

    def draw_panel_labels():
        for ax, label, use_grid in pending_panel_labels:
            pos = ax.get_subplotspec().get_position(fig) if use_grid else ax.get_position()
            fig.add_artist(Rectangle(
                (pos.x0, pos.y0), pos.width, pos.height,
                transform=fig.transFigure, fill=False, edgecolor="#222222",
                linewidth=0.75, zorder=20, clip_on=False
            ))
            fig.text(pos.x0, pos.y1 + 0.006, label, ha="left", va="bottom",
                     fontsize=9.2, fontweight="bold")

    def scale_figure_fonts(scale=1.5):
        for text in fig.findobj(Text):
            text.set_fontsize(text.get_fontsize() * scale)

    def boxed_axes(ax):
        for spine in ax.spines.values():
            spine.set_visible(True)
            spine.set_linewidth(0.75)
            spine.set_edgecolor("#222222")
        ax.tick_params(top=False, right=False)

    axa = fig.add_subplot(gs[0, 0:2])
    totals = city[[
        "rerouted_leg_count",
        "topological_cancelled_leg_count",
        "time_constraint_cancelled_leg_count",
        "capacity_constraint_cancelled_leg_count",
    ]].sum()
    axa.pie(
        totals,
        labels=[
            "Rerouted",
            "Topological\ncancelled",
            "Time-constrained\ncancelled",
            "Capacity-constrained\ncancelled",
        ],
        autopct="%1.0f%%",
        colors=[reroute_color, topo_color, time_color, cap_color],
        startangle=90,
        radius=0.78,
        labeldistance=0.92,
        pctdistance=0.56,
        textprops={"fontsize": 6.8},
        wedgeprops={"linewidth": 0.55, "edgecolor": "white"},
    )
    axa.set_axis_on()
    axa.set_xticks([])
    axa.set_yticks([])
    boxed_axes(axa)
    panel_label(axa, "a")

    axc = fig.add_subplot(gs[0, 2:4])
    valid = city[city["affected_leg_count"] > 0].copy()
    zones = [
        (0.000, 0.050, "#fddbc7", "Cancellation-\ndominated"),
        (0.050, 0.125, "#fee8c8", "Limited\nrerouting"),
        (0.125, 0.250, "#d9f0d3", "Partial\nredundancy"),
        (0.250, 0.500, "#c7eae5", "High\nredundancy"),
    ]
    for lo, hi, color, _ in zones:
        axc.axvspan(lo, hi, color=color, alpha=0.50, lw=0)
    if "population_2025" in valid.columns:
        size = fig1_population_sizes(valid["population_2025"]) * 3.45
    else:
        size = np.sqrt(valid["affected_leg_count"].clip(lower=1)) * 6.0
    axc.scatter(valid["reroute_share"].fillna(0), valid["cancel_share"].fillna(0),
                s=size, c="#7f7f7f", alpha=.38, edgecolor="white", lw=.25)
    axc.plot([0, 0.5], [1, 0.5], color="#555555", lw=0.8, ls="--", alpha=0.65)
    for lo, hi, _, txt in zones:
        axc.text((lo + hi) / 2, 0.035, txt, transform=axc.get_xaxis_transform(),
                 ha="center", va="bottom", fontsize=4.7, color="#333333", clip_on=False,
                 bbox=dict(facecolor="white", edgecolor="none", alpha=0.62, pad=0.08))
    label_specs = {
        "东莞市": (0.030, 0.795), "长沙市": (0.055, 1.015),
        "苏州市": (0.102, 0.970), "重庆市": (0.055, 0.885),
        "常州市": (0.185, 0.790), "保定市": (0.145, 0.865),
        "沧州市": (0.315, 0.785), "蚌埠市": (0.435, 0.675),
    }
    for cname, (tx, ty) in label_specs.items():
        row = valid[valid["city"] == cname]
        if len(row):
            r = row.iloc[0]
            axc.annotate(
                city_en(r["city"], r["city_id"]),
                xy=(r["reroute_share"], r["cancel_share"]),
                xytext=(tx, ty),
                textcoords="data",
                fontsize=6.1,
                ha="center",
                va="center",
                arrowprops=dict(arrowstyle="-", lw=0.35, color="#333333", shrinkA=0, shrinkB=1.5),
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.72, pad=0.10),
            )
    axc.set_xlim(-0.01, 0.50)
    axc.set_ylim(-0.03, 1.08)
    axc.set_xlabel("Rerouted share")
    axc.set_ylabel("Cancelled share")
    panel_label(axc, "b")
    axc.grid(color="#e6e6e6", lw=0.55)
    boxed_axes(axc)

    axd = fig.add_subplot(gs[0, 4:6])
    scen = pd.read_csv(BASE / "outputs" / "plp_slp_ilp_county" / "service_flow_sensitivity_scenarios.csv")
    base_mask = (
        (scen["occupancy_factor"] == 0.65) &
        (scen["vot_multiplier"] == 1.0) &
        (scen["disruption_duration_scenario"] == "mean")
    )
    base = scen[base_mask].iloc[0]
    sens = [
        ("Occupancy", scen[(scen["vot_multiplier"] == 1.0) & (scen["disruption_duration_scenario"] == "mean")]),
        ("Value of time", scen[(scen["occupancy_factor"] == 0.65) & (scen["disruption_duration_scenario"] == "mean")]),
        ("Recovery duration", scen[(scen["occupancy_factor"] == 0.65) & (scen["vot_multiplier"] == 1.0)]),
    ]
    ybase = np.arange(len(sens))[::-1]
    for yi, (name, sub) in zip(ybase, sens):
        for off, metric, color, marker, label_text in [
            (0.10, "national_slp_yuan", "#41ab5d", "o", "SLP"),
            (-0.10, "national_ilp_yuan", "#d95f0e", "s", "ILP"),
        ]:
            rel = sub[metric].to_numpy(float) / max(float(base[metric]), 1)
            rel_plot = np.clip(rel, 0, 2.0)
            axd.plot([rel_plot.min(), rel_plot.max()], [yi + off, yi + off], color=color, lw=1.5)
            axd.scatter(rel_plot, np.full_like(rel_plot, yi + off, dtype=float), s=18, color=color, marker=marker,
                        edgecolor="white", lw=0.25, label=label_text if yi == ybase[0] else None)
    axd.axvline(1.0, color="#333333", lw=0.7, ls="--")
    axd.set_yticks(ybase)
    axd.set_yticklabels([s[0] for s in sens])
    for tick in axd.get_yticklabels():
        tick.set_rotation(90)
        tick.set_ha("center")
        tick.set_rotation_mode("anchor")
    axd.tick_params(axis="y", pad=16)
    axd.set_xlim(0, 2.0)
    axd.set_xlabel("Relative to baseline")
    axd.legend(frameon=False, loc="center right", bbox_to_anchor=(0.985, 0.25))
    axd.grid(axis="x", color="#e6e6e6", lw=0.55)
    pos = axd.get_position()
    axd.set_position([pos.x0 + pos.width * 0.25, pos.y0, pos.width * 0.64, pos.height])
    boxed_axes(axd)
    panel_label(axd, "c", use_grid=False)

    mechanism_cols = [
        "rerouted_leg_count",
        "topological_cancelled_leg_count",
        "time_constraint_cancelled_leg_count",
        "capacity_constraint_cancelled_leg_count",
    ]
    shared_train_leg_xmax = 0.0
    for sort_col in ["scenario_slp_yuan", "scenario_ilp_yuan", "affected_leg_count"]:
        top_for_xlim = city.nlargest(20, sort_col)
        shared_train_leg_xmax = max(shared_train_leg_xmax, float(top_for_xlim[mechanism_cols].sum(axis=1).max()))
    shared_train_leg_xmax = max(shared_train_leg_xmax * 1.22, 1.0)

    def stacked_train_legs(ax, sort_col, title, label):
        top = city.nlargest(20, sort_col).sort_values(sort_col)
        y = np.arange(len(top))
        labels = [city_en(r["city"], r["city_id"]) for _, r in top.iterrows()]
        left = np.zeros(len(top))
        parts = [
            ("rerouted_leg_count", "Rerouted", reroute_color),
            ("topological_cancelled_leg_count", "Topological cancelled", topo_color),
            ("time_constraint_cancelled_leg_count", "Time-constrained cancelled", time_color),
            ("capacity_constraint_cancelled_leg_count", "Capacity-constrained cancelled", cap_color),
        ]
        vals_by_part = []
        for col, lab, color in parts:
            vals = top[col].to_numpy(float)
            vals_by_part.append(vals)
            ax.barh(y, vals, left=left, height=0.56, color=color, label=lab)
            left += vals
        xmax = shared_train_leg_xmax
        ax.set_xlim(0, xmax)
        row_totals = np.maximum(left, 1.0)
        segment_left = np.zeros(len(top))
        inside_min_width = xmax * 0.028
        outside_step = xmax * 0.038
        callout_min_pct = 0.5
        for i, ((col, lab, color), vals) in enumerate(zip(parts, vals_by_part)):
            pct = vals / row_totals * 100.0
            for j, (yy, val, ll, pp) in enumerate(zip(y, vals, segment_left, pct)):
                if val <= 0 or pp < 0.5:
                    continue
                txt = f"{pp:.0f}%"
                mid = ll + val / 2
                if val >= inside_min_width and pp >= 8:
                    ax.text(mid, yy, txt, ha="center", va="center", fontsize=4.6,
                            color="white")
                elif pp >= callout_min_pct:
                    row_right = row_totals[j]
                    tx = min(row_right + outside_step * (i + 0.75), xmax * 0.985)
                    ty = yy
                    ax.annotate(
                        txt,
                        xy=(mid, yy),
                        xytext=(tx, ty),
                        fontsize=4.0,
                        ha="center",
                        va="center",
                        color=color,
                        arrowprops=dict(arrowstyle="-", lw=0.28, color=color, shrinkA=0, shrinkB=0),
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.70, pad=0.05),
                        clip_on=True,
                    )
            segment_left += vals
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.tick_params(axis="y", labelsize=5.8)
        ax.set_ylim(-0.72, len(top) - 0.28)
        ax.set_xlabel("Affected train legs")
        panel_label(ax, label, use_grid=False)
        ax.grid(axis="x", color="#e6e6e6", lw=0.55)
        boxed_axes(ax)
        return ax

    axb = fig.add_subplot(gs[1, 0:2])
    stacked_train_legs(axb, "scenario_slp_yuan", "Top 20 SLP cities: affected services by mechanism", "d")
    axe = fig.add_subplot(gs[1, 2:4])
    stacked_train_legs(axe, "scenario_ilp_yuan", "Top 20 ILP cities: affected services by mechanism", "e")
    axf = fig.add_subplot(gs[1, 4:6])
    stacked_train_legs(axf, "affected_leg_count", "Top 20 affected-service cities by mechanism", "f")
    handles, labels = axb.get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, 0.070))
    plt.subplots_adjust(left=0.075, right=0.965, top=0.955, bottom=0.085)
    for ax in [axb, axe, axf]:
        pos = ax.get_position()
        ax.set_position([pos.x0, pos.y0 + pos.height * 0.125, pos.width, pos.height])
    draw_panel_labels()
    scale_figure_fonts(1.5)
    save(fig, "fig3_v2_service_flow_cascading_mechanisms")


def fig4(city, hazard_city, loss_col="ilp_yuan", loss_name="IL",
         output_name="fig4_v2_city_inequality_gdp_and_service_loss"):
    hazard_city = river_threshold_adjusted_city_hazard(hazard_city)
    hazard_city = calibrate_coastal_by_rogers2025(hazard_city)
    d = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    hazards = ["River flooding", "Coastal flooding", "Landslides"]
    hazard_colors = {"River flooding": "#2b8cbe", "Coastal flooding": "#8c6bb1", "Landslides": "#31a354"}
    cluster_en = {
        "长三角": "Yangtze River Delta", "珠三角": "Pearl River Delta",
        "京津冀": "Beijing-Tianjin-Hebei", "成渝": "Chengdu-Chongqing",
        "长江中游": "Middle Yangtze", "中原": "Central Plains",
        "关中": "Guanzhong", "其他城市": "Other cities",
    }
    metric_labels = {
        "Cities": "city count",
        "Population": "population",
        "GDP": "late-century GDP",
        "Service": "passenger rail service",
    }
    exposed_damage_threshold = 0.01
    base = city[[
        "city_id", "city", "population_2025", "gdp_ssp245_2081_2100_usd2005yr",
        "station_service_score", "urban_cluster", "region",
    ]].copy()
    base["gdp_tier"] = pd.qcut(
        base["gdp_ssp245_2081_2100_usd2005yr"].rank(method="first"),
        4,
        labels=["Q1 lowest GDP", "Q2", "Q3", "Q4 highest GDP"],
    )

    merged_all = []
    for h in hazards:
        sub = d[d["hazard"] == h][["city_id", "damage_rate", "plp_yuan", "slp_yuan", "ilp_yuan"]].copy()
        m = base.merge(sub, on="city_id", how="left")
        for col in ["damage_rate", "plp_yuan", "slp_yuan", "ilp_yuan"]:
            m[col] = m[col].fillna(0)
        m["hazard"] = h
        m["exposed"] = m["damage_rate"] > exposed_damage_threshold
        merged_all.append(m)
    allh = pd.concat(merged_all, ignore_index=True)

    fig = plt.figure(figsize=(11.7, 10.6))
    gs = fig.add_gridspec(
        3, 6,
        height_ratios=[0.85, 1.18, 1.35],
        width_ratios=[0.95, 1.15, 1.15, 1.15, 1.15, 1.15],
        hspace=0.46,
        wspace=0.82,
    )

    panel_artists = []

    def panel_label(ax, lab):
        ax.text(0.0, 1.045, lab, transform=ax.transAxes, ha="left", va="bottom",
                fontsize=10.5, fontweight="bold", clip_on=False)

    def boxed(ax):
        for sp in ax.spines.values():
            sp.set_visible(True)
            sp.set_color("#333333")
            sp.set_linewidth(0.75)

    # a. Make explicit that hazards are evaluated independently as loss events.
    axa = fig.add_subplot(gs[0, 0:2])
    axa.set_xlim(0, 1)
    axa.set_ylim(0, 1)
    axa.set_xticks([])
    axa.set_yticks([])
    axa.tick_params(left=False, bottom=False, labelleft=False, labelbottom=False)
    panel_label(axa, "a")
    axa.text(0.04, 0.87, "Independent single-hazard loss calculations", fontsize=8.7, fontweight="bold")
    axa.text(
        0.04, 0.74,
        "Each hazard is treated as a separate disaster event.\nOutputs are conditional city-level losses.",
        fontsize=6.25, color="#444444", linespacing=1.18,
    )
    hazard_rows = [
        ("River\nflooding", "CaMa-Flood\n+ Jiang 2023", "#2b8cbe"),
        ("Coastal\nflooding", "Rogers & Hacker 2025\ncoastal flood model", "#8c6bb1"),
        ("Landslides", "Rainfall frequency\n× susceptibility", "#31a354"),
    ]
    y0 = [0.52, 0.32, 0.12]
    for y, (name, desc, c) in zip(y0, hazard_rows):
        axa.add_patch(Rectangle((0.04, y), 0.19, 0.12, facecolor=c, edgecolor="none", alpha=0.88))
        axa.text(0.135, y + 0.06, name, ha="center", va="center", fontsize=6.35, color="white", fontweight="bold")
        axa.annotate("", xy=(0.30, y + 0.06), xytext=(0.24, y + 0.06),
                     arrowprops=dict(arrowstyle="->", lw=0.95, color=c))
        axa.add_patch(Rectangle((0.32, y), 0.38, 0.12, facecolor="#f7f7f7", edgecolor=c, lw=0.65))
        axa.text(0.51, y + 0.06, desc, ha="center", va="center", fontsize=5.85, color="#333333", linespacing=1.14)
        axa.annotate("", xy=(0.76, y + 0.06), xytext=(0.71, y + 0.06),
                     arrowprops=dict(arrowstyle="->", lw=0.9, color="#555555"))
    axa.add_patch(Rectangle((0.77, 0.18), 0.20, 0.50, facecolor="#f2f2f2", edgecolor="#999999", lw=0.65))
    axa.text(0.87, 0.43, "City-level\nPL, SL\nand IL", ha="center", va="center", fontsize=6.35, color="#333333")
    boxed(axa)

    # b. Socioeconomic and rail-service exposure shares under each single hazard.
    axb = fig.add_subplot(gs[0, 2:6])
    exposure_rows = []
    totals = {
        "Cities": len(base),
        "Population": float(base["population_2025"].clip(lower=0).sum()),
        "GDP": float(base["gdp_ssp245_2081_2100_usd2005yr"].clip(lower=0).sum()),
        "Service": float(base["station_service_score"].clip(lower=0).sum()),
    }
    for h in hazards:
        m = allh[allh["hazard"] == h]
        ex = m[m["exposed"]]
        exposure_rows.append({
            "hazard": h,
            "Cities": len(ex) / max(totals["Cities"], 1) * 100,
            "Population": ex["population_2025"].sum() / max(totals["Population"], 1) * 100,
            "GDP": ex["gdp_ssp245_2081_2100_usd2005yr"].sum() / max(totals["GDP"], 1) * 100,
            "Service": ex["station_service_score"].sum() / max(totals["Service"], 1) * 100,
        })
    exp = pd.DataFrame(exposure_rows).set_index("hazard")
    y = np.arange(len(metric_labels))
    height = 0.22
    offsets = [height, 0, -height]
    for off, h in zip(offsets, hazards):
        vals = exp.loc[h, list(metric_labels)].to_numpy(float)
        axb.barh(y + off, vals, height=height * 0.86, color=hazard_colors[h], label=h, alpha=0.88)
        for yy, v in zip(y + off, vals):
            axb.text(v + 0.9, yy, f"{v:.0f}", va="center", ha="left", fontsize=6.5, color=hazard_colors[h])
    axb.set_yticks(y)
    metric_axis_labels = {
        "Cities": "City Count",
        "Population": "Population",
        "GDP": "Late-Century GDP",
        "Service": "Rail Service",
    }
    axb.set_yticklabels([metric_axis_labels[k] for k in metric_labels], rotation=20, ha="right", va="center", fontsize=6.0)
    axb.set_xlabel("Share exposed under each single hazard (%)")
    axb.set_xlim(0, max(10, float(exp.max().max()) * 1.22))
    axb.grid(axis="x", color="#e6e6e6", lw=0.55)
    axb.legend(frameon=False, ncol=3, loc="upper right", bbox_to_anchor=(1.0, 1.16), fontsize=7.0)
    panel_label(axb, "b")
    boxed(axb)

    # c. Exposure rate by GDP tier.
    axc = fig.add_subplot(gs[1, 0:2])
    tiers = ["Q1 lowest GDP", "Q2", "Q3", "Q4 highest GDP"]
    heat = pd.DataFrame(index=tiers, columns=hazards, dtype=float)
    for h in hazards:
        m = allh[allh["hazard"] == h]
        for tier in tiers:
            g = m[m["gdp_tier"].astype(str) == tier]
            heat.loc[tier, h] = g["exposed"].mean() * 100 if len(g) else np.nan
    im = axc.imshow(heat.to_numpy(float), cmap="YlOrRd", vmin=0, vmax=np.nanmax(heat.to_numpy(float)) or 1, aspect="auto")
    axc.set_xticks(np.arange(len(hazards)))
    axc.set_xticklabels(["River", "Coastal", "Landslides"])
    axc.set_yticks(np.arange(len(tiers)))
    axc.set_yticklabels(["Q1\nlowest", "Q2", "Q3", "Q4\nhighest"])
    for i in range(len(tiers)):
        for j in range(len(hazards)):
            val = heat.iloc[i, j]
            axc.text(j, i, f"{val:.0f}%", ha="center", va="center", fontsize=7.0,
                     color="white" if val > np.nanmax(heat.to_numpy(float)) * 0.55 else "#333333")
    axc.set_xlabel("Single hazard")
    axc.set_ylabel("City GDP tier")
    panel_label(axc, "c")
    cb = fig.colorbar(im, ax=axc, fraction=0.044, pad=0.02)
    cb.set_label("exposed cities within tier (%)", fontsize=7.0)
    cb.ax.tick_params(labelsize=6.2)
    boxed(axc)

    # d. Top-city concentration of the selected loss metric.
    axd = fig.add_subplot(gs[1, 2:4])
    for h in hazards:
        m = allh[allh["hazard"] == h].copy()
        vals = m[loss_col].clip(lower=0).sort_values(ascending=False).to_numpy(float)
        vals = vals[vals > 0]
        if vals.size == 0:
            continue
        cum = np.cumsum(vals) / vals.sum() * 100
        n = np.arange(1, len(cum) + 1)
        axd.plot(n, cum, color=hazard_colors[h], lw=1.55, label=h)
        top10 = cum[min(9, len(cum) - 1)]
        axd.scatter([min(10, len(cum))], [top10], color=hazard_colors[h], s=18, zorder=3)
        axd.text(min(10, len(cum)) + 1.2, top10, f"{top10:.0f}%", color=hazard_colors[h], fontsize=6.8, va="center")
    axd.set_xlim(1, 60)
    axd.set_ylim(0, 103)
    axd.set_xlabel(f"Cities ranked by hazard-specific {loss_name}")
    axd.set_ylabel("")
    axd.text(0.02, 0.96, f"Cumulative {loss_name} (%)", transform=axd.transAxes,
             ha="left", va="top", fontsize=7.0, color="#333333")
    axd.grid(color="#e6e6e6", lw=0.55)
    axd.legend(frameon=False, fontsize=6.6, loc="lower right")
    panel_label(axd, "d")
    boxed(axd)

    # e. Urban-cluster contribution to each hazard-specific selected loss metric.
    axe = fig.add_subplot(gs[1, 4:6])
    allh["cluster_en"] = allh["urban_cluster"].map(cluster_en).fillna(allh["urban_cluster"].astype(str))
    cluster_sum = allh.groupby(["cluster_en", "hazard"], observed=False)[loss_col].sum().unstack(fill_value=0)
    for h in hazards:
        if h not in cluster_sum.columns:
            cluster_sum[h] = 0
    cluster_share = cluster_sum[hazards].div(cluster_sum[hazards].sum(axis=0).replace(0, np.nan), axis=1) * 100
    major = [c for c in [
        "Yangtze River Delta", "Pearl River Delta", "Beijing-Tianjin-Hebei",
        "Middle Yangtze", "Chengdu-Chongqing", "Central Plains", "Guanzhong", "Other cities"
    ] if c in cluster_share.index]
    cluster_share = cluster_share.loc[major]
    im2 = axe.imshow(cluster_share.to_numpy(float), cmap="PuBuGn", vmin=0, vmax=np.nanmax(cluster_share.to_numpy(float)) or 1, aspect="auto")
    axe.set_xticks(np.arange(len(hazards)))
    axe.set_xticklabels(["River", "Coastal", "Landslides"])
    axe.set_yticks(np.arange(len(cluster_share.index)))
    axe.set_yticklabels([str(x).title() for x in cluster_share.index], rotation=7, ha="right", va="center", fontsize=5.8)
    for i in range(cluster_share.shape[0]):
        for j in range(cluster_share.shape[1]):
            val = cluster_share.iloc[i, j]
            if val == 0:
                label = "0"
            elif val < 0.1:
                label = "<0.1"
            elif val < 1:
                label = f"{val:.1f}"
            else:
                label = f"{val:.0f}"
            axe.text(j, i, label, ha="center", va="center", fontsize=6.2,
                     color="white" if val > np.nanmax(cluster_share.to_numpy(float)) * 0.50 else "#333333")
    axe.set_xlabel("Single hazard")
    panel_label(axe, "e")
    cb2 = fig.colorbar(im2, ax=axe, fraction=0.044, pad=0.02)
    cb2.set_label(f"share of hazard-specific {loss_name} (%)", fontsize=7.0)
    cb2.ax.tick_params(labelsize=6.2)
    boxed(axe)

    # f-h. GDP-loss scaling, faceted by independently evaluated hazards.
    subgs = gs[2, :].subgridspec(1, 3, wspace=0.25)
    bottom_letters = ["f", "g", "h"]

    def annotate_top10_near(ax, label_rows):
        if label_rows.empty:
            return
        xlo, xhi = ax.get_xlim()
        ylo, yhi = ax.get_ylim()
        lxlo, lxhi = np.log10([xlo, xhi])
        lylo, lyhi = np.log10([ylo, yhi])
        dx_cycle = np.array([-0.12, 0.12, -0.10, 0.10, -0.16, 0.16, -0.08, 0.08, -0.18, 0.18])
        dy_cycle = np.array([0.12, 0.11, -0.12, -0.11, 0.04, 0.04, -0.18, -0.18, 0.18, 0.18])
        texts, target_x, target_y = [], [], []
        for idx, (_, r) in enumerate(label_rows.reset_index(drop=True).iterrows()):
            tx = float(r["gdp_ssp245_2081_2100_usd2005yr"])
            ty = float(r[loss_col])
            px = float(np.clip(tx * (10 ** dx_cycle[idx]), xlo * 1.08, xhi / 1.08))
            py = float(np.clip(ty * (10 ** dy_cycle[idx]), ylo * 1.12, yhi / 1.12))
            texts.append(ax.text(
                px, py, city_en(r["city"], r["city_id"]),
                fontsize=5.15,
                ha="center",
                va="center",
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.72, pad=0.12),
                zorder=6,
            ))
            target_x.append(tx)
            target_y.append(ty)
        if adjust_text is not None and texts:
            adjust_text(
                texts,
                x=target_x,
                y=target_y,
                target_x=target_x,
                target_y=target_y,
                ax=ax,
                prevent_crossings=True,
                ensure_inside_axes=True,
                expand=(1.18, 1.32),
                force_text=(0.18, 0.26),
                force_static=(0.08, 0.12),
                force_pull=(0.03, 0.05),
                force_explode=(0.10, 0.18),
                max_move=(12, 12),
                iter_lim=260,
                min_arrow_len=3,
                arrowprops=dict(arrowstyle="-", lw=0.28, color="#555555", shrinkA=1, shrinkB=2),
            )
        else:
            for txt, tx, ty in zip(texts, target_x, target_y):
                ax.annotate(
                    "",
                    xy=(tx, ty),
                    xytext=txt.get_position(),
                    arrowprops=dict(arrowstyle="-", lw=0.28, color="#555555", shrinkA=1, shrinkB=2),
                    annotation_clip=False,
                )

    for k, h in enumerate(hazards):
        ax = fig.add_subplot(subgs[0, k])
        m = allh[(allh["hazard"] == h) & (allh[loss_col] > 0)].copy()
        x = m["gdp_ssp245_2081_2100_usd2005yr"].clip(lower=1).to_numpy(float)
        yv = m[loss_col].clip(lower=1).to_numpy(float)
        pop = m["population_2025"].fillna(0).clip(lower=0).to_numpy(float)
        sizes = 8 + 44 * np.sqrt(pop / max(pop.max(), 1))
        ax.scatter(x, yv, s=sizes, color=hazard_colors[h], alpha=0.58, edgecolor="white", lw=0.25)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(max(x.min() / 1.6, 1), x.max() * 1.75)
        ax.set_ylim(max(yv.min() / 2.2, 1), yv.max() * 4.2)
        ax.xaxis.set_major_locator(mticker.LogLocator(base=10, numticks=4))
        ax.xaxis.set_major_formatter(mticker.LogFormatterMathtext(base=10))
        ax.xaxis.set_minor_formatter(mticker.NullFormatter())
        ax.yaxis.set_major_locator(mticker.LogLocator(base=10, numticks=5))
        ax.yaxis.set_major_formatter(mticker.LogFormatterMathtext(base=10))
        ax.yaxis.set_minor_formatter(mticker.NullFormatter())
        if len(m) > 4:
            lx, ly = np.log10(x), np.log10(yv)
            slope, intercept, rr, pp, _ = stats.linregress(lx, ly)
            xx = np.linspace(lx.min(), lx.max(), 120)
            ax.plot(10**xx, 10**(intercept + slope * xx), color="#252525", lw=1.05)
            ptxt = "p<0.01" if pp < 0.01 else f"p={pp:.2f}"
            ax.text(0.05, 0.88, f"R={rr:.2f}\n{ptxt}", transform=ax.transAxes, fontsize=7.2, va="top")
        label_rows = m.nlargest(10, loss_col).reset_index(drop=True)
        annotate_top10_near(ax, label_rows)
        ax.set_title(h, fontsize=9.0, fontweight="bold", color=hazard_colors[h])
        ax.set_xlabel("GDP (USD 2005/yr)")
        if k == 0:
            ax.set_ylabel(f"{loss_name} (RMB)")
        else:
            ax.set_ylabel("")
        panel_label(ax, bottom_letters[k])
        ax.grid(color="#e6e6e6", lw=0.55)
        boxed(ax)

    plt.subplots_adjust(left=0.07, right=0.965, top=0.955, bottom=0.075)
    save(fig, output_name)


def fig5(city_rows, city, priority, hazard_city):
    final_hazard = calibrate_coastal_by_rogers2025(river_threshold_adjusted_city_hazard(hazard_city))
    d = final_hazard[final_hazard["ssp_file"] == "ssp245"].copy()
    hazards = ["River flooding", "Coastal flooding", "Landslides"]
    for col in ["plp_yuan", "slp_yuan", "ilp_yuan"]:
        d[col] = pd.to_numeric(d[col], errors="coerce").fillna(0)

    base = city[["city_id", "city", "province", "region", "urban_cluster", "lon", "lat"]].copy()
    base["city_id"] = base["city_id"].astype(str)
    pivots = {}
    for col in ["plp_yuan", "slp_yuan", "ilp_yuan"]:
        piv = d.pivot_table(index="city_id", columns="hazard", values=col, aggfunc="sum").fillna(0)
        for h in hazards:
            if h not in piv.columns:
                piv[h] = 0
        pivots[col] = piv[hazards]
    base = base.set_index("city_id")
    base["max_plp"] = pivots["plp_yuan"].max(axis=1)
    base["max_slp"] = pivots["slp_yuan"].max(axis=1)
    base["max_ilp"] = pivots["ilp_yuan"].max(axis=1)

    def pct_rank(series):
        return np.log1p(series).rank(method="average", pct=True).fillna(0)

    base["asset_index"] = pct_rank(base["max_plp"])
    base["slp_index"] = pct_rank(base["max_slp"])
    base["ilp_index"] = pct_rank(base["max_ilp"])
    base["service_index"] = 0.5 * base["slp_index"] + 0.5 * base["ilp_index"]
    base["priority_score"] = 0.5 * base["asset_index"] + 0.5 * base["service_index"]
    hi_asset = base["asset_index"] >= 0.75
    hi_service = base["service_index"] >= 0.75
    base["priority_type"] = np.select(
        [hi_asset & hi_service, ~hi_asset & hi_service, hi_asset & ~hi_service],
        ["Protect critical corridors", "Improve redundancy", "Harden exposed assets"],
        default="Monitor and maintain",
    )
    ilp = pivots["ilp_yuan"].reindex(base.index).fillna(0)
    ilp_sum = ilp.sum(axis=1)
    base["dominant_hazard"] = ilp.idxmax(axis=1)
    base.loc[ilp_sum <= 0, "dominant_hazard"] = "No service loss"
    base["dominance_ratio"] = ilp.max(axis=1) / ilp_sum.replace(0, np.nan)
    base["risk_mode"] = np.where(base["dominance_ratio"] >= 0.75, "Single-hazard dominated", "Multi-hazard relevant")
    base = base.reset_index()
    base.to_csv(OUT / "fig5_city_adaptation_priorities.csv", index=False, encoding="utf-8-sig")

    cluster_en = {
        "长三角": "Yangtze River Delta", "珠三角": "Pearl River Delta",
        "京津冀": "Beijing-Tianjin-Hebei", "成渝": "Chengdu-Chongqing",
        "长江中游": "Middle Yangtze", "中原": "Central Plains",
        "关中": "Guanzhong", "其他城市": "Other cities",
    }
    priority_colors = {
        "Protect critical corridors": "#d73027",
        "Improve redundancy": "#4575b4",
        "Harden exposed assets": "#fdae61",
        "Monitor and maintain": "#d9d9d9",
    }

    fig = plt.figure(figsize=(13.2, 8.1))
    outer = fig.add_gridspec(2, 1, height_ratios=[1.42, 1.0], hspace=0.16)
    top_gs = outer[0].subgridspec(1, 2, width_ratios=[1.78, 1.25], wspace=0.10)
    bottom_gs = outer[1].subgridspec(1, 4, width_ratios=[1.0, 1.0, 1.0, 1.0], wspace=0.36)

    def boxed(ax):
        for sp in ax.spines.values():
            sp.set_visible(True)
            sp.set_color("#333333")
            sp.set_linewidth(0.72)

    def panel_label(ax, label, y=1.02):
        ax.text(0.0, y, label, transform=ax.transAxes, ha="left", va="bottom",
                fontsize=8.5, fontweight="bold", clip_on=False)

    axa = fig.add_subplot(top_gs[0, 0])
    ptype_map = base.set_index("city_id")["priority_type"].to_dict()
    if fig1_service is not None and hasattr(fig1_service, "PROVINCES"):
        for name, geom in fig1_service.PROVINCES:
            ps = fig1_service.patches_for_geom(geom, simplify=0.035)
            face = "#e6e9e8" if name == "台湾省" else "#eeeeee"
            pc0 = PatchCollection(ps, facecolor=face, edgecolor="#cfd5d2", linewidth=0.12, zorder=0)
            axa.add_collection(pc0)
    patches, colors = [], []
    for r in city_rows:
        ps = v1.patches_for_geom(r["geometry"], simplify=0.04)
        patches.extend(ps)
        colors.extend([priority_colors.get(ptype_map.get(str(r["city_id"])), "#eeeeee")] * len(ps))
    pc = PatchCollection(patches, facecolor=colors, edgecolor="#a8a8a8", linewidth=0.11, zorder=1)
    axa.add_collection(pc)
    clean_map(axa)
    axa.set_anchor("W")
    boxed(axa)
    if fig1_service is not None and hasattr(fig1_service, "add_scs_inset"):
        try:
            fig1_service.add_scs_inset(axa)
        except Exception:
            pass
    panel_label(axa, "a")
    handles = [Line2D([0], [0], marker="s", color="none", markerfacecolor=priority_colors[k], markersize=7, label=k)
               for k in priority_colors]
    axa.legend(handles=handles, frameon=False, loc="lower left", fontsize=6.4)

    axb = fig.add_subplot(top_gs[0, 1])

    def priority_display(v):
        arr = np.asarray(v, dtype=float)
        return np.where(arr <= 0.75, arr / 1.5, 0.5 + (arr - 0.75) / 0.5)

    tick_vals = np.array([0.00, 0.25, 0.50, 0.75, 0.875, 1.00])
    tick_pos = priority_display(tick_vals)
    axb.axhspan(0.5, 1.0, color="#eaf2fb", zorder=0)
    axb.axvspan(0.5, 1.0, color="#fff2df", zorder=0)
    for ptype, g in base.groupby("priority_type"):
        axb.scatter(priority_display(g["asset_index"]), priority_display(g["service_index"]),
                    s=11 + 36 * g["priority_score"],
                    color=priority_colors[ptype], alpha=0.72, edgecolor="white", lw=0.25, label=ptype)
    axb.axhline(0.5, color="#777777", lw=0.75)
    axb.axvline(0.5, color="#777777", lw=0.75)
    axb.set_xlim(0, 1.0)
    axb.set_ylim(0, 1.0)
    axb.set_xticks(tick_pos)
    axb.set_yticks(tick_pos)
    axb.set_xticklabels(["0", "0.25", "0.50", "0.75", "0.875", "1.0"])
    axb.set_yticklabels(["0", "0.25", "0.50", "0.75", "0.875", "1.0"])
    axb.set_xlabel("Physical asset exposure index")
    axb.set_ylabel("Service-loss criticality index")
    axb.text(0.57, 0.94, "Protect\ncritical corridors", fontsize=6.5, fontweight="bold", va="top")
    axb.text(0.08, 0.94, "Improve\nredundancy", fontsize=6.5, fontweight="bold", va="top")
    axb.text(0.57, 0.08, "Harden\nassets", fontsize=6.5, fontweight="bold")
    axb.text(0.08, 0.08, "Monitor", fontsize=6.5, fontweight="bold")
    panel_label(axb, "b")
    axb.grid(color="#e6e6e6", lw=0.55)
    boxed(axb)

    axc = fig.add_subplot(bottom_gs[0, 0])
    cl = base[base["urban_cluster"] != "其他城市"].copy()
    cl["cluster_en"] = cl["urban_cluster"].map(cluster_en).fillna(cl["urban_cluster"])
    order = ["Yangtze River Delta", "Pearl River Delta", "Beijing-Tianjin-Hebei",
             "Middle Yangtze", "Chengdu-Chongqing", "Central Plains", "Guanzhong"]
    port = cl.groupby(["cluster_en", "priority_type"]).size().unstack(fill_value=0)
    port = port.reindex([o for o in order if o in port.index])
    port = port.div(port.sum(axis=1).replace(0, np.nan), axis=0) * 100
    cols = list(priority_colors)
    port = port.reindex(columns=cols, fill_value=0)
    bottom = np.zeros(len(port))
    y = np.arange(len(port))
    for c in cols:
        vals = port[c].to_numpy(float)
        axc.barh(y, vals, left=bottom, color=priority_colors[c], height=0.72, label=c)
        bottom += vals
    high = base[base["priority_score"] >= base["priority_score"].quantile(0.90)].copy()
    high["cluster_en"] = high["urban_cluster"].map(cluster_en).fillna(high["urban_cluster"])
    high_counts = high.groupby("cluster_en").size().reindex(port.index).fillna(0).to_numpy(float)
    axc.set_yticks(y)
    axc.set_yticklabels(port.index, fontsize=6.1)
    axc.set_xlim(0, 100)
    axc.set_xlabel("Share of cities (%)")
    panel_label(axc, "c", y=1.14)
    axc.grid(axis="x", color="#e6e6e6", lw=0.55)
    boxed(axc)
    axc2 = axc.twiny()
    axc2.plot(high_counts, y, color="#7f0000", marker="o", ms=3.8, lw=1.2, zorder=5)
    for yy, val in zip(y, high_counts):
        if val > 0:
            axc2.text(val + 0.25, yy, f"{int(val)}", color="#7f0000", fontsize=5.8, va="center")
    axc2.set_xlim(0, max(1.0, float(np.nanmax(high_counts)) * 1.22))
    axc2.set_xlabel("Top-decile priority cities", color="#7f0000", labelpad=3)
    axc2.tick_params(axis="x", colors="#7f0000", labelsize=5.8, pad=1)
    for sp in axc2.spines.values():
        sp.set_visible(False)

    axd = fig.add_subplot(bottom_gs[0, 2])
    top = base.nlargest(14, "priority_score").sort_values("priority_score")
    labels = [city_en(r.city, r.city_id) for r in top.itertuples(index=False)]
    bar_colors = [HAZARD_COLORS.get(h, "#bdbdbd") for h in top["dominant_hazard"]]
    axd.barh(labels, top["priority_score"], color=bar_colors, height=0.66)
    axd.set_xlabel("Priority score")
    panel_label(axd, "e")
    axd.tick_params(axis="y", labelsize=5.5)
    axd.grid(axis="x", color="#e6e6e6", lw=0.55)
    boxed(axd)

    axe = fig.add_subplot(bottom_gs[0, 1])
    ratio = base["dominance_ratio"].dropna().sort_values().to_numpy(float)
    x = np.arange(1, len(ratio) + 1)
    axe.plot(x, ratio * 100, color="#4d4d4d", lw=1.25)
    axe.axhline(75, color="#fdae61", ls="--", lw=0.9)
    axe.axhline(95, color="#d73027", ls="--", lw=0.9)
    multi_share = np.mean(ratio < 0.75) * 100 if ratio.size else 0
    axe.text(0.05, 0.18, f"{multi_share:.0f}% multi-hazard\nrelevant cities", transform=axe.transAxes, fontsize=6.7)
    axe.set_ylim(30, 103)
    axe.set_xlabel("Cities ranked by single-hazard dominance")
    axe.set_ylabel("Dominant hazard share of IL (%)")
    panel_label(axe, "d")
    axe.grid(color="#e6e6e6", lw=0.55)
    boxed(axe)

    axf = fig.add_subplot(bottom_gs[0, 3])
    hshare = base[base["dominant_hazard"].isin(hazards)].groupby(["priority_type", "dominant_hazard"]).size().unstack(fill_value=0)
    hshare = hshare.reindex(cols).fillna(0)
    hshare = hshare.div(hshare.sum(axis=1).replace(0, np.nan), axis=0) * 100
    yy = np.arange(len(hshare))
    left = np.zeros(len(hshare))
    for h in hazards:
        vals = hshare.get(h, pd.Series(0, index=hshare.index)).to_numpy(float)
        axf.barh(yy, vals, left=left, color=HAZARD_COLORS[h], height=0.70, label=h)
        left += vals
    axf.set_yticks(yy)
    axf.set_yticklabels([s.replace(" critical ", "\ncritical ").replace(" exposed ", "\nexposed ").replace(" and ", "\nand ")
                         for s in hshare.index], fontsize=6.0)
    axf.set_xlim(0, 100)
    axf.set_xlabel("Share of cities (%)")
    panel_label(axf, "f")
    axf.grid(axis="x", color="#e6e6e6", lw=0.55)
    boxed(axf)

    hazard_handles = [Line2D([0], [0], marker="s", color="none", markerfacecolor=HAZARD_COLORS[h], markersize=6.2, label=h)
                      for h in hazards]
    priority_handles = [Line2D([0], [0], marker="s", color="none", markerfacecolor=priority_colors[k], markersize=6.2, label=k)
                        for k in priority_colors]
    fig.legend(
        handles=priority_handles + hazard_handles,
        frameon=False, ncol=7, loc="lower center", bbox_to_anchor=(0.50, 0.018), fontsize=6.1,
    )
    plt.subplots_adjust(left=0.095, right=0.910, top=0.930, bottom=0.105)
    fig.canvas.draw()
    posa = axa.get_position()
    posb = axb.get_position()
    axb.set_position([posb.x0, posa.y0, posb.width, posa.height])
    save(fig, "fig5_v2_multihazard_adaptation_strategy")


def contact_sheet():
    from PIL import Image, ImageDraw
    names = [
        "fig1_v2_urban_rail_connectivity_framework.png",
        "fig2_v2_city_hotspot_shift_and_contributions.png",
        "fig3_v2_service_flow_cascading_mechanisms.png",
        "fig4_v2_city_inequality_gdp_and_service_loss.png",
        "fig5_v2_multihazard_adaptation_strategy.png",
    ]
    thumbs = []
    for n in names:
        p = OUT / n
        img = Image.open(p).convert("RGB")
        img.thumbnail((560, 380))
        can = Image.new("RGB", (590, 430), "white")
        can.paste(img, ((590 - img.width) // 2, 16))
        ImageDraw.Draw(can).text((10, 400), n, fill="black")
        thumbs.append(can)
    sheet = Image.new("RGB", (1180, 1290), "white")
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % 2) * 590, (i // 2) * 430))
    sheet.save(OUT / "contact_sheet_v2.png")


def sync_latest_fig1_fig2():
    """Use the latest service-only Fig. 1 and PLP/SLP/ILP Fig. 2 designs."""
    if fig1_service is not None and hasattr(fig1_service, "make_figure"):
        fig1_service.make_figure()
        src = fig1_service.OUT / "fig1_service_only_english"
        for ext in [".png", ".pdf"]:
            p = src.with_suffix(ext)
            if p.exists():
                shutil.copy2(p, OUT / f"fig1_v2_urban_rail_connectivity_framework{ext}")
        for ext in [".md", ".txt"]:
            p = fig1_service.OUT / f"fig1_service_only_english_legend{ext}"
            if p.exists():
                shutil.copy2(p, OUT / f"fig1_v2_urban_rail_connectivity_framework_legend{ext}")
    if fig2_latest is not None and hasattr(fig2_latest, "make_figure"):
        fig2_latest.make_figure()
        src = fig2_latest.OUT / "fig2_v3_plp_slp_ilp_framework_and_relationships"
        for ext in [".png", ".pdf"]:
            p = src.with_suffix(ext)
            if p.exists():
                shutil.copy2(p, OUT / f"fig2_v2_city_hotspot_shift_and_contributions{ext}")


def write_story_note():
    txt = """# Nature Cities main-figure redesign v2

Storyline:
1. Fig. 1 defines the baseline passenger rail service geography: service intensity, hubs, urban-cluster service concentration and strongest intercity links. It intentionally excludes PL information.
2. Fig. 2 defines and maps PLP, SLP and ILP as loss potentials before a specific disaster event is imposed, using consistent blue, green and orange-red metric colours.
3. Fig. 3 opens the service-flow model behind SLP/ILP by showing rerouting, cancellation mechanisms, operational redundancy and sensitivity.
4. Fig. 4 evaluates independent single-hazard disaster losses, using PL, SL and IL to distinguish realised conditional losses from potentials.
5. Fig. 5 translates the hazard-conditioned PL/SL/IL results into city adaptation priorities and dominant-hazard strategy classes.

Design choices follow the reference Word document: map + ranking + contribution + relationship panels, using compact multi-panel figures that can stand alone while forming a complete narrative sequence.
"""
    (OUT / "nature_cities_v2_story_and_design_note.md").write_text(txt, encoding="utf-8")


def package():
    with zipfile.ZipFile(OUT / "nature_cities_main_figures_v2_outputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in OUT.glob("*"):
            if p.suffix.lower() in {".png", ".pdf", ".csv", ".md"}:
                z.write(p, arcname=p.name)


def main():
    setup()
    city_rows, city_geoms, city, city_hazard, grid, edge, priority = data()
    fig1(city_rows, city, grid, edge)
    fig2(city_rows, city)
    sync_latest_fig1_fig2()
    setup()
    fig3(city, edge)
    fig4(city, city_hazard)
    fig4(
        city,
        city_hazard,
        loss_col="slp_yuan",
        loss_name="SL",
        output_name="figS4_v2_city_inequality_gdp_and_systemic_loss",
    )
    fig4(
        city,
        city_hazard,
        loss_col="plp_yuan",
        loss_name="PL",
        output_name="figS4adj_v2_city_inequality_gdp_and_physical_asset_loss",
    )
    fig5(city_rows, city, priority, city_hazard)
    contact_sheet()
    write_story_note()
    package()
    print(f"v2 figures written to {OUT}")


if __name__ == "__main__":
    main()
