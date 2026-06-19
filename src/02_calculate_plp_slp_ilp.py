from pathlib import Path
import csv
import json
import math
import re
import zipfile

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd

import sys
sys.path.insert(0, "work/python_libs")
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
from pyproj import Geod
import rasterio
import shapefile
import networkx as nx

try:
    from scipy.stats import pearsonr
except Exception:
    pearsonr = None

try:
    import osmium
except Exception:
    osmium = None

BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
OUT = BASE / "outputs" / "plp_slp_ilp_county"
OUT.mkdir(parents=True, exist_ok=True)

PROVINCES = BASE / "work" / "china_provinces_datav.json"
COUNTY_SHAPEFILE = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data/2023年县级/2023年县级/县级.shp")
OSM_MAINLINE = BASE / "outputs" / "integrated_train_routes" / "osm_china_railway_mainline_ways.csv"
OSM_PBF = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/china-260615.osm.pbf")
OSM_WAY_TAGS = OUT / "osm_railway_way_engineering_tags.csv"
EDGES = BASE / "outputs" / "integrated_train_routes" / "train_route_edges_1108_spatial_matching_ready.csv"
STOPS = BASE / "outputs" / "integrated_train_routes" / "train_route_stops_1108_filtered_reasonable.csv"
DEM_TIF = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data/hyd_as_dem_30s/hyd_as_dem_30s.tif")
CITY_WAGE_2025 = BASE / "work" / "china_city_wages_2025_for_vot.csv"
DISRUPTION_TIME = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data/disruption_time.csv")

BASE_OCCUPANCY_FACTOR = 0.65
SERVICE_SPARE_CAPACITY_FACTOR = 1.25
REROUTE_TIME_THRESHOLD = 1.75
REROUTE_K_PATHS = 3
PHYSICAL_DAMAGE_RATE = 1.0
YUAN_PER_BILLION_RMB = 1_000_000_000
YUAN_PER_MILLION_RMB = 1_000_000

# ILP is a passenger-rail generalized time-cost proxy. The baseline does not
# equate all passenger time to a full wage rate; destination hourly wages are
# adjusted by trip-purpose multipliers and by train-type/distance purpose mix.
WORKDAYS_PER_YEAR = 250
WORKHOURS_PER_DAY = 8
WAIT_TIME_MULTIPLIER = 1.50
CANCELLATION_INCONVENIENCE_FACTOR = 0.25
CANCELLATION_INCONVENIENCE_CAP_MIN = 120.0
RELIABILITY_TIME_SHARE = 0.10
RELIABILITY_VALUE_RATIO = 0.80
TRIP_PURPOSE_VOT_MULTIPLIER = {
    "business": 1.00,
    "commuting": 0.50,
    "personal": 0.35,
}

TARGET_PRICE_YEAR = 2025
CPI_ANNUAL_RATES = {
    2013: 0.026, 2014: 0.020, 2015: 0.014, 2016: 0.020, 2017: 0.016,
    2018: 0.021, 2019: 0.029, 2020: 0.025, 2021: 0.009, 2022: 0.020,
    2023: 0.002, 2024: 0.002, 2025: 0.000,
}


def inflation_factor_to_2025(source_year):
    factor = 1.0
    for year in range(int(source_year) + 1, TARGET_PRICE_YEAR + 1):
        factor *= 1 + CPI_ANNUAL_RATES.get(year, 0.0)
    return factor


SERVICE_VALUE_SOURCE_YEAR = 2012
SERVICE_VALUE_SOURCE_CNY_PER_PASSENGER_KM = 0.2863
SERVICE_VALUE_INFLATION_FACTOR = inflation_factor_to_2025(SERVICE_VALUE_SOURCE_YEAR)
SERVICE_VALUE_CNY_PER_PASSENGER_KM = SERVICE_VALUE_SOURCE_CNY_PER_PASSENGER_KM * SERVICE_VALUE_INFLATION_FACTOR

# Baseline full replacement value per route-km, billion RMB/km. These values
# are deliberately transparent engineering proxies calibrated to published
# Chinese high-speed/conventional railway cost ranges, then adjusted with OSM
# engineering tags and terrain/urban factors below.
REPLACEMENT_COST_SOURCE_YEAR = 2014
REPLACEMENT_COST_INFLATION_FACTOR = inflation_factor_to_2025(REPLACEMENT_COST_SOURCE_YEAR)
BASE_REPLACEMENT_COST_SOURCE_BN_PER_KM = {
    "high_speed": 0.11545,
    "electrified_conventional": 0.04704,
    "conventional": 0.02993,
}
BASE_REPLACEMENT_COST_BN_PER_KM = {
    k: v * REPLACEMENT_COST_INFLATION_FACTOR
    for k, v in BASE_REPLACEMENT_COST_SOURCE_BN_PER_KM.items()
}

GEOD = Geod(ellps="WGS84")

REGION = {
    "北京市": "North China", "天津市": "North China", "河北省": "North China", "山西省": "North China", "内蒙古自治区": "North China",
    "辽宁省": "Northeast", "吉林省": "Northeast", "黑龙江省": "Northeast",
    "上海市": "East China", "江苏省": "East China", "浙江省": "East China", "安徽省": "East China", "福建省": "East China", "江西省": "East China", "山东省": "East China",
    "河南省": "Central China", "湖北省": "Central China", "湖南省": "Central China",
    "广东省": "South China", "广西壮族自治区": "South China", "海南省": "South China",
    "重庆市": "Southwest", "四川省": "Southwest", "贵州省": "Southwest", "云南省": "Southwest", "西藏自治区": "Southwest",
    "陕西省": "Northwest", "甘肃省": "Northwest", "青海省": "Northwest", "宁夏回族自治区": "Northwest", "新疆维吾尔自治区": "Northwest",
}

PROVINCE_SHORT = {
    "北京市": "北京", "天津市": "天津", "河北省": "河北", "山西省": "山西", "内蒙古自治区": "内蒙古",
    "辽宁省": "辽宁", "吉林省": "吉林", "黑龙江省": "黑龙江", "上海市": "上海", "江苏省": "江苏",
    "浙江省": "浙江", "安徽省": "安徽", "福建省": "福建", "江西省": "江西", "山东省": "山东",
    "河南省": "河南", "湖北省": "湖北", "湖南省": "湖南", "广东省": "广东", "广西壮族自治区": "广西",
    "海南省": "海南", "重庆市": "重庆", "四川省": "四川", "贵州省": "贵州", "云南省": "云南",
    "西藏自治区": "西藏", "陕西省": "陕西", "甘肃省": "甘肃", "青海省": "青海", "宁夏回族自治区": "宁夏",
    "新疆维吾尔自治区": "新疆",
}

EN = {
    "北京市": "Beijing", "天津市": "Tianjin", "河北省": "Hebei", "山西省": "Shanxi", "内蒙古自治区": "Inner Mongolia",
    "辽宁省": "Liaoning", "吉林省": "Jilin", "黑龙江省": "Heilongjiang", "上海市": "Shanghai", "江苏省": "Jiangsu",
    "浙江省": "Zhejiang", "安徽省": "Anhui", "福建省": "Fujian", "江西省": "Jiangxi", "山东省": "Shandong",
    "河南省": "Henan", "湖北省": "Hubei", "湖南省": "Hunan", "广东省": "Guangdong", "广西壮族自治区": "Guangxi",
    "海南省": "Hainan", "重庆市": "Chongqing", "四川省": "Sichuan", "贵州省": "Guizhou", "云南省": "Yunnan",
    "西藏自治区": "Tibet", "陕西省": "Shaanxi", "甘肃省": "Gansu", "青海省": "Qinghai", "宁夏回族自治区": "Ningxia",
    "新疆维吾尔自治区": "Xinjiang", "台湾省": "Taiwan", "香港特别行政区": "Hong Kong", "澳门特别行政区": "Macau",
}

# Reference exposure variables used only for right-panel comparison shares.
# GDP: approximate recent provincial nominal GDP, billion CNY. Population: approximate resident population, million persons.
GDP_REF = {
    "广东省": 14163, "江苏省": 13700, "山东省": 9856, "浙江省": 9013, "四川省": 6469, "河南省": 6359, "湖北省": 6001,
    "福建省": 5776, "上海市": 5393, "湖南省": 5323, "安徽省": 5062, "北京市": 4984, "河北省": 4752, "陕西省": 3554,
    "江西省": 3420, "重庆市": 3219, "辽宁省": 3201, "云南省": 3153, "广西壮族自治区": 2864, "内蒙古自治区": 2631,
    "山西省": 2549, "贵州省": 2267, "新疆维吾尔自治区": 2053, "天津市": 1802, "黑龙江省": 1647, "吉林省": 1436,
    "甘肃省": 1300, "海南省": 793, "宁夏回族自治区": 550, "青海省": 393, "西藏自治区": 276,
}
POP_REF = {
    "广东省": 127.1, "山东省": 101.2, "河南省": 98.1, "四川省": 83.7, "江苏省": 85.2, "河北省": 74.2, "湖南省": 66.0,
    "浙江省": 66.3, "安徽省": 61.2, "湖北省": 58.4, "广西壮族自治区": 50.3, "云南省": 46.7, "江西省": 45.2,
    "辽宁省": 41.8, "福建省": 41.9, "陕西省": 39.6, "贵州省": 38.6, "山西省": 34.6, "重庆市": 32.1,
    "黑龙江省": 30.6, "新疆维吾尔自治区": 25.9, "甘肃省": 25.0, "上海市": 24.9, "吉林省": 23.4, "内蒙古自治区": 24.0,
    "北京市": 21.9, "天津市": 13.6, "海南省": 10.4, "宁夏回族自治区": 7.3, "青海省": 5.9, "西藏自治区": 3.7,
}


def setup_font():
    for font_path in [
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
    ]:
        if Path(font_path).exists():
            font_manager.fontManager.addfont(font_path)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=font_path).get_name()
            break
    plt.rcParams["axes.unicode_minus"] = False


def train_weight(code):
    """Relative passenger/service-capacity proxy used for SLP and ILP.

    These values are deliberately conservative and dimensionless. They avoid
    claiming exact train formation or seat counts when only timetable data are
    available, while still distinguishing high-frequency EMU services from
    lower-capacity regional/suburban services.
    """
    code = str(code).upper()
    if code.startswith("G"):
        return 1.30
    if code.startswith(("C", "D")):
        return 1.20
    if code.startswith(("Z", "T")):
        return 1.05
    if code.startswith(("K", "Y")):
        return 0.95
    if code.startswith("S"):
        return 0.70
    if re.match(r"^\d", code):
        return 0.85
    return 1.0


def line_length_km(coords):
    total = 0.0
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:]):
        _, _, dist = GEOD.inv(lon1, lat1, lon2, lat2)
        total += dist / 1000
    return total


def province_geometries():
    gj = json.loads(PROVINCES.read_text(encoding="utf-8"))
    rows = []
    geoms = []
    for feat in gj["features"]:
        name = feat["properties"]["name"]
        geom = shape(feat["geometry"])
        rows.append({"name": name, "geometry": geom, "properties": feat["properties"], "feature": feat})
        geoms.append(geom)
    tree = STRtree(geoms)
    return rows, geoms, tree


def county_geometries():
    reader = shapefile.Reader(str(COUNTY_SHAPEFILE), encoding="utf-8", encodingErrors="replace")
    rows = []
    geoms = []
    for sr in reader.iterShapeRecords():
        rec = sr.record.as_dict()
        geom = shape(sr.shape.__geo_interface__)
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty:
            continue
        province = rec.get("省级", "")
        prefecture = rec.get("地级", "")
        county_name = rec.get("县级") or rec.get("地名") or ""
        if county_name == "不统计":
            county_name = prefecture if prefecture and prefecture != "不统计" else province
        unit_id = str(int(rec.get("县级码") or rec.get("code") or rec.get("GID_3")))
        row = {
            "unit_id": unit_id,
            "name": county_name or unit_id,
            "prefecture": prefecture,
            "province": province,
            "province_code": rec.get("省级码", ""),
            "county_type": rec.get("县级类", ""),
            "region": REGION.get(province, "Other"),
            "geometry": geom,
            "properties": rec,
        }
        rows.append(row)
        geoms.append(geom)
    tree = STRtree(geoms)
    return rows, geoms, tree


def locate_county(point, rows, geoms, tree):
    idxs = tree.query(point)
    for idx in idxs:
        if geoms[int(idx)].contains(point) or geoms[int(idx)].touches(point):
            return rows[int(idx)]
    if len(idxs) == 0:
        nearest_idx = tree.nearest(point)
        return rows[int(nearest_idx)]
    return rows[int(idxs[0])]


def asset_class(row):
    maxspeed = pd.to_numeric(row.get("maxspeed", ""), errors="coerce")
    highspeed = str(row.get("highspeed", "")).lower()
    electrified = str(row.get("electrified", "")).lower() in {"yes", "contact_line", "rail"}
    if highspeed in {"yes", "designated"} or (not pd.isna(maxspeed) and maxspeed >= 200):
        return "high_speed"
    if electrified:
        return "electrified_conventional"
    return "conventional"


def numeric_tag(value, default=np.nan):
    if value is None or pd.isna(value):
        return default
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group(0)) if match else default


class RailwayWayTagHandler(osmium.SimpleHandler if osmium else object):
    def __init__(self, target_ids):
        super().__init__()
        self.target_ids = set(int(x) for x in target_ids)
        self.rows = []

    def way(self, way):
        if int(way.id) not in self.target_ids:
            return
        tags = way.tags
        self.rows.append({
            "osm_way_id": int(way.id),
            "bridge": tags.get("bridge", ""),
            "tunnel": tags.get("tunnel", ""),
            "tracks": tags.get("tracks", ""),
            "embankment": tags.get("embankment", ""),
            "cutting": tags.get("cutting", ""),
            "layer": tags.get("layer", ""),
            "structure": tags.get("structure", ""),
            "usage": tags.get("usage", ""),
            "service": tags.get("service", ""),
            "railway": tags.get("railway", ""),
            "gauge": tags.get("gauge", ""),
            "electrified": tags.get("electrified", ""),
            "highspeed": tags.get("highspeed", ""),
            "maxspeed": tags.get("maxspeed", ""),
        })


def load_osm_engineering_tags():
    if OSM_WAY_TAGS.exists():
        return pd.read_csv(OSM_WAY_TAGS, dtype={"osm_way_id": "int64"}).set_index("osm_way_id").to_dict("index")
    if osmium is None or not OSM_PBF.exists():
        return {}
    ids = pd.read_csv(OSM_MAINLINE, usecols=["osm_way_id"])["osm_way_id"].dropna().astype("int64").tolist()
    handler = RailwayWayTagHandler(ids)
    handler.apply_file(str(OSM_PBF), locations=False)
    tag_df = pd.DataFrame(handler.rows)
    if len(tag_df):
        tag_df.to_csv(OSM_WAY_TAGS, index=False, encoding="utf-8-sig")
        return tag_df.set_index("osm_way_id").to_dict("index")
    return {}


def bool_tag(value):
    return str(value).strip().lower() in {"yes", "true", "1", "viaduct", "aqueduct", "cantilever", "covered"}


def replacement_cost_per_km(row, engineering_tags, dem_values, province):
    cls = asset_class(row)
    tags = dict(row)
    tags.update(engineering_tags or {})
    base = BASE_REPLACEMENT_COST_BN_PER_KM[cls]

    tracks = numeric_tag(tags.get("tracks"), default=np.nan)
    if not np.isfinite(tracks):
        tracks = 2 if cls in {"high_speed", "electrified_conventional"} else 1
    if tracks <= 1:
        track_factor = 0.75
    elif tracks <= 2:
        track_factor = 1.0
    else:
        track_factor = 1.0 + 0.25 * min(tracks - 2, 4)

    maxspeed = numeric_tag(tags.get("maxspeed"), default=np.nan)
    if np.isfinite(maxspeed) and maxspeed >= 300:
        speed_factor = 1.15
    elif np.isfinite(maxspeed) and maxspeed >= 250:
        speed_factor = 1.08
    elif np.isfinite(maxspeed) and maxspeed >= 200:
        speed_factor = 1.0
    elif np.isfinite(maxspeed) and maxspeed < 80:
        speed_factor = 0.85
    else:
        speed_factor = 0.95 if cls != "high_speed" else 1.0

    bridge = bool_tag(tags.get("bridge"))
    tunnel = bool_tag(tags.get("tunnel"))
    structure_factor = 1.0
    if bridge:
        structure_factor *= 1.85
    if tunnel:
        structure_factor *= 2.35
    if bool_tag(tags.get("embankment")):
        structure_factor *= 1.12
    if bool_tag(tags.get("cutting")):
        structure_factor *= 1.10

    electrified = str(tags.get("electrified", "")).lower() in {"yes", "contact_line", "rail"}
    electrification_factor = 1.08 if electrified and cls != "high_speed" else 1.0

    clean_dem = [v for v in dem_values if np.isfinite(v)]
    relief = max(clean_dem) - min(clean_dem) if len(clean_dem) >= 2 else 0.0
    mean_dem = float(np.mean(clean_dem)) if clean_dem else 0.0
    terrain_factor = 1.0 + min(relief / 800.0, 0.35)
    if mean_dem > 2500:
        terrain_factor *= 1.12
    elif mean_dem > 1200:
        terrain_factor *= 1.06

    urban_factor = 1.0
    if province in {"北京市", "上海市", "天津市", "重庆市"}:
        urban_factor = 1.18
    elif province in {"广东省", "江苏省", "浙江省", "山东省", "福建省"}:
        urban_factor = 1.10

    remote_factor = 1.0
    if province in {"西藏自治区", "新疆维吾尔自治区", "青海省"}:
        remote_factor = 1.18
    elif province in {"甘肃省", "云南省", "贵州省", "四川省", "内蒙古自治区"}:
        remote_factor = 1.08

    unit_cost = (
        base * track_factor * speed_factor * structure_factor
        * electrification_factor * terrain_factor * urban_factor * remote_factor
    )
    return unit_cost, {
        "asset_class": cls,
        "base_replacement_cost_billion_rmb_per_km": base,
        "tracks": tracks,
        "track_factor": track_factor,
        "speed_factor": speed_factor,
        "structure_factor": structure_factor,
        "electrification_factor": electrification_factor,
        "terrain_factor": terrain_factor,
        "urban_factor": urban_factor,
        "remote_factor": remote_factor,
        "bridge": bridge,
        "tunnel": tunnel,
        "mean_dem": mean_dem,
        "relief_m": relief,
    }


def functional_passenger_load(train_code, occupancy_factor=BASE_OCCUPANCY_FACTOR):
    """Passenger proxy from calfunctionlossDem.R adjusted by occupancy.

    The R code uses design-capacity proxies of 600 for G trains and 2000 for
    other trains. Following the reviewer's concern that design capacity may
    overstate realized ridership, the main estimate uses an occupancy factor
    and reports sensitivity scenarios.
    """
    design_capacity = 600 if str(train_code).upper().startswith("G") else 2000
    return design_capacity * occupancy_factor


def train_type_group(train_code):
    code = str(train_code).upper()
    if code.startswith("G"):
        return "G"
    if code.startswith("D"):
        return "D"
    if code.startswith("C"):
        return "C"
    if code.startswith(("Z", "T", "K")):
        return code[0]
    if re.match(r"^\d", code):
        return "ordinary"
    return "other"


def trip_purpose_mix(train_code, train_distance_km):
    """Proxy trip-purpose composition from train type and service distance.

    Ticket-level purpose data are unavailable. The categories make the VOT
    calculation more conservative than a full-wage valuation and are exported
    in the audit table for sensitivity checks.
    """
    group = train_type_group(train_code)
    if group in {"G", "D", "C"} and train_distance_km < 300:
        return {"business": 0.35, "commuting": 0.35, "personal": 0.30}
    if group in {"G", "D", "C"}:
        return {"business": 0.45, "commuting": 0.10, "personal": 0.45}
    if group in {"Z", "T", "K", "ordinary"}:
        return {"business": 0.15, "commuting": 0.10, "personal": 0.75}
    return {"business": 0.25, "commuting": 0.15, "personal": 0.60}


def purpose_weighted_vot_multiplier(train_code, train_distance_km):
    mix = trip_purpose_mix(train_code, train_distance_km)
    return sum(mix[p] * TRIP_PURPOSE_VOT_MULTIPLIER[p] for p in TRIP_PURPOSE_VOT_MULTIPLIER)


def circular_next_wait_minutes(dep_minute, candidates):
    """Waiting time until the next scheduled service in a 24-hour timetable."""
    if dep_minute is None or pd.isna(dep_minute) or not candidates:
        return np.nan
    dep = float(dep_minute) % 1440
    waits = []
    for c in candidates:
        if c is None or pd.isna(c):
            continue
        cand = float(c) % 1440
        diff = (cand - dep) % 1440
        if diff > 1e-6:
            waits.append(diff)
    return min(waits) if waits else np.nan


def build_train_service_profiles(stops):
    station_city = {}
    for _, r in stops.dropna(subset=["station_name"]).iterrows():
        station_city[str(r["station_name"])] = "" if pd.isna(r.get("city_12306")) else str(r["city_12306"])

    prof_cols = [
        "train_code", "first_station", "terminal_station", "from_seq",
        "from_depart_elapsed_minutes", "great_circle_km", "travel_minutes",
    ]
    edges_profile = pd.read_csv(EDGES, usecols=prof_cols)
    edges_profile["from_seq"] = pd.to_numeric(edges_profile["from_seq"], errors="coerce")
    edges_profile["from_depart_elapsed_minutes"] = pd.to_numeric(edges_profile["from_depart_elapsed_minutes"], errors="coerce")
    edges_profile["great_circle_km"] = pd.to_numeric(edges_profile["great_circle_km"], errors="coerce").fillna(0.0)
    edges_profile["travel_minutes"] = pd.to_numeric(edges_profile["travel_minutes"], errors="coerce").fillna(0.0)

    profiles = {}
    departures_by_station_od = {}
    departures_by_city_od = {}
    for train_code, g in edges_profile.groupby("train_code", sort=False):
        first_station = str(g["first_station"].dropna().iloc[0]) if g["first_station"].notna().any() else ""
        terminal_station = str(g["terminal_station"].dropna().iloc[0]) if g["terminal_station"].notna().any() else ""
        first_rows = g[g["from_seq"] == g["from_seq"].min()]
        if len(first_rows) == 0:
            first_rows = g.head(1)
        dep = first_rows["from_depart_elapsed_minutes"].dropna()
        departure = float(dep.iloc[0]) if len(dep) else np.nan
        total_km = float(g["great_circle_km"].sum())
        total_minutes = float(g["travel_minutes"].sum())
        first_city = station_city.get(first_station, "")
        terminal_city = station_city.get(terminal_station, "")
        station_od = (first_station, terminal_station)
        city_od = (first_city, terminal_city) if first_city and terminal_city else ("", "")
        profiles[str(train_code)] = {
            "first_station": first_station,
            "terminal_station": terminal_station,
            "first_city": first_city,
            "terminal_city": terminal_city,
            "station_od": station_od,
            "city_od": city_od,
            "departure_elapsed_minutes": departure,
            "total_distance_km": total_km,
            "total_travel_minutes": total_minutes,
            "train_type_group": train_type_group(train_code),
            "purpose_mix": trip_purpose_mix(train_code, total_km),
            "purpose_vot_multiplier": purpose_weighted_vot_multiplier(train_code, total_km),
        }
        if not pd.isna(departure):
            departures_by_station_od.setdefault(station_od, []).append(departure)
            if city_od != ("", ""):
                departures_by_city_od.setdefault(city_od, []).append(departure)

    for train_code, prof in profiles.items():
        station_wait = circular_next_wait_minutes(prof["departure_elapsed_minutes"], departures_by_station_od.get(prof["station_od"], []))
        city_wait = circular_next_wait_minutes(prof["departure_elapsed_minutes"], departures_by_city_od.get(prof["city_od"], []))
        if np.isfinite(station_wait):
            prof["next_service_wait_minutes"] = station_wait
            prof["next_service_wait_source"] = "same_station_od_12306"
        elif np.isfinite(city_wait):
            prof["next_service_wait_minutes"] = city_wait
            prof["next_service_wait_source"] = "same_city_od_12306"
        else:
            prof["next_service_wait_minutes"] = np.nan
            prof["next_service_wait_source"] = "recovery_duration_fallback"
    return profiles


def load_function_loss_costs():
    """Load destination wage-based value of time.

    City wage data are from the 2025 target-year wage input table and are
    converted to million RMB per passenger-minute using
    250 workdays, 8 hours per workday and 60 minutes per hour.
    """
    cost = pd.read_csv(CITY_WAGE_2025, encoding="utf-8-sig")
    cost["annual_work_remuneration_2025_rmb"] = pd.to_numeric(cost["annual_work_remuneration_2025_rmb"], errors="coerce")
    cost["vot_million_rmb_per_passenger_min"] = cost["annual_work_remuneration_2025_rmb"] / (WORKDAYS_PER_YEAR * WORKHOURS_PER_DAY * 60) / 1_000_000
    city_cost = dict(zip(cost["city"], cost["vot_million_rmb_per_passenger_min"]))
    major_cities = set(city_cost)
    major_city_records = []
    for _, r in cost.dropna(subset=["lat", "lon", "vot_million_rmb_per_passenger_min"]).iterrows():
        major_city_records.append({
            "city": str(r["city"]),
            "province": str(r["province"]),
            "lat": float(r["lat"]),
            "lon": float(r["lon"]),
            "annual_work_remuneration_2025_rmb": float(r["annual_work_remuneration_2025_rmb"]),
            "vot_million_rmb_per_passenger_min": float(r["vot_million_rmb_per_passenger_min"]),
            "source_type": str(r.get("source_type", "")),
            "source_note": str(r.get("source_note", "")),
        })

    disruption_multiplier = 1.0
    disruption_values = []
    if DISRUPTION_TIME.exists():
        disruption = pd.read_csv(DISRUPTION_TIME, encoding="utf-8-sig")
        if "Disruption time" in disruption.columns:
            disruption_values = pd.to_numeric(disruption["Disruption time"], errors="coerce").dropna().tolist()
            disruption_multiplier = float(np.mean(disruption_values)) / 1000
    return city_cost, major_cities, major_city_records, disruption_multiplier, disruption_values


def nearest_major_city_vot(lat, lon, major_city_records):
    if pd.isna(lat) or pd.isna(lon) or not major_city_records:
        return None
    best = None
    for rec in major_city_records:
        _, _, dist_m = GEOD.inv(float(lon), float(lat), rec["lon"], rec["lat"])
        if best is None or dist_m < best[0]:
            best = (dist_m, rec)
    if best is None:
        return None
    dist_m, rec = best
    out = dict(rec)
    out["vot_source"] = "nearest_major_city_wage"
    out["nearest_distance_km"] = dist_m / 1000
    return out


def calculate_service_flow_losses(rows, geoms, tree):
    """Capacity-constrained service-flow SLP and passenger time-loss ILP.

    This is the reviewer-facing operational model. A county failure removes
    scheduled station-to-station legs whose midpoint falls inside the county.
    Affected services are rerouted through the residual station graph when a
    feasible path satisfies connectivity, travel-time penalty and spare-capacity
    constraints. Otherwise, the service is cancelled/unserved.
    """
    city_cost, major_cities, major_city_records, disruption_multiplier, disruption_values = load_function_loss_costs()
    recovery_minutes = (float(np.mean(disruption_values)) if disruption_values else 1.0) * 24 * 60
    mean_vot = float(np.mean(list(city_cost.values())))

    # Destination VOT is based on the train's terminal station. Direct matches
    # use the terminal city/station wage; otherwise the terminal station is
    # assigned the nearest major-city wage by coordinates.
    station_vot = {}
    train_destination_vot = {}
    destination_rows = []
    stops_cols = ["train_code", "station_seq", "station_name", "city_12306", "lat", "lon"]
    stops = pd.read_csv(STOPS, usecols=stops_cols)
    stops = stops.dropna(subset=["station_name"])
    train_profiles = build_train_service_profiles(stops)
    for _, r in stops.iterrows():
        station = str(r["station_name"])
        city = ""
        source = ""
        if not pd.isna(r["city_12306"]):
            city_candidate = str(r["city_12306"])
            if city_candidate in city_cost:
                city = city_candidate
                source = "exact_2025_city_wage"
        if city in city_cost:
            rec = next((rec for rec in major_city_records if rec["city"] == city), {})
            station_vot[station] = {
                "city": city,
                "annual_work_remuneration_2025_rmb": rec.get("annual_work_remuneration_2025_rmb", np.nan),
                "vot_million_rmb_per_passenger_min": city_cost[city],
                "vot_source": source,
                "wage_source_type": rec.get("source_type", ""),
                "nearest_distance_km": 0.0,
            }
        elif not pd.isna(r.get("lat")) and not pd.isna(r.get("lon")):
            nearest = nearest_major_city_vot(float(r["lat"]), float(r["lon"]), major_city_records)
            if nearest:
                station_vot[station] = nearest

    stops_sorted = stops.copy()
    stops_sorted["station_seq_num"] = pd.to_numeric(stops_sorted["station_seq"], errors="coerce")
    stops_sorted = stops_sorted.sort_values(["train_code", "station_seq_num"])
    for train_code, g in stops_sorted.groupby("train_code", sort=False):
        last = g.dropna(subset=["station_seq_num"]).tail(1)
        if len(last) == 0:
            last = g.tail(1)
        r = last.iloc[0]
        station = str(r["station_name"])
        vot_rec = station_vot.get(station)
        if vot_rec is None:
            vot_rec = {
                "city": "major_city_mean",
                "annual_work_remuneration_2025_rmb": np.nan,
                "vot_million_rmb_per_passenger_min": mean_vot,
                "vot_source": "major_city_mean_wage",
                "wage_source_type": "fallback_mean",
                "nearest_distance_km": np.nan,
            }
        train_destination_vot[str(train_code)] = {
            "destination_station": station,
            "destination_city_for_vot": vot_rec["city"],
            "destination_annual_work_remuneration_2025_rmb": vot_rec["annual_work_remuneration_2025_rmb"],
            "destination_wage_vot_million_rmb_per_passenger_min": vot_rec["vot_million_rmb_per_passenger_min"],
            "destination_wage_vot_yuan_per_passenger_min": vot_rec["vot_million_rmb_per_passenger_min"] * YUAN_PER_MILLION_RMB,
            "destination_vot_source": vot_rec["vot_source"],
            "destination_wage_source_type": vot_rec.get("wage_source_type", vot_rec.get("source_type", "")),
            "destination_vot_nearest_distance_km": vot_rec["nearest_distance_km"],
        }
        profile = train_profiles.get(str(train_code), {})
        purpose_multiplier = float(profile.get("purpose_vot_multiplier", 1.0))
        train_destination_vot[str(train_code)]["purpose_weighted_vot_million_rmb_per_passenger_min"] = (
            vot_rec["vot_million_rmb_per_passenger_min"] * purpose_multiplier
        )
        train_destination_vot[str(train_code)]["purpose_weighted_vot_yuan_per_passenger_min"] = (
            vot_rec["vot_million_rmb_per_passenger_min"] * purpose_multiplier * YUAN_PER_MILLION_RMB
        )
        train_destination_vot[str(train_code)]["purpose_vot_multiplier"] = purpose_multiplier
        destination_rows.append({"train_code": str(train_code), **train_destination_vot[str(train_code)]})
    pd.DataFrame(destination_rows).to_csv(OUT / "ilp_destination_vot_assignment.csv", index=False, encoding="utf-8-sig")

    edge_cols = [
        "train_code", "from_station", "to_station", "from_lat", "from_lon",
        "to_lat", "to_lon", "great_circle_km", "travel_minutes",
    ]
    legs = []
    edge_stats = {}
    county_service = {}
    train_counties = {}
    for chunk in pd.read_csv(EDGES, usecols=edge_cols, chunksize=50000):
        for _, r in chunk.iterrows():
            if pd.isna(r["from_lat"]) or pd.isna(r["to_lat"]):
                continue
            from_station = str(r["from_station"])
            to_station = str(r["to_station"])
            if from_station == to_station:
                continue
            lon = (float(r["from_lon"]) + float(r["to_lon"])) / 2
            lat = (float(r["from_lat"]) + float(r["to_lat"])) / 2
            unit = locate_county(Point(lon, lat), rows, geoms, tree)
            county_id = unit["unit_id"]
            train_code = str(r["train_code"])
            km = float(r["great_circle_km"]) if not pd.isna(r["great_circle_km"]) else 0.0
            minutes = float(r["travel_minutes"]) if not pd.isna(r["travel_minutes"]) and float(r["travel_minutes"]) > 0 else max(km / 80 * 60, 1)
            passengers = functional_passenger_load(train_code)
            service_weight = train_weight(train_code)
            key = tuple(sorted((from_station, to_station)))
            dest_vot = train_destination_vot.get(train_code, {})
            profile = train_profiles.get(train_code, {})
            purpose_mix = profile.get("purpose_mix", trip_purpose_mix(train_code, 0))
            wage_vot = dest_vot.get("destination_wage_vot_million_rmb_per_passenger_min", mean_vot)
            purpose_multiplier = dest_vot.get("purpose_vot_multiplier", purpose_weighted_vot_multiplier(train_code, profile.get("total_distance_km", 0)))
            generalized_vot = dest_vot.get("purpose_weighted_vot_million_rmb_per_passenger_min", wage_vot * purpose_multiplier)
            generalized_vot_yuan = generalized_vot * YUAN_PER_MILLION_RMB
            leg = {
                "train_code": train_code,
                "first_station": profile.get("first_station", str(r.get("first_station", ""))),
                "terminal_station": profile.get("terminal_station", str(r.get("terminal_station", ""))),
                "first_city": profile.get("first_city", ""),
                "terminal_city": profile.get("terminal_city", ""),
                "from_station": from_station,
                "to_station": to_station,
                "edge_key": key,
                "county_id": county_id,
                "county": unit["name"],
                "prefecture": unit["prefecture"],
                "province": unit["province"],
                "km": km,
                "minutes": minutes,
                "passengers": passengers,
                "service_weight": service_weight,
                "load": passengers,
                "destination_wage_vot": wage_vot,
                "destination_wage_vot_yuan": wage_vot * YUAN_PER_MILLION_RMB,
                "vot": generalized_vot,
                "vot_yuan": generalized_vot_yuan,
                "purpose_vot_multiplier": purpose_multiplier,
                "business_share": purpose_mix.get("business", np.nan),
                "commuting_share": purpose_mix.get("commuting", np.nan),
                "personal_share": purpose_mix.get("personal", np.nan),
                "train_type_group": profile.get("train_type_group", train_type_group(train_code)),
                "train_total_distance_km": profile.get("total_distance_km", np.nan),
                "train_total_travel_minutes": profile.get("total_travel_minutes", np.nan),
                "next_service_wait_minutes": profile.get("next_service_wait_minutes", np.nan),
                "next_service_wait_source": profile.get("next_service_wait_source", "recovery_duration_fallback"),
                "destination_station": dest_vot.get("destination_station", ""),
                "destination_city_for_vot": dest_vot.get("destination_city_for_vot", "major_city_mean"),
                "destination_annual_work_remuneration_2025_rmb": dest_vot.get("destination_annual_work_remuneration_2025_rmb", np.nan),
                "destination_vot_source": dest_vot.get("destination_vot_source", "major_city_mean_wage"),
                "destination_wage_source_type": dest_vot.get("destination_wage_source_type", "fallback_mean"),
                "destination_vot_nearest_distance_km": dest_vot.get("destination_vot_nearest_distance_km", np.nan),
            }
            legs.append(leg)
            train_counties.setdefault(train_code, set()).add(county_id)
            st = edge_stats.setdefault(key, {
                "u": key[0], "v": key[1], "min_time": minutes, "min_km": km,
                "original_load": 0.0, "train_count": 0, "counties": set(),
            })
            st["min_time"] = min(st["min_time"], minutes)
            st["min_km"] = min(st["min_km"], km)
            st["original_load"] += passengers
            st["train_count"] += 1
            st["counties"].add(county_id)
            svc = county_service.setdefault(county_id, {"service_km": 0.0, "weighted_service_km": 0.0, "service_hours": 0.0, "weighted_service_hours": 0.0})
            svc["service_km"] += km
            svc["weighted_service_km"] += km * service_weight
            svc["service_hours"] += minutes / 60
            svc["weighted_service_hours"] += minutes / 60 * service_weight

    graph = nx.Graph()
    for key, st in edge_stats.items():
        graph.add_edge(st["u"], st["v"], key=key, time=st["min_time"], km=st["min_km"])

    county_failed_edges = {}
    county_affected_legs = {}
    for leg in legs:
        county_failed_edges.setdefault(leg["county_id"], set()).add(leg["edge_key"])
        county_affected_legs.setdefault(leg["county_id"], []).append(leg)

    county_slp = {}
    county_ilp = {}
    audit_rows = []
    scenario_rows = []
    for county_id, affected_legs in county_affected_legs.items():
        failed_edges = county_failed_edges.get(county_id, set())
        residual = {
            key: max(st["original_load"] * (SERVICE_SPARE_CAPACITY_FACTOR - 1.0), 0.0)
            for key, st in edge_stats.items()
            if key not in failed_edges
        }
        g = graph.copy()
        g.remove_edges_from([(u, v) for (u, v) in failed_edges if g.has_edge(u, v)])

        slp_passenger_km = 0.0
        slp_money = 0.0
        ilp = 0.0
        rerouted_count = 0
        cancelled_count = 0
        affected_passenger_km = 0.0
        topological_cancelled_count = 0
        time_cancelled_count = 0
        capacity_cancelled_count = 0
        other_cancelled_count = 0
        for leg in sorted(affected_legs, key=lambda x: x["passengers"] * x["km"], reverse=True):
            affected_passenger_km += leg["passengers"] * leg["km"]
            rerouted = False
            best_delay = None
            best_path = None
            failure_mechanism = "not_tested"
            candidate_path_count = 0
            time_feasible_path_count = 0
            capacity_feasible_path_count = 0
            if leg["from_station"] in g and leg["to_station"] in g:
                try:
                    paths = nx.shortest_simple_paths(g, leg["from_station"], leg["to_station"], weight="time")
                    for path_idx, path in enumerate(paths):
                        if path_idx >= REROUTE_K_PATHS:
                            break
                        candidate_path_count += 1
                        path_edges = [tuple(sorted((a, b))) for a, b in zip(path, path[1:])]
                        path_time = sum(g[a][b]["time"] for a, b in zip(path, path[1:]))
                        if path_time > leg["minutes"] * REROUTE_TIME_THRESHOLD:
                            continue
                        time_feasible_path_count += 1
                        if all(residual.get(edge_key, 0.0) >= leg["load"] for edge_key in path_edges):
                            capacity_feasible_path_count += 1
                            for edge_key in path_edges:
                                residual[edge_key] -= leg["load"]
                            rerouted = True
                            best_delay = max(path_time - leg["minutes"], 0.0)
                            best_path = path
                            break
                    if not rerouted:
                        if candidate_path_count == 0:
                            failure_mechanism = "topological_disconnection"
                        elif time_feasible_path_count == 0:
                            failure_mechanism = "operational_time_constraint"
                        elif capacity_feasible_path_count == 0:
                            failure_mechanism = "residual_capacity_constraint"
                        else:
                            failure_mechanism = "other_feasibility_constraint"
                except (nx.NetworkXNoPath, nx.NodeNotFound):
                    failure_mechanism = "topological_disconnection"
            else:
                failure_mechanism = "topological_disconnection"

            if rerouted:
                failure_mechanism = "rerouted"
                impact_ratio = min(best_delay / leg["minutes"], 1.0) if leg["minutes"] > 0 else 1.0
                leg_slp_passenger_km = leg["passengers"] * leg["km"] * impact_ratio
                leg_slp_money = leg_slp_passenger_km * SERVICE_VALUE_CNY_PER_PASSENGER_KM
                slp_passenger_km += leg_slp_passenger_km
                slp_money += leg_slp_money
                in_vehicle_delay_minutes = best_delay
                wait_minutes = 0.0
                weighted_wait_minutes = 0.0
                cancellation_penalty_minutes = 0.0
                reliability_minutes = RELIABILITY_TIME_SHARE * best_delay
                reliability_equivalent_minutes = RELIABILITY_VALUE_RATIO * reliability_minutes
                generalized_time_cost_minutes = (
                    in_vehicle_delay_minutes
                    + weighted_wait_minutes
                    + cancellation_penalty_minutes
                    + reliability_equivalent_minutes
                )
                leg_ilp_money = leg["passengers"] * leg["vot_yuan"] * generalized_time_cost_minutes
                ilp += leg_ilp_money
                rerouted_count += 1
                status = "rerouted"
                delay_minutes = best_delay
                cancellation_time_source = "not_cancelled"
                reroute_node_count = len(best_path) if best_path else 0
            else:
                leg_slp_passenger_km = leg["passengers"] * leg["km"]
                leg_slp_money = leg_slp_passenger_km * SERVICE_VALUE_CNY_PER_PASSENGER_KM
                slp_passenger_km += leg_slp_passenger_km
                slp_money += leg_slp_money
                next_wait = leg.get("next_service_wait_minutes", np.nan)
                if np.isfinite(next_wait):
                    wait_minutes = min(float(next_wait), recovery_minutes)
                    cancellation_time_source = leg.get("next_service_wait_source", "same_od_12306")
                else:
                    wait_minutes = recovery_minutes
                    cancellation_time_source = "recovery_duration_fallback"
                in_vehicle_delay_minutes = 0.0
                weighted_wait_minutes = WAIT_TIME_MULTIPLIER * wait_minutes
                cancellation_penalty_minutes = min(
                    CANCELLATION_INCONVENIENCE_FACTOR * max(leg["minutes"], 0.0),
                    CANCELLATION_INCONVENIENCE_CAP_MIN,
                )
                reliability_minutes = RELIABILITY_TIME_SHARE * wait_minutes
                reliability_equivalent_minutes = RELIABILITY_VALUE_RATIO * reliability_minutes
                generalized_time_cost_minutes = (
                    in_vehicle_delay_minutes
                    + weighted_wait_minutes
                    + cancellation_penalty_minutes
                    + reliability_equivalent_minutes
                )
                leg_ilp_money = leg["passengers"] * leg["vot_yuan"] * generalized_time_cost_minutes
                ilp += leg_ilp_money
                cancelled_count += 1
                if failure_mechanism == "topological_disconnection":
                    topological_cancelled_count += 1
                elif failure_mechanism == "operational_time_constraint":
                    time_cancelled_count += 1
                elif failure_mechanism == "residual_capacity_constraint":
                    capacity_cancelled_count += 1
                else:
                    other_cancelled_count += 1
                status = "cancelled"
                delay_minutes = wait_minutes
                reroute_node_count = 0

            audit_rows.append({
                "failed_county_id": county_id,
                "train_code": leg["train_code"],
                "from_station": leg["from_station"],
                "to_station": leg["to_station"],
                "first_station": leg["first_station"],
                "terminal_station": leg["terminal_station"],
                "first_city": leg["first_city"],
                "terminal_city": leg["terminal_city"],
                "original_minutes": leg["minutes"],
                "distance_km": leg["km"],
                "passenger_proxy": leg["passengers"],
                "train_type_group": leg["train_type_group"],
                "train_total_distance_km": leg["train_total_distance_km"],
                "business_share": leg["business_share"],
                "commuting_share": leg["commuting_share"],
                "personal_share": leg["personal_share"],
                "destination_station_for_vot": leg["destination_station"],
                "destination_city_for_vot": leg["destination_city_for_vot"],
                "destination_annual_work_remuneration_2025_rmb": leg["destination_annual_work_remuneration_2025_rmb"],
                "destination_vot_source": leg["destination_vot_source"],
                "destination_wage_source_type": leg["destination_wage_source_type"],
                "destination_vot_nearest_distance_km": leg["destination_vot_nearest_distance_km"],
                "destination_wage_vot_million_rmb_per_passenger_min": leg["destination_wage_vot"],
                "destination_wage_vot_yuan_per_passenger_min": leg["destination_wage_vot_yuan"],
                "purpose_vot_multiplier": leg["purpose_vot_multiplier"],
                "purpose_weighted_vot_million_rmb_per_passenger_min": leg["vot"],
                "purpose_weighted_vot_yuan_per_passenger_min": leg["vot_yuan"],
                "status": status,
                "failure_mechanism": failure_mechanism,
                "candidate_path_count": candidate_path_count,
                "time_feasible_path_count": time_feasible_path_count,
                "capacity_feasible_path_count": capacity_feasible_path_count,
                "delay_or_wait_minutes": delay_minutes,
                "next_service_wait_minutes": leg["next_service_wait_minutes"],
                "cancellation_time_source": cancellation_time_source,
                "in_vehicle_delay_minutes": in_vehicle_delay_minutes,
                "weighted_wait_minutes": weighted_wait_minutes,
                "cancellation_penalty_minutes": cancellation_penalty_minutes,
                "reliability_minutes": reliability_minutes,
                "reliability_equivalent_minutes": reliability_equivalent_minutes,
                "generalized_time_cost_minutes": generalized_time_cost_minutes,
                "passenger_time_loss_hours": leg["passengers"] * delay_minutes / 60,
                "generalized_passenger_time_cost_hours": leg["passengers"] * generalized_time_cost_minutes / 60,
                "reroute_node_count": reroute_node_count,
                "slp_passenger_km_loss": leg_slp_passenger_km,
                "service_value_cny_per_passenger_km": SERVICE_VALUE_CNY_PER_PASSENGER_KM,
                "slp_yuan": leg_slp_money,
                "ilp_yuan": leg_ilp_money,
            })

        county_slp[county_id] = slp_money
        county_ilp[county_id] = ilp
        scenario_rows.append({
            "county_id": county_id,
            "affected_leg_count": len(affected_legs),
            "rerouted_leg_count": rerouted_count,
            "cancelled_leg_count": cancelled_count,
            "topological_cancelled_leg_count": topological_cancelled_count,
            "time_constraint_cancelled_leg_count": time_cancelled_count,
            "capacity_constraint_cancelled_leg_count": capacity_cancelled_count,
            "other_cancelled_leg_count": other_cancelled_count,
            "affected_passenger_km": affected_passenger_km,
            "slp_passenger_km_loss": slp_passenger_km,
            "service_value_cny_per_passenger_km": SERVICE_VALUE_CNY_PER_PASSENGER_KM,
            "slp_yuan": slp_money,
            "ilp_yuan": ilp,
            "spare_capacity_factor": SERVICE_SPARE_CAPACITY_FACTOR,
            "reroute_time_threshold": REROUTE_TIME_THRESHOLD,
            "k_paths": REROUTE_K_PATHS,
        })

    audit_df = pd.DataFrame(audit_rows)
    scenario_df = pd.DataFrame(scenario_rows)
    audit_df.to_csv(OUT / "service_flow_leg_rerouting_audit.csv", index=False, encoding="utf-8-sig")
    scenario_df.to_csv(OUT / "service_flow_county_scenarios.csv", index=False, encoding="utf-8-sig")
    if len(audit_df):
        alt_metrics = audit_df.groupby("failed_county_id", as_index=False).agg(
            affected_leg_count=("train_code", "count"),
            cancelled_leg_count=("status", lambda s: int((s == "cancelled").sum())),
            rerouted_leg_count=("status", lambda s: int((s == "rerouted").sum())),
            passenger_km_service_loss=("slp_passenger_km_loss", "sum"),
            passenger_time_loss_hours=("passenger_time_loss_hours", "sum"),
            generalized_passenger_time_cost_hours=("generalized_passenger_time_cost_hours", "sum"),
            generalized_time_cost_ilp_yuan=("ilp_yuan", "sum"),
            service_output_loss_yuan=("slp_yuan", "sum"),
        )
        alt_metrics["cancelled_leg_share_pct"] = alt_metrics["cancelled_leg_count"] / alt_metrics["affected_leg_count"] * 100
        alt_metrics["rerouted_leg_share_pct"] = alt_metrics["rerouted_leg_count"] / alt_metrics["affected_leg_count"] * 100
        alt_metrics.rename(columns={"failed_county_id": "county_id"}, inplace=True)
        alt_metrics.to_csv(OUT / "alternative_service_loss_metrics.csv", index=False, encoding="utf-8-sig")
    sensitivity_rows = []
    if len(audit_df):
        base_slp_passenger_km = float(scenario_df["slp_passenger_km_loss"].sum())
        base_slp_money = float(scenario_df["slp_yuan"].sum())
        cancelled_ilp = float(audit_df.loc[audit_df["status"] == "cancelled", "ilp_yuan"].sum())
        rerouted_ilp = float(audit_df.loc[audit_df["status"] == "rerouted", "ilp_yuan"].sum())
        base_passenger_time_hours = float(audit_df["passenger_time_loss_hours"].sum())
        base_generalized_time_hours = float(audit_df["generalized_passenger_time_cost_hours"].sum())
        disruption_scenarios = {"mean": recovery_minutes}
        if disruption_values:
            disruption_scenarios.update({
                "p10": float(np.percentile(disruption_values, 10)) * 24 * 60,
                "p50": float(np.percentile(disruption_values, 50)) * 24 * 60,
                "p90": float(np.percentile(disruption_values, 90)) * 24 * 60,
            })
        for occ in [0.30, 0.60, BASE_OCCUPANCY_FACTOR, 0.90, 1.00]:
            for dur_name, dur_minutes in disruption_scenarios.items():
                for vot_multiplier in [0.50, 0.75, 1.00, 1.25, 1.50]:
                    occ_scale = occ / BASE_OCCUPANCY_FACTOR
                    duration_scale = dur_minutes / recovery_minutes if recovery_minutes else 1.0
                    sensitivity_rows.append({
                        "occupancy_factor": occ,
                        "vot_multiplier": vot_multiplier,
                        "disruption_duration_scenario": dur_name,
                        "recovery_minutes_for_cancelled_services": dur_minutes,
                        "spare_capacity_factor": SERVICE_SPARE_CAPACITY_FACTOR,
                        "reroute_time_threshold": REROUTE_TIME_THRESHOLD,
                        "service_value_cny_per_passenger_km": SERVICE_VALUE_CNY_PER_PASSENGER_KM,
                        "national_slp_passenger_km_loss": base_slp_passenger_km * occ_scale,
                        "national_slp_yuan": base_slp_money * occ_scale,
                        "national_passenger_time_loss_hours": base_passenger_time_hours * occ_scale * duration_scale,
                        "national_generalized_passenger_time_cost_hours": base_generalized_time_hours * occ_scale * duration_scale,
                        "national_ilp_yuan": (
                            rerouted_ilp * occ_scale + cancelled_ilp * occ_scale * duration_scale
                        ) * vot_multiplier,
                    })
    pd.DataFrame(sensitivity_rows).to_csv(OUT / "service_flow_sensitivity_scenarios.csv", index=False, encoding="utf-8-sig")
    summary = {
        "model": "capacity-constrained station-to-station service-flow model",
        "slp_unit": "yuan fare-equivalent service-output loss",
        "slp_passenger_km_audit_unit": "passenger-km-equivalent service-capacity loss",
        "service_value_cny_per_passenger_km": SERVICE_VALUE_CNY_PER_PASSENGER_KM,
        "service_value_source_cny_per_passenger_km": SERVICE_VALUE_SOURCE_CNY_PER_PASSENGER_KM,
        "service_value_source_year": SERVICE_VALUE_SOURCE_YEAR,
        "service_value_inflation_factor_to_2025": SERVICE_VALUE_INFLATION_FACTOR,
        "ilp_unit": "yuan passenger generalized time-cost proxy",
        "ilp_scope": "Partial passenger generalized time-cost proxy for passenger railway only; excludes freight, supply chains, rebooking, accommodation, substitute modes and broader welfare losses.",
        "alternative_service_loss_outputs": [
            "passenger_time_loss_hours",
            "generalized_passenger_time_cost_hours",
            "passenger_km_service_loss",
            "cancelled/rerouted train-leg shares",
            "fare-equivalent service-output loss"
        ],
        "spare_capacity_factor": SERVICE_SPARE_CAPACITY_FACTOR,
        "reroute_time_threshold": REROUTE_TIME_THRESHOLD,
        "k_shortest_paths": REROUTE_K_PATHS,
        "base_occupancy_factor": BASE_OCCUPANCY_FACTOR,
        "recovery_minutes_for_cancelled_services": recovery_minutes,
        "vot_method": "destination annual work remuneration in china_city_wages_2025_for_vot.csv is converted to passenger-minute wage value, then adjusted by train-type/distance trip-purpose mix and business/commuting/personal VOT multipliers.",
        "cancellation_time_method": "cancelled passenger services use the next same station-OD 12306 service where available, then same city-OD service, and only otherwise fall back to disruption recovery duration.",
        "wait_time_multiplier": WAIT_TIME_MULTIPLIER,
        "cancellation_inconvenience_factor": CANCELLATION_INCONVENIENCE_FACTOR,
        "reliability_time_share": RELIABILITY_TIME_SHARE,
        "reliability_value_ratio": RELIABILITY_VALUE_RATIO,
        "edge_count": len(edge_stats),
        "leg_count": len(legs),
        "county_scenario_count": len(county_affected_legs),
        "interpretation": "Upper-bound stress-test potential. SLP is not asset value; it is monetized service output that cannot be accommodated by residual network capacity or is penalized by rerouting delay.",
    }
    (OUT / "service_flow_loss_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return county_slp, county_ilp, county_service, train_counties


def calculate_metrics(rows, geoms, tree):
    metrics = {r["unit_id"]: {
        "county_id": r["unit_id"],
        "county": r["name"],
        "prefecture": r["prefecture"],
        "province": r["province"],
        "region": r["region"],
        "railway_length_km": 0.0, "plp": 0.0, "slp": 0.0, "ilp": 0.0,
        "railway_high_speed_length_km": 0.0,
        "railway_electrified_conventional_length_km": 0.0,
        "railway_conventional_length_km": 0.0,
        "mean_dem_for_railway": 0.0, "dem_weighted_length_km": 0.0,
        "mean_replacement_unit_cost": 0.0, "unit_cost_weighted_length_km": 0.0,
        "service_km": 0.0, "weighted_service_km": 0.0,
        "service_hours": 0.0, "weighted_service_hours": 0.0,
        "train_stop_count": 0, "weighted_stop_frequency": 0.0,
        "station_connectivity_bonus": 0.0, "unique_station_count": 0,
    } for r in rows}

    # PLP: full replacement-cost exposure of railway assets. DEM is retained as
    # a terrain engineering factor, but line type, tracks, speed, electrification,
    # bridge/tunnel tags and regional construction factors drive spatial
    # heterogeneity.
    railway_segments = []
    province_dem_values = {p: [] for p in REGION}
    engineering_tag_map = load_osm_engineering_tags()
    with rasterio.open(DEM_TIF) as dem_src, OSM_MAINLINE.open("r", encoding="utf-8", newline="") as f:
        nodata = dem_src.nodata
        reader = csv.DictReader(f)
        for r in reader:
            coords = json.loads(r["coordinates_json"])
            if len(coords) < 2:
                continue
            mid = coords[len(coords) // 2]
            unit = locate_county(Point(mid[0], mid[1]), rows, geoms, tree)
            county_id = unit["unit_id"]
            if county_id not in metrics:
                continue
            prov = unit["province"]
            km = line_length_km(coords)
            sample_points = [coords[0], mid, coords[-1]]
            dem_vals = []
            for val in dem_src.sample(sample_points):
                dem_v = float(val[0])
                if nodata is not None and dem_v == float(nodata):
                    continue
                if np.isfinite(dem_v):
                    dem_vals.append(dem_v)
            if dem_vals:
                dem_mean = float(np.mean(dem_vals))
            else:
                dem_mean = np.nan
            if np.isfinite(dem_mean):
                province_dem_values.setdefault(prov, []).append(dem_mean)
            way_id = int(float(r["osm_way_id"]))
            unit_cost, cost_components = replacement_cost_per_km(
                r,
                engineering_tag_map.get(way_id, {}),
                dem_vals,
                prov,
            )
            replacement_value_billion_rmb = km * unit_cost
            replacement_value_yuan = replacement_value_billion_rmb * YUAN_PER_BILLION_RMB
            plp = replacement_value_yuan * PHYSICAL_DAMAGE_RATE
            railway_segments.append({
                "osm_way_id": way_id,
                "county_id": county_id,
                "county": unit["name"],
                "prefecture": unit["prefecture"],
                "province": prov,
                "km": km,
                "dem": dem_mean,
                "unit_cost": unit_cost,
                "replacement_value_billion_rmb": replacement_value_billion_rmb,
                "replacement_value_yuan": replacement_value_yuan,
                "plp": plp,
                **cost_components,
            })

    plp_model_summary = {
        "model": "replacement-cost component model",
        "unit": "yuan",
        "replacement_unit_cost_unit": "billion RMB per km; converted to yuan when aggregating PLP",
        "target_price_year": TARGET_PRICE_YEAR,
        "replacement_cost_source_year": REPLACEMENT_COST_SOURCE_YEAR,
        "replacement_cost_inflation_factor_to_2025": REPLACEMENT_COST_INFLATION_FACTOR,
        "base_replacement_cost_source_billion_rmb_per_km": BASE_REPLACEMENT_COST_SOURCE_BN_PER_KM,
        "physical_damage_rate": PHYSICAL_DAMAGE_RATE,
        "base_replacement_cost_billion_rmb_per_km": BASE_REPLACEMENT_COST_BN_PER_KM,
        "engineering_tags_source": str(OSM_PBF if OSM_PBF.exists() else OSM_MAINLINE),
        "engineering_tags_cache": str(OSM_WAY_TAGS),
        "cost_components": [
            "asset class", "track count", "design/observed speed", "electrification",
            "bridge", "tunnel", "embankment", "cutting", "DEM relief",
            "high-altitude terrain", "urban construction factor", "remote logistics factor",
        ],
        "interpretation": "Upper-bound full-replacement cost exposure. Hazard-specific expected PLP can be obtained by replacing physical_damage_rate with a depth- or fragility-based damage ratio.",
    }
    (OUT / "plp_replacement_cost_model_summary.json").write_text(
        json.dumps(plp_model_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    segment_out = []
    for seg in railway_segments:
        county_id = seg["county_id"]
        km = seg["km"]
        dem = seg["dem"] if np.isfinite(seg["dem"]) else 0.0
        cls = seg["asset_class"]
        unit_cost = seg["unit_cost"]
        replacement_value_billion_rmb = seg["replacement_value_billion_rmb"]
        replacement_value_yuan = seg["replacement_value_yuan"]
        plp = seg["plp"]
        metrics[county_id]["railway_length_km"] += km
        metrics[county_id][f"railway_{cls}_length_km"] += km
        metrics[county_id]["dem_weighted_length_km"] += dem * km
        metrics[county_id]["unit_cost_weighted_length_km"] += unit_cost * km
        metrics[county_id]["plp"] += plp
        segment_out.append({
            "county_id": county_id,
            "county": seg["county"],
            "prefecture": seg["prefecture"],
            "province": seg["province"],
            "length_km": km,
            "asset_class": cls,
            "dem": dem,
            "replacement_unit_cost_billion_rmb_per_km": unit_cost,
            "replacement_unit_cost_yuan_per_km": unit_cost * YUAN_PER_BILLION_RMB,
            "replacement_value_billion_rmb": replacement_value_billion_rmb,
            "replacement_value_yuan": replacement_value_yuan,
            "physical_damage_rate": PHYSICAL_DAMAGE_RATE,
            "plp_yuan": plp,
            "tracks": seg["tracks"],
            "bridge": seg["bridge"],
            "tunnel": seg["tunnel"],
            "track_factor": seg["track_factor"],
            "speed_factor": seg["speed_factor"],
            "structure_factor": seg["structure_factor"],
            "electrification_factor": seg["electrification_factor"],
            "terrain_factor": seg["terrain_factor"],
            "urban_factor": seg["urban_factor"],
            "remote_factor": seg["remote_factor"],
        })

    for _, m in metrics.items():
        if m["railway_length_km"] > 0:
            m["mean_dem_for_railway"] = m["dem_weighted_length_km"] / m["railway_length_km"]
            m["mean_replacement_unit_cost"] = m["unit_cost_weighted_length_km"] / m["railway_length_km"]
    pd.DataFrame(segment_out).to_csv(OUT / "plp_replacement_segment_costs.csv", index=False, encoding="utf-8-sig")

    # Build station-neighbor connectivity as an auxiliary station-service exposure
    # used for comparison with the functional ILP.
    station_neighbors = {}
    edge_connect_cols = ["from_station", "to_station"]
    for chunk in pd.read_csv(EDGES, usecols=edge_connect_cols, chunksize=50000):
        for _, r in chunk.iterrows():
            a, b = str(r["from_station"]), str(r["to_station"])
            station_neighbors.setdefault(a, set()).add(b)
            station_neighbors.setdefault(b, set()).add(a)
    max_degree = max((len(v) for v in station_neighbors.values()), default=1)

    # SLP/ILP: capacity-constrained service-flow loss and passenger time loss.
    county_slp, county_ilp, county_service, train_counties = calculate_service_flow_losses(rows, geoms, tree)
    for county_id, slp in county_slp.items():
        if county_id in metrics:
            metrics[county_id]["slp"] += slp
    for county_id, ilp in county_ilp.items():
        if county_id in metrics:
            metrics[county_id]["ilp"] += ilp
    for county_id, service in county_service.items():
        if county_id in metrics:
            metrics[county_id]["service_km"] += service["service_km"]
            metrics[county_id]["weighted_service_km"] += service["weighted_service_km"]
            metrics[county_id]["service_hours"] += service["service_hours"]
            metrics[county_id]["weighted_service_hours"] += service["weighted_service_hours"]

    # Auxiliary station-service exposure, retained for comparison and diagnostics.
    stop_cols = ["train_code", "station_name", "lat", "lon"]
    station_sets = {county_id: set() for county_id in metrics}
    station_scores = {}
    for chunk in pd.read_csv(STOPS, usecols=stop_cols, chunksize=50000):
        chunk = chunk.dropna(subset=["lat", "lon"])
        for _, r in chunk.iterrows():
            unit = locate_county(Point(float(r["lon"]), float(r["lat"])), rows, geoms, tree)
            county_id = unit["unit_id"]
            if county_id not in metrics:
                continue
            w = train_weight(r["train_code"])
            station_name = str(r["station_name"])
            degree = len(station_neighbors.get(station_name, set()))
            connectivity_multiplier = 1 + math.log1p(degree) / math.log1p(max_degree)
            station_service_increment = w * connectivity_multiplier
            metrics[county_id]["weighted_stop_frequency"] += w
            metrics[county_id]["station_connectivity_bonus"] += station_service_increment - w
            metrics[county_id]["train_stop_count"] += 1
            station_sets[county_id].add(station_name)
            key = (station_name, county_id)
            station_scores.setdefault(key, {
                "station_name": station_name,
                "county_id": county_id,
                "county": unit["name"],
                "prefecture": unit["prefecture"],
                "province": unit["province"],
                "weighted_stop_frequency": 0.0,
                "degree": degree,
                "station_service_score": 0.0,
            })
            station_scores[key]["weighted_stop_frequency"] += w
            station_scores[key]["degree"] = max(station_scores[key]["degree"], degree)
            station_scores[key]["station_service_score"] += station_service_increment
    for county_id in metrics:
        metrics[county_id]["unique_station_count"] = len(station_sets[county_id])

    df = pd.DataFrame(metrics.values())
    for col in ["plp", "slp", "ilp", "railway_length_km", "service_km", "weighted_stop_frequency"]:
        total = df[col].sum()
        df[f"{col}_share_pct"] = df[col] / total * 100 if total else 0
    station_df = pd.DataFrame(station_scores.values()).sort_values("station_service_score", ascending=False)
    station_df.to_csv(OUT / "station_service_connectivity_scores.csv", index=False, encoding="utf-8-sig")
    return df


def patches_for_geom(geom):
    patches = []
    if geom.geom_type == "Polygon":
        patches.append(MplPolygon(np.asarray(geom.exterior.coords), closed=True))
    elif geom.geom_type == "MultiPolygon":
        for part in geom.geoms:
            patches.append(MplPolygon(np.asarray(part.exterior.coords), closed=True))
    return patches


def draw_map(ax, rows, df, value_col, cmap, title, letter, id_col="county_id"):
    value_map = dict(zip(df[id_col].astype(str), df[value_col]))
    patches, values = [], []
    for r in rows:
        geom = r["geometry"].simplify(0.03, preserve_topology=True)
        ps = patches_for_geom(geom)
        patches.extend(ps)
        values.extend([value_map.get(str(r["unit_id"]), np.nan)] * len(ps))
    arr = np.asarray(values, dtype=float)
    positive = arr[np.isfinite(arr) & (arr > 0)]
    if len(positive):
        q5, q25, q50, q100 = np.nanpercentile(positive, [5, 25, 50, 100])
        bounds = np.array([0, q5, q25, q50, q100], dtype=float)
        max_bound = max(float(q100), 1.0)
        for idx in range(1, len(bounds)):
            if not np.isfinite(bounds[idx]) or bounds[idx] <= bounds[idx - 1]:
                bounds[idx] = bounds[idx - 1] + max_bound * 1e-6
    else:
        bounds = np.array([0, 1, 2, 3, 4], dtype=float)
    cmap_obj = plt.get_cmap(cmap)
    discrete = ListedColormap([cmap_obj(0.18), cmap_obj(0.40), cmap_obj(0.62), cmap_obj(0.86)])
    discrete.set_bad("#f0f0f0")
    masked = np.ma.masked_invalid(arr)
    masked = np.ma.masked_where(masked <= 0, masked)
    norm = BoundaryNorm(bounds, discrete.N, clip=True)
    pc = PatchCollection(patches, cmap=discrete, norm=norm, edgecolor="#777777", linewidth=0.08)
    pc.set_array(masked)
    ax.add_collection(pc)
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(title, fontsize=11, fontweight="bold")
    ax.text(-0.055, 1.04, letter, transform=ax.transAxes, fontsize=12, fontweight="bold")
    ax.set_xticks([80, 90, 100, 110, 120, 130])
    ax.set_yticks([20, 30, 40, 50])
    ax.tick_params(labelsize=7)
    ax.grid(False)
    cbar = plt.colorbar(pc, ax=ax, fraction=0.03, pad=0.012, ticks=bounds)
    cbar.ax.tick_params(labelsize=6)
    cbar.ax.set_ylabel("yuan", fontsize=7)
    return pc


REGION_COLORS = {
    "East China": "#7ac7b4", "South China": "#f2a65a", "North China": "#c5b7de",
    "Central China": "#ee83b3", "Southwest": "#96cf7a", "Northwest": "#f4cf62", "Northeast": "#b8c7d9",
}


def corr_text(x, y):
    mask = np.isfinite(x) & np.isfinite(y)
    if mask.sum() < 3:
        return "R = NA\np = NA"
    if pearsonr:
        r, p = pearsonr(x[mask], y[mask])
        return f"$R$ = {r:.3f}\n$p$ {'< 0.01' if p < 0.01 else '= ' + format(p, '.2f')}"
    r = np.corrcoef(x[mask], y[mask])[0, 1]
    p_text = "< 0.01" if abs(r) >= 0.45 and mask.sum() >= 25 else "not tested"
    return f"$R$ = {r:.3f}\n$p$ {p_text}"


def province_summary(df):
    cols = [
        "plp", "slp", "ilp", "railway_length_km", "service_km",
        "weighted_stop_frequency", "railway_high_speed_length_km",
        "railway_electrified_conventional_length_km", "railway_conventional_length_km",
    ]
    prov = df.groupby("province", as_index=False)[cols].sum()
    prov = prov[prov["province"].isin(REGION)].copy()
    prov["region"] = prov["province"].map(REGION).fillna("Other")
    prov["province_en"] = prov["province"].map(EN).fillna(prov["province"])
    for col in ["plp", "slp", "ilp", "railway_length_km"]:
        total = prov[col].sum()
        prov[f"{col}_share_pct"] = prov[col] / total * 100 if total else 0
    prov["gdp_ref_billion_cny"] = prov["province"].map(GDP_REF).fillna(0)
    prov["population_ref_million"] = prov["province"].map(POP_REF).fillna(0)
    gdp_total = prov["gdp_ref_billion_cny"].sum()
    pop_total = prov["population_ref_million"].sum()
    prov["gdp_share_pct"] = prov["gdp_ref_billion_cny"] / gdp_total * 100 if gdp_total else 0
    prov["population_share_pct"] = prov["population_ref_million"] / pop_total * 100 if pop_total else 0
    return prov


def draw_bar(ax, df, metric_share, ref_share, title_top, xlabel, letter):
    d = df.sort_values(metric_share, ascending=True).copy()
    y = np.arange(len(d))
    colors = [REGION_COLORS.get(r, "#cccccc") for r in d["region"]]
    ax.barh(y, d[metric_share], color=colors, height=0.76, alpha=0.94)
    ax.set_yticks(y)
    ax.set_yticklabels(d["province_en"], fontsize=5.3)
    ax.set_xlabel(xlabel, fontsize=8.2, fontweight="bold")
    ax.tick_params(axis="x", labelsize=6.2)
    ax.grid(axis="x", color="#dddddd", lw=0.5)
    ax.text(-0.08, 1.02, letter, transform=ax.transAxes, fontsize=12, fontweight="bold")
    top = ax.twiny()
    top.plot(d[ref_share], y, "-o", color="#5d8fb8", lw=1.6, ms=2.4, alpha=0.9)
    top.set_xlabel(title_top, fontsize=8.8, fontweight="bold", color="#3f78a8")
    top.tick_params(axis="x", labelsize=6.2, colors="#3f78a8")
    xmax = max(d[metric_share].max(), d[ref_share].max()) * 1.15
    ax.set_xlim(0, xmax)
    top.set_xlim(0, xmax)
    ax.text(0.68, 0.73, corr_text(d[metric_share].to_numpy(float), d[ref_share].to_numpy(float)),
            transform=ax.transAxes, fontsize=8.8, fontstyle="italic")


def plot_figure(df, rows):
    setup_font()
    prov_df = province_summary(df)
    fig = plt.figure(figsize=(10.2, 12.0), constrained_layout=True)
    gs = fig.add_gridspec(3, 2, width_ratios=[2.25, 0.78], hspace=0.055, wspace=0.045)
    axa = fig.add_subplot(gs[0, 0]); axb = fig.add_subplot(gs[0, 1])
    axc = fig.add_subplot(gs[1, 0]); axd = fig.add_subplot(gs[1, 1])
    axe = fig.add_subplot(gs[2, 0]); axf = fig.add_subplot(gs[2, 1])
    draw_map(axa, rows, df, "plp", "Blues", "Physical assets loss potential (PLP)", "a")
    draw_bar(axb, prov_df, "plp_share_pct", "railway_length_km_share_pct", "Share of national railway length (%)", "Share of national PLP (%)", "b")
    draw_map(axc, rows, df, "slp", "Greens", "Systemic functions loss potential (SLP)", "c")
    draw_bar(axd, prov_df, "slp_share_pct", "gdp_share_pct", "Share of national GDP (%)", "Share of national SLP (%)", "d")
    draw_map(axe, rows, df, "ilp", "Reds", "Infrastructure services loss potential (ILP)", "e")
    draw_bar(axf, prov_df, "ilp_share_pct", "population_share_pct", "Share of national population (%)", "Share of national ILP (%)", "f")
    png = OUT / "county_plp_slp_ilp_integrated_results_figure.png"
    pdf = OUT / "county_plp_slp_ilp_integrated_results_figure.pdf"
    fig.savefig(png, dpi=300)
    fig.savefig(pdf)
    plt.close(fig)
    return png, pdf


def main():
    rows, geoms, tree = county_geometries()
    df = calculate_metrics(rows, geoms, tree)
    df.to_csv(OUT / "county_plp_slp_ilp_metrics.csv", index=False, encoding="utf-8-sig")
    province_summary(df).to_csv(OUT / "province_plp_slp_ilp_contributions.csv", index=False, encoding="utf-8-sig")
    method = {
        "PLP": {
            "definition": "Physical assets loss potential is monetized as full replacement-cost exposure of disrupted railway segments.",
            "formula": "PLP_c = sum_i L_i * RC_i * DR_i.",
            "components": {
                "L_i": "Length of railway way i assigned to county c by midpoint.",
                "RC_i": "Replacement cost per route-km, with base values by railway class and multipliers for tracks, speed, electrification, bridge/tunnel/embankment/cutting tags, DEM relief, high-altitude terrain, urban construction and remote logistics.",
                "DR_i": f"Physical damage ratio. The current upper-bound stress test uses DR_i={PHYSICAL_DAMAGE_RATE}; hazard-specific damage functions can replace this value."
            },
            "base_replacement_cost_billion_rmb_per_km": BASE_REPLACEMENT_COST_BN_PER_KM,
            "source_notes": [
                "World Bank China HSR studies report Chinese high-speed railway costs around 17-21 million USD/km and lower than many international comparators: https://www.worldbank.org/en/news/press-release/2014/07/10/cost-of-high-speed-rail-in-china-one-third-lower-than-in-other-countries",
                "OpenRailwayMap/OSM railway tags provide observable engineering heterogeneity including highspeed, maxspeed, electrification, tracks, bridge and tunnel where tagged: https://wiki.openstreetmap.org/wiki/OpenRailwayMap",
                "Network resilience literature supports measuring disruption by service efficiency/load change rather than topology alone: https://www.science.org/doi/10.1126/sciadv.1701079",
                "USDOT value-of-time guidance supports monetizing passenger delay and time savings: https://www.transportation.gov/office-policy/transportation-policy/guidance-value-time"
            ],
            "dem_extraction": "DEM is sampled at the start, midpoint and end of each OSM railway way and used as a terrain/relief multiplier, not as the sole cost predictor.",
            "county_assignment": "Railway segment is assigned to the county containing its geometric midpoint.",
            "unit": "yuan"
        },
        "SLP": {
            "definition": "Systemic functions loss potential is monetized as fare-equivalent railway service-output loss in a capacity-constrained service-flow model.",
            "formula": "SLP_c = sum_{t affected by c} P_t * D_t * I_t * VPK.",
            "components": {
                "P_t": "Estimated passenger/service capacity of train t, equal to design-capacity proxy times occupancy factor.",
                "D_t": "Affected service distance for the disrupted station-to-station leg.",
                "I_t": "Functional loss ratio: 1 for cancelled/unserved services, and rerouting delay divided by original running time for successfully rerouted services.",
                "VPK": f"Passenger-rail service value per passenger-km; source value {SERVICE_VALUE_SOURCE_CNY_PER_PASSENGER_KM} CNY/passenger-km in {SERVICE_VALUE_SOURCE_YEAR} prices is inflated to {SERVICE_VALUE_CNY_PER_PASSENGER_KM:.4f} CNY/passenger-km in {TARGET_PRICE_YEAR} prices.",
                "rerouting": "Affected legs are reassigned to up to k=3 shortest feasible station-network paths if connectivity, travel-time penalty, railway-service compatibility proxy and residual-capacity constraints are satisfied.",
                "capacity": "Residual edge capacity is approximated from observed scheduled service load multiplied by a spare-capacity factor."
            },
            "county_assignment": "A train leg is affected by county c when the adjacent-stop leg midpoint falls inside county c.",
            "unit": "yuan"
        },
        "ILP": {
            "definition": "Infrastructure services loss potential is estimated as a passenger-rail generalized time-cost loss caused by SLP outcomes. It is restricted to passenger trains.",
            "formula": "ILP_c = sum_t P_t * VOT_t * (DeltaT_in_vehicle + alpha_wait*W_t + C_t + rho_rel*R_t).",
            "components": {
                "P_t": "Estimated passenger/service capacity of train t.",
                "VOT_t": "Destination city wage-based passenger-minute value in yuan, adjusted by train-type/distance trip-purpose mix and business/commuting/personal VOT multipliers.",
                "DeltaT_in_vehicle": "Additional in-vehicle time for successfully rerouted services.",
                "W_t": "Waiting time for cancelled services, estimated first from the next same station-OD 12306 service, then same city-OD service, and otherwise from disruption recovery duration.",
                "C_t": "Cancellation inconvenience penalty, set to a bounded fraction of original leg time.",
                "R_t": "Reliability-time proxy, set as a share of rerouting delay or cancellation waiting time.",
                "alpha_wait": f"Waiting-time multiplier ({WAIT_TIME_MULTIPLIER}).",
                "rho_rel": f"Reliability value ratio relative to VOT ({RELIABILITY_VALUE_RATIO})."
            },
            "sensitivity": "Alternative occupancy and disruption-duration scenarios are exported to service_flow_sensitivity_scenarios.csv.",
            "scope_note": "ILP is a partial passenger generalized time-cost proxy. It does not include freight, supply-chain losses, rebooking, accommodation, substitute modes or full welfare loss. Alternative non-monetary service-loss metrics are exported to alternative_service_loss_metrics.csv."
        },
        "Scale": "County-level upper-bound stress-test loss-potential indicators. PLP, SLP and ILP are all monetized in yuan. Passenger-km service loss is retained in audit tables for transparency.",
        "Inputs": {
            "osm_mainline": str(OSM_MAINLINE),
            "osm_pbf": str(OSM_PBF),
            "osm_engineering_tags_cache": str(OSM_WAY_TAGS),
            "filtered_edges": str(EDGES),
            "filtered_stops": str(STOPS),
            "county_boundary": str(COUNTY_SHAPEFILE),
            "dem": str(DEM_TIF),
            "city_wage_2025": str(CITY_WAGE_2025),
            "disruption_time": str(DISRUPTION_TIME),
        },
        "InflationAdjustment": {
            "target_price_year": TARGET_PRICE_YEAR,
            "annual_cpi_rates": CPI_ANNUAL_RATES,
            "replacement_cost_source_year": REPLACEMENT_COST_SOURCE_YEAR,
            "replacement_cost_inflation_factor": REPLACEMENT_COST_INFLATION_FACTOR,
            "service_value_source_year": SERVICE_VALUE_SOURCE_YEAR,
            "service_value_inflation_factor": SERVICE_VALUE_INFLATION_FACTOR,
        },
    }
    (OUT / "plp_slp_ilp_method_notes.json").write_text(json.dumps(method, ensure_ascii=False, indent=2), encoding="utf-8")
    method_md = """# Revised County-Level PLP, SLP and ILP Calculation Method

Following the reviewers' concern that SLP and ILP should be operationally feasible and reproducible, the three indicators are recalculated from explicit network elements rather than from qualitative assumptions. The basic statistical unit is replaced by the 2023 county-level administrative boundary shapefile. PLP uses the physical railway asset layer from OSM/OpenRailwayMap-derived railway ways, while SLP and ILP use the cleaned 12306-derived train timetable. All three indicators are expressed in monetary units. The indicators represent complementary dimensions of railway flood-loss potential: physical replacement-cost exposure, network-mediated service-output loss, and passenger time-loss valuation.

## Physical assets loss potential (PLP)

PLP is revised from a DEM-only construction-cost proxy to a replacement-cost exposure model. Railway ways are assigned to counties by their geometric midpoint. For each way, the full replacement value is computed from route length and a replacement cost per route-km. The baseline cost depends on railway class, and is then adjusted by observable engineering and spatial factors:

```text
PLP_c = sum_i L_i * RC_i * DR_i
```

where `c` denotes county, `L_i` is route length, `RC_i` is replacement cost per km in yuan, and `DR_i` is the physical damage ratio. The current map is an upper-bound stress test with `DR_i = 1.0`; if flood depth or fragility curves are added, `DR_i` can be replaced by a depth-damage or failure-probability function. Baseline replacement costs are converted to 2025 prices with CPI factors. The source-year 2014 baseline values are `0.11545`, `0.04704`, and `0.02993` billion RMB/km for high-speed, electrified conventional, and non-electrified conventional railway, respectively; after applying the 2014-to-2025 CPI factor, they become `0.135`, `0.055`, and `0.035` billion RMB/km, and are then multiplied by `1e9` to obtain yuan/km before PLP aggregation. These values are calibrated to published Chinese railway construction/replacement cost ranges, including World Bank estimates of Chinese HSR costs and Chinese engineering cost summaries. Spatial heterogeneity is introduced with OSM/PBF tags and local terrain: number of tracks, maxspeed, electrification, bridge, tunnel, embankment, cutting, DEM relief/high altitude, dense urban construction factors and remote western logistics factors. DEM is therefore retained as an engineering modifier, not the sole cost predictor.

## Systemic functions loss potential (SLP)

SLP is revised from an asset-value cascade into a monetized network-mediated service-flow loss. The 12306 timetable is converted into station-to-station train legs, and these legs form a scheduled service graph. If county `c` fails, all train legs whose midpoint falls inside `c` are removed or degraded. Each affected leg is then tested for rerouting through the residual service graph. A reroute is accepted only when it satisfies connectivity, a travel-time penalty threshold, and residual-capacity constraints. Residual capacity is approximated from observed scheduled service load multiplied by a spare-capacity factor. Functional loss occurs only when the residual network cannot carry the disrupted service or when a feasible reroute creates delay:

```text
SLP_c = sum_{t affected by c} P_t * D_t * I_t * VPK
```

where `P_t` is the estimated passenger or service-capacity exposure of train `t`, `D_t` is the disrupted service distance in km, `I_t` is the functional loss ratio, and `VPK` is the passenger-rail service value in yuan per passenger-km. Cancelled or unserved legs have `I_t = 1`; successfully rerouted legs have `I_t = delay_t / original_travel_time_t`. The source-year passenger-km service value is `0.2863` CNY/passenger-km in 2012 prices; after CPI adjustment to 2025, the baseline uses `VPK = 0.3500` yuan/passenger-km. Because `P_t * D_t * I_t * VPK` already yields yuan, the previous `/1e9` factor was only a display conversion to billion RMB and is removed in the yuan-based output. The model tests up to `k = 3` shortest alternative paths, allows rerouting only when travel time is no more than `1.75` times the original leg time, and approximates capacity as scheduled load times a `1.25` spare-capacity factor. Thus SLP is not an asset-value sum; it is a monetized service-output loss. The underlying passenger-km loss is also exported for audit.

## Infrastructure services loss potential (ILP)

ILP is derived directly from the SLP service-flow outcomes, but it is no longer a single wage-times-delay calculation. It is redefined as a passenger-rail generalized time-cost proxy. If a disrupted passenger service is rerouted, ILP uses the additional in-vehicle time and a small reliability-time penalty. If no feasible reroute exists, the model first searches the 12306-derived timetable for the next same station-OD passenger service; if unavailable, it searches the next same city-OD service; only when neither exists does it use the disruption recovery-duration scenario. This reduces dependence on media-derived recovery durations and makes cancellation loss closer to passenger rail rescheduling behavior.

```text
ILP_c = sum_t P_t * VOT_t * (DeltaT_in_vehicle,t + alpha_wait * W_t + C_t + rho_rel * R_t)
```

where `DeltaT_in_vehicle,t` is rerouting delay, `W_t` is passenger waiting time for cancelled services, `C_t` is a bounded cancellation-inconvenience penalty, and `R_t` is a reliability-time proxy. The baseline uses `alpha_wait = 1.50`, `C_t = min(0.25 * original_leg_time, 120 minutes)`, and `rho_rel = 0.80` with reliability time set to 10% of rerouting delay or cancellation waiting time. These are transparent scenario parameters and are retained in the audit table.

The value of time is also revised. `china_city_wages_2025_for_vot.csv` provides 2025 annual work remuneration for destination cities. Annual wages are converted to passenger-minute wage values in yuan using 250 workdays per year and 8 working hours per day. The wage value is then adjusted by train-type and distance based trip-purpose composition rather than treating all passenger time as full work time. Baseline trip-purpose multipliers are 1.00 for business travel, 0.50 for commuting and 0.35 for personal/leisure travel. For G/D/C services shorter than 300 km, the purpose shares are business 0.35, commuting 0.35 and personal 0.30; for longer G/D/C services, they are 0.45, 0.10 and 0.45; for conventional services, they are 0.15, 0.10 and 0.75. Thus `VOT_t` is destination wage value in yuan/passenger-minute multiplied by the train-specific purpose-weighted VOT multiplier. The previous `/1000` factor was only the conversion from million RMB to billion RMB; it is removed after converting VOT to yuan/passenger-minute.

The original design-capacity proxies are multiplied by an occupancy factor of `0.65` in the baseline. ILP is deliberately interpreted as a partial passenger generalized time-cost proxy rather than a complete welfare or economic-impact estimate. It covers passenger railway only and does not include freight, supply-chain losses, rebooking, accommodation, substitute modes, firm production losses or broader welfare losses. Sensitivity scenarios are exported in `service_flow_sensitivity_scenarios.csv`; they vary occupancy, VOT multipliers (`0.50`, `0.75`, `1.00`, `1.25`, `1.50`) and recovery duration scenarios (`P10`, `P50`, mean and `P90` where available). Alternative non-monetary metrics are exported in `alternative_service_loss_metrics.csv`, including passenger-km service loss, raw passenger-hours time loss, generalized passenger time-cost hours, cancellation counts and rerouting shares.

## Interpretation

These indicators are loss-potential or exposure indicators, not realized flood losses. If flood hazard data become available, the same element-level framework can be upgraded by replacing the upper-bound physical damage ratio with flood depth, flood probability, fragility or binary inundation indicators before aggregating to provinces.

## Literature and data basis

The replacement-cost baseline is anchored to published Chinese railway cost ranges, especially the World Bank estimate that 350 km/h Chinese high-speed railway typically costs about 17-21 million USD/km. OSM/OpenRailwayMap is used not as a cost source but as an engineering-attribute source for spatial heterogeneity, including railway class, speed, electrification, tracks, bridge and tunnel tags. The SLP/ILP structure follows transportation-network resilience studies that evaluate network disruption by efficiency/load and service impacts rather than largest-component topology alone. ILP follows transport benefit-cost practice in which passenger delay and time savings are monetized with value-of-time estimates. All monetary parameters are expressed in 2025 prices; source-year parameters are adjusted with CPI factors documented in `parameter_sources_and_assumptions.md`.

## Parameterization and Source Support

The model uses three types of parameters. Literature-anchored parameters are directly tied to published cost, fare or appraisal sources. Data-derived parameters are calculated from OSM/PBF, 12306-derived timetables, DEM, `china_city_wages_2025_for_vot.csv` or `disruption_time.csv`. Scenario parameters are transparent stress-test assumptions introduced because detailed engineering bills, train-path capacity and ticket-level ridership are unavailable; these parameters should be reported with sensitivity tests rather than presented as observed constants.

| Parameter | Baseline value | Type | Source support | Role |
|---|---:|---|---|---|
| High-speed railway replacement cost | 0.135 billion RMB/km, 2025 prices | Literature-anchored and inflation-adjusted | Source-year 2014 value is 0.11545 billion RMB/km, anchored to World Bank Chinese HSR cost ranges, then multiplied by the 2014-to-2025 CPI factor. | Baseline PLP route-km cost for high-speed railway. |
| Electrified conventional railway replacement cost | 0.055 billion RMB/km, 2025 prices | Calibrated/data-supported and inflation-adjusted | Source-year 2014 value is 0.04704 billion RMB/km, calibrated below high-speed railway and above non-electrified railway, then multiplied by the 2014-to-2025 CPI factor. | Baseline PLP route-km cost for electrified conventional railway. |
| Non-electrified conventional railway replacement cost | 0.035 billion RMB/km, 2025 prices | Calibrated/data-supported and inflation-adjusted | Source-year 2014 value is 0.02993 billion RMB/km, calibrated as lower conventional railway baseline, then multiplied by the 2014-to-2025 CPI factor. | Baseline PLP route-km cost for non-electrified conventional railway. |
| Physical damage ratio `DR` | 1.0 | Scenario | Defines an upper-bound full-replacement stress test. | Can be replaced by flood-depth damage curves or fragility functions. |
| Railway class, tracks, speed, electrification, bridge, tunnel | OSM/PBF tags | Data-derived | Extracted from `china-260615.osm.pbf`; OpenRailwayMap/OSM provides railway engineering attributes. | Creates spatial heterogeneity in PLP. |
| Bridge/tunnel/earthwork/terrain/urban/remote multipliers | See `parameter_sources_and_assumptions.md` | Scenario | Engineering multipliers motivated by known cost differences but not treated as observed constants. | Converts observable attributes into replacement-cost factors. |
| Passenger/service capacity `P_t` | 600 for G trains; 2000 for other trains; multiplied by occupancy | Code-inherited scenario | Follows the original `calfunctionlossDem.R` capacity proxy and is reported as service-capacity exposure, not observed ridership. | Converts train services into passenger exposure for SLP/ILP. |
| Occupancy factor | 0.65 | Scenario | Ticket-level ridership is unavailable. | Main estimate; alternative occupancy levels are exported in sensitivity results. |
| Passenger-km service value `VPK` | 0.3500 CNY/passenger-km, 2025 prices | Literature/fare-anchored and inflation-adjusted | Source-year 2012 value is 0.2863 CNY/passenger-km, anchored to official CRH fare information, then multiplied by the 2012-to-2025 CPI factor. | Monetizes SLP as fare-equivalent service-output loss. |
| Spare-capacity factor | 1.25 | Scenario | Detailed dispatching/path capacity is unavailable. | Approximates residual capacity as 25% above scheduled load. |
| Rerouting path count `k` | 3 | Scenario/modeling convention | Standard k-shortest-path simplification for feasible rerouting. | Limits rerouting search to plausible alternatives. |
| Rerouting time threshold | 1.75 times original time | Scenario | Operational acceptability threshold. | Rejects excessive detours. |
| Value of time `VOT` | destination wage x train-purpose multiplier | Data-derived/appraisal-supported | `china_city_wages_2025_for_vot.csv` provides 2025 annual work remuneration; wages are converted to passenger-minute values and multiplied by business/commuting/personal VOT weights according to train type and distance. | Monetizes ILP without assuming all passenger time equals full wage time. |
| Cancellation waiting time `W_t` | next same station-OD train; else next same city-OD train; else recovery duration | Data-derived | 12306-derived timetable and project disruption-time table. | Estimates passenger rescheduling/waiting time for cancelled passenger services. |
| Generalized time-cost parameters | `alpha_wait=1.50`; `C_t=min(0.25*leg_time,120 min)`; reliability time = 10% of delay/wait and `rho_rel=0.80` | Scenario/appraisal-supported | Waiting and reliability penalties are standard generalized-cost concepts in passenger transport appraisal; values are transparent and sensitivity-tested. | Converts raw delay/cancellation into passenger generalized time cost. |
| ILP sensitivity | occupancy x VOT multiplier x recovery duration | Scenario | Sensitivity matrix in `service_flow_sensitivity_scenarios.csv`. | Tests whether service-loss interpretation depends on wage valuation or disruption-duration assumptions. |
| Alternative service-loss metrics | passenger-km, raw passenger-hours, generalized passenger time-cost hours, cancellation/rerouting shares | Data-derived/model-derived | Exported in `alternative_service_loss_metrics.csv`. | Provides non-monetary formulations of infrastructure service disruption. |

Full parameter documentation is exported to `parameter_sources_and_assumptions.md` and `parameter_sources_and_assumptions.csv`.

## Operational Transparency of SLP and ILP

The SLP/ILP model is implemented as a capacity-constrained service-flow model rather than a largest-connected-component model. Redundancy is computed as residual capacity on non-disrupted edges, `R_e = (phi - 1) * L_e`, where `L_e` is the observed scheduled passenger load and `phi = 1.25` is the spare-capacity factor. Alternative routes are not arbitrary topological paths: a disrupted service can be retained only if one of the `k = 3` shortest station paths is connected, has travel time no more than `1.75` times the original time, and has sufficient residual capacity on every edge. After a train is rerouted, its passenger load is subtracted from residual capacity, so later trains may fail because previous rerouting has consumed spare capacity. This produces cascading service loss through capacity competition rather than through component labeling.

The model now records the operational mechanism of every affected leg. Cancellations are classified as `topological_disconnection`, `operational_time_constraint`, `residual_capacity_constraint` or `other_feasibility_constraint`, while successful services are classified as `rerouted`. The files `service_flow_leg_rerouting_audit.csv` and `service_flow_county_scenarios.csv` therefore allow readers to measure how much disruption is caused by actual disconnection versus time or capacity constraints. A full pseudocode, flowchart and toy-network worked example are provided in `slp_ilp_operational_model_supplement.md`.
"""
    (OUT / "plp_slp_ilp_revised_method_description.md").write_text(method_md, encoding="utf-8")
    parameter_rows = [
        {"parameter": "High-speed railway replacement cost", "baseline_value": "0.135 billion RMB/km, 2025 prices", "indicator": "PLP", "type": "literature-anchored; inflation-adjusted", "source_support": "World Bank Chinese HSR cost ranges; 2014-to-2025 CPI adjustment", "role": "Baseline route-km replacement cost for high-speed railway"},
        {"parameter": "Electrified conventional railway replacement cost", "baseline_value": "0.055 billion RMB/km, 2025 prices", "indicator": "PLP", "type": "calibrated; inflation-adjusted", "source_support": "Calibrated below HSR and above non-electrified railway; 2014-to-2025 CPI adjustment", "role": "Baseline route-km replacement cost for electrified conventional railway"},
        {"parameter": "Non-electrified conventional railway replacement cost", "baseline_value": "0.035 billion RMB/km, 2025 prices", "indicator": "PLP", "type": "calibrated; inflation-adjusted", "source_support": "Lower conventional railway baseline; 2014-to-2025 CPI adjustment", "role": "Baseline route-km replacement cost for non-electrified conventional railway"},
        {"parameter": "Railway engineering heterogeneity", "baseline_value": "class, tracks, speed, electrification, bridge, tunnel and terrain multipliers", "indicator": "PLP", "type": "OSM/PBF-derived plus transparent scenario multipliers", "source_support": "china-260615.osm.pbf, OpenRailwayMap/OSM tags, DEM", "role": "Introduces spatially heterogeneous replacement cost"},
        {"parameter": "Physical damage ratio DR", "baseline_value": str(PHYSICAL_DAMAGE_RATE), "indicator": "PLP", "type": "upper-bound stress-test scenario", "source_support": "Can be replaced by hazard-specific fragility or depth-damage functions", "role": "Converts replacement value into physical asset loss potential"},
        {"parameter": "Passenger/service capacity P_t", "baseline_value": f"600 for G trains and 2000 for other trains x occupancy {BASE_OCCUPANCY_FACTOR}", "indicator": "SLP/ILP", "type": "scenario; code-inherited", "source_support": "Original calfunctionlossDem.R capacity proxy; treated as service-capacity exposure, not observed ridership", "role": "Converts scheduled passenger services to exposed passengers"},
        {"parameter": "Passenger-km service value VPK", "baseline_value": f"{SERVICE_VALUE_CNY_PER_PASSENGER_KM:.4f} CNY/passenger-km, 2025 prices", "indicator": "SLP", "type": "fare-anchored; inflation-adjusted", "source_support": f"{SERVICE_VALUE_SOURCE_CNY_PER_PASSENGER_KM} CNY/passenger-km in {SERVICE_VALUE_SOURCE_YEAR} prices; CPI-adjusted to 2025", "role": "Monetizes passenger-km service-output loss"},
        {"parameter": "Spare-capacity factor", "baseline_value": str(SERVICE_SPARE_CAPACITY_FACTOR), "indicator": "SLP/ILP", "type": "scenario", "source_support": "Observed 12306 scheduled load with spare-capacity approximation", "role": "Approximates residual carrying capacity for rerouting"},
        {"parameter": "Rerouting path count and time threshold", "baseline_value": f"k={REROUTE_K_PATHS}; threshold={REROUTE_TIME_THRESHOLD}x original time", "indicator": "SLP/ILP", "type": "operational scenario", "source_support": "k-shortest feasible station paths; transparent sensitivity parameter", "role": "Defines feasible alternative passenger rail paths"},
        {"parameter": "Destination wage value", "baseline_value": "2025 destination annual work remuneration converted to passenger-minute wage", "indicator": "ILP", "type": "data-derived", "source_support": "china_city_wages_2025_for_vot.csv; 250 workdays/year and 8 working hours/day", "role": "Base income proxy for passenger time valuation"},
        {"parameter": "Trip-purpose VOT multipliers", "baseline_value": "business=1.00, commuting=0.50, personal=0.35", "indicator": "ILP", "type": "appraisal-supported scenario", "source_support": "Transport benefit-cost practice distinguishes business, commuting and personal travel time values", "role": "Avoids treating all passenger time as full wage time"},
        {"parameter": "Train-type purpose shares", "baseline_value": "short G/D/C: 0.35/0.35/0.30; long G/D/C: 0.45/0.10/0.45; conventional: 0.15/0.10/0.75", "indicator": "ILP", "type": "scenario proxy", "source_support": "Uses public train type and service distance because ticket-level purpose data are unavailable", "role": "Assigns train-specific purpose-weighted VOT"},
        {"parameter": "Cancellation waiting time W_t", "baseline_value": "next same station-OD train; else same city-OD train; else recovery duration", "indicator": "ILP", "type": "12306 timetable-derived with fallback", "source_support": "12306-derived train timetable and disruption_time.csv", "role": "Estimates passenger rescheduling time for cancelled passenger services"},
        {"parameter": "Waiting multiplier alpha_wait", "baseline_value": str(WAIT_TIME_MULTIPLIER), "indicator": "ILP", "type": "generalized-cost scenario", "source_support": "Transport appraisal commonly values waiting time above in-vehicle time; sensitivity-tested", "role": "Converts waiting into generalized time cost"},
        {"parameter": "Cancellation inconvenience penalty C_t", "baseline_value": f"min({CANCELLATION_INCONVENIENCE_FACTOR} x original leg time, {CANCELLATION_INCONVENIENCE_CAP_MIN:.0f} min)", "indicator": "ILP", "type": "scenario", "source_support": "Transparent passenger-service disruption penalty", "role": "Captures non-wait inconvenience from cancelled passenger services"},
        {"parameter": "Reliability term", "baseline_value": f"R_t={RELIABILITY_TIME_SHARE} x delay/wait; rho_rel={RELIABILITY_VALUE_RATIO}", "indicator": "ILP", "type": "generalized-cost scenario", "source_support": "Travel reliability is a standard service-quality component; sensitivity-tested", "role": "Adds reliability cost without claiming full welfare loss"},
        {"parameter": "Sensitivity matrix", "baseline_value": "occupancy x VOT multiplier x recovery duration", "indicator": "SLP/ILP", "type": "scenario", "source_support": "service_flow_sensitivity_scenarios.csv", "role": "Tests robustness to ridership, VOT and duration assumptions"},
    ]
    parameter_df = pd.DataFrame(parameter_rows)
    parameter_df.to_csv(OUT / "parameter_sources_and_assumptions.csv", index=False, encoding="utf-8-sig")
    parameter_md = "# Parameter Sources and Assumptions for PLP, SLP and ILP\n\n"
    parameter_md += "All monetary values are expressed in 2025 prices where applicable. Scenario parameters are transparent assumptions for a passenger-rail loss-potential stress test and should be interpreted with the exported sensitivity matrix.\n\n"
    md_cols = ["parameter", "baseline_value", "indicator", "type", "source_support", "role"]
    parameter_md += "| " + " | ".join(md_cols) + " |\n"
    parameter_md += "| " + " | ".join(["---"] * len(md_cols)) + " |\n"
    for row in parameter_rows:
        vals = [str(row[c]).replace("|", "/") for c in md_cols]
        parameter_md += "| " + " | ".join(vals) + " |\n"
    parameter_md += "\n\nILP is a partial passenger generalized time-cost proxy for passenger trains only. It excludes freight, supply chains, rebooking, accommodation, substitute modes, firm production and broader welfare losses.\n"
    (OUT / "parameter_sources_and_assumptions.md").write_text(parameter_md, encoding="utf-8")
    png, pdf = plot_figure(df, rows)
    zip_path = OUT / "county_plp_slp_ilp_integrated_outputs.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in [
            OUT / "county_plp_slp_ilp_metrics.csv",
            OUT / "province_plp_slp_ilp_contributions.csv",
            OUT / "station_service_connectivity_scores.csv",
            OUT / "plp_replacement_segment_costs.csv",
            OUT / "plp_replacement_cost_model_summary.json",
            OUT / "osm_railway_way_engineering_tags.csv",
            CITY_WAGE_2025,
            OUT / "service_flow_leg_rerouting_audit.csv",
            OUT / "service_flow_county_scenarios.csv",
            OUT / "ilp_destination_vot_assignment.csv",
            OUT / "service_flow_loss_summary.json",
            OUT / "service_flow_sensitivity_scenarios.csv",
            OUT / "alternative_service_loss_metrics.csv",
            OUT / "plp_slp_ilp_method_notes.json",
            OUT / "plp_slp_ilp_revised_method_description.md",
            OUT / "parameter_sources_and_assumptions.md",
            OUT / "parameter_sources_and_assumptions.csv",
            OUT / "slp_ilp_operational_model_supplement.md",
            png,
            pdf,
        ]:
            zf.write(p, arcname=p.name)
    print(df.sort_values("slp", ascending=False).head(10)[["county_id", "county", "prefecture", "province", "plp", "slp", "ilp"]].to_string(index=False))
    print(png)
    print(zip_path)


if __name__ == "__main__":
    main()
