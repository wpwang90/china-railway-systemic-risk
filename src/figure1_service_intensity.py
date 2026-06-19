from pathlib import Path
import importlib.util
import json
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PatchCollection
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
import shapefile
from shapely.geometry import shape, mapping


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
SRC = BASE / "outputs" / "nature_cities_city_figures"
OUT = BASE / "outputs" / "nature_cities_fig1_service_only_en"
OUT.mkdir(parents=True, exist_ok=True)
DATA = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data")
POP_RASTER = DATA / "SSPs" / "Pops" / "SSP2RCP4_5" / "grid_pop_count2025_SSP2_RCP4_5.tif"
NINE_DASH = DATA / "shapefile" / "SouthSea" / "九段线.shp"
SCS_ISLANDS = DATA / "shapefile" / "SouthSea" / "南海诸岛及其它岛屿.shp"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v1 = load_module("nature_city_v1", BASE / "work" / "generate_nature_cities_main_figures.py")
calc = load_module("calc_county", BASE / "work" / "calculate_plp_slp_ilp_county_and_plot.py")

CLUSTER_EN = {
    "京津冀": "Beijing-Tianjin-Hebei",
    "长三角": "Yangtze River Delta",
    "珠三角": "Pearl River Delta",
    "成渝": "Chengdu-Chongqing",
    "长江中游": "Middle Yangtze",
    "中原": "Central Plains",
    "关中": "Guanzhong",
    "其他城市": "Other cities",
}

CLUSTER_COLORS = {
    "京津冀": "#4e79a7",
    "长三角": "#59a14f",
    "珠三角": "#f28e2b",
    "成渝": "#e15759",
    "长江中游": "#76b7b2",
    "中原": "#edc948",
    "关中": "#b07aa1",
    "其他城市": "#bab0ac",
    "跨城市群": "#9c9c9c",
}

CITY_EN = {
    "北京": "Beijing", "上海": "Shanghai", "广州": "Guangzhou", "深圳": "Shenzhen", "武汉": "Wuhan",
    "郑州": "Zhengzhou", "南京": "Nanjing", "杭州": "Hangzhou", "成都": "Chengdu", "重庆": "Chongqing",
    "天津": "Tianjin", "西安": "Xi'an", "长沙": "Changsha", "合肥": "Hefei", "济南": "Jinan",
    "青岛": "Qingdao", "沈阳": "Shenyang", "哈尔滨": "Harbin", "南昌": "Nanchang", "福州": "Fuzhou",
    "石家庄": "Shijiazhuang", "太原": "Taiyuan", "南宁": "Nanning", "昆明": "Kunming", "贵阳": "Guiyang",
    "兰州": "Lanzhou", "乌鲁木齐": "Urumqi", "厦门": "Xiamen", "苏州": "Suzhou", "无锡": "Wuxi",
    "东莞": "Dongguan", "惠州": "Huizhou", "佛山": "Foshan", "宁波": "Ningbo", "温州": "Wenzhou",
    "南通": "Nantong", "徐州": "Xuzhou", "常州": "Changzhou", "洛阳": "Luoyang", "襄阳": "Xiangyang",
    "绍兴": "Shaoxing", "嘉兴": "Jiaxing", "保定": "Baoding", "镇江": "Zhenjiang",
}


def city_label(name):
    s = str(name)
    for suffix in ["特别行政区", "自治州", "地区", "市", "县"]:
        s = s.replace(suffix, "")
    return CITY_EN.get(s, s)


def setup():
    v1.setup_style()
    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 6.2,
        "axes.titlesize": 7.2,
        "axes.labelsize": 6.2,
        "xtick.labelsize": 5.4,
        "ytick.labelsize": 5.4,
        "legend.fontsize": 5.2,
        "figure.dpi": 600,
    })


def full_box(ax, lw=0.55, color="#333333"):
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(lw)
        spine.set_color(color)


def panel_label(ax, label):
    return ax.text(-0.035, 1.035, label, transform=ax.transAxes, ha="left", va="bottom",
                   fontsize=7.4, fontweight="bold", clip_on=False)


def load_data():
    city_rows, _, _ = v1.load_city_geometries()
    city = pd.read_csv(SRC / "nature_cities_city_metrics.csv", dtype={"city_id": str})
    edge = pd.read_csv(SRC / "city_train_service_edges.csv", dtype={"city_id_a": str, "city_id_b": str})
    pop = city_population_from_grid(city_rows)
    city = city.merge(pop, on="city_id", how="left")
    return city_rows, city, edge


def city_population_from_grid(city_rows):
    cache = OUT / "city_population_2025_ssp2_rcp45.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype={"city_id": str})

    with rasterio.open(POP_RASTER) as ds:
        arr = ds.read(1).astype("float64")
        if ds.nodata is not None:
            arr[arr == ds.nodata] = np.nan
        arr[~np.isfinite(arr)] = 0
        arr[arr < 0] = 0
        shapes = []
        for i, r in enumerate(city_rows, start=1):
            geom = r["geometry"]
            if geom is None or geom.is_empty:
                continue
            shapes.append((mapping(geom), i))
        zones = rasterize(
            shapes,
            out_shape=arr.shape,
            transform=ds.transform,
            fill=0,
            dtype="int32",
            all_touched=True,
        )
    sums = np.bincount(zones.ravel(), weights=arr.ravel(), minlength=len(city_rows) + 1)
    pop = pd.DataFrame({
        "city_id": [str(r["city_id"]) for r in city_rows],
        "population_2025": sums[1:len(city_rows) + 1],
    })
    pop.to_csv(cache, index=False)
    return pop


def province_geoms():
    gj = json.loads(calc.PROVINCES.read_text(encoding="utf-8"))
    return [(f["properties"].get("name", ""), shape(f["geometry"])) for f in gj["features"]]


PROVINCES = province_geoms()


def read_shp_geoms(path):
    reader = shapefile.Reader(str(path))
    return [shape(s.__geo_interface__) for s in reader.shapes()]


NINE_DASH_GEOMS = read_shp_geoms(NINE_DASH)
SCS_ISLAND_GEOMS = read_shp_geoms(SCS_ISLANDS)


def patches_for_geom(geom, simplify=0.035):
    patches = []
    g = geom.simplify(simplify, preserve_topology=True)
    if g.geom_type == "Polygon":
        patches.append(MplPolygon(np.asarray(g.exterior.coords), closed=True))
    elif g.geom_type == "MultiPolygon":
        for part in g.geoms:
            if not part.is_empty:
                patches.append(MplPolygon(np.asarray(part.exterior.coords), closed=True))
    return patches


def plot_line_geom(ax, geom, **kwargs):
    if geom.geom_type == "LineString":
        xs, ys = geom.xy
        ax.plot(xs, ys, **kwargs)
    elif geom.geom_type == "MultiLineString":
        for part in geom.geoms:
            xs, ys = part.xy
            ax.plot(xs, ys, **kwargs)


def add_scs_inset(ax):
    inset = ax.inset_axes([0.81, 0.02, 0.165, 0.315])
    inset.set_facecolor("#ffffff")
    for name, geom in PROVINCES:
        pc = PatchCollection(
            patches_for_geom(geom, simplify=0.035),
            facecolor="#f7f7f7",
            edgecolor="#d6d6d6",
            linewidth=0.14,
            zorder=0,
        )
        inset.add_collection(pc)
    for geom in SCS_ISLAND_GEOMS:
        pc = PatchCollection(
            patches_for_geom(geom, simplify=0.01),
            facecolor="#f1f1f1",
            edgecolor="#aaaaaa",
            linewidth=0.16,
            zorder=1,
        )
        inset.add_collection(pc)
    for geom in NINE_DASH_GEOMS:
        plot_line_geom(inset, geom, color="#3f3f3f", lw=0.72, ls=(0, (4.2, 3.0)), zorder=3)
    inset.set_xlim(105.2, 125.2)
    inset.set_ylim(2.4, 26.9)
    inset.set_aspect("equal")
    inset.set_xticks([])
    inset.set_yticks([])
    for spine in inset.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(0.48)
        spine.set_color("#333333")


def base_map(ax, city_rows=None):
    if city_rows:
        for r in city_rows:
            geom = r.get("geometry")
            if geom is None or geom.is_empty:
                continue
            pc = PatchCollection(
                patches_for_geom(geom, simplify=0.025),
                facecolor="#eef1ef",
                edgecolor="#d6ddd9",
                linewidth=0.10,
                zorder=0,
            )
            ax.add_collection(pc)
    for name, geom in PROVINCES:
        if city_rows and name != "台湾省":
            continue
        face = "#eef1ef" if name != "台湾省" else "#e6e9e8"
        pc = PatchCollection(
            patches_for_geom(geom),
            facecolor=face,
            edgecolor="#c4cac6" if not city_rows else "#cfd5d2",
            linewidth=0.18 if not city_rows else 0.14,
            zorder=0,
        )
        ax.add_collection(pc)
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_xticks([80, 100, 120])
    ax.set_xticklabels(["80°E", "100°E", "120°E"])
    ax.set_yticks([20, 30, 40, 50])
    ax.set_yticklabels(["20°N", "30°N", "40°N", "50°N"])
    ax.tick_params(axis="both", which="major", direction="out", length=2.2, width=0.5, pad=1.5, labelsize=4.8)
    for spine in ax.spines.values():
        spine.set_linewidth(0.6)
        spine.set_color("#777777")
        spine.set_visible(True)
    add_scs_inset(ax)


def draw_main_map(ax, city, edge, city_rows=None):
    base_map(ax, city_rows=city_rows)
    top_edges = edge.sort_values("service_weight", ascending=False).head(1450).dropna(subset=["lon_a", "lat_a", "lon_b", "lat_b"])
    segs = [[(r.lon_a, r.lat_a), (r.lon_b, r.lat_b)] for r in top_edges.itertuples()]
    lws = 0.25 * (0.18 + 2.75 * np.sqrt(top_edges["service_weight"] / max(top_edges["service_weight"].max(), 1)))
    lc = LineCollection(segs, colors="#2b6cb0", linewidths=lws, alpha=0.55, zorder=1)
    ax.add_collection(lc)

    nodes = city[city["weighted_stop_frequency"] > 0].copy()
    vmax = np.nanpercentile(nodes["weighted_stop_frequency"], 98)
    norm = Normalize(vmin=0, vmax=vmax)
    pop = nodes["population_2025"].fillna(0).clip(lower=0)
    bins = [0, 1e5, 1e6, 1e7, np.inf]
    size_levels = np.array([1.8, 3.4, 7.2, 20.0], dtype=float)
    pop_class = pd.cut(pop, bins=bins, labels=False, include_lowest=True).fillna(0).astype(int)
    sizes = size_levels[pop_class]
    sc = ax.scatter(
        nodes["lon"], nodes["lat"],
        s=sizes,
        c=nodes["weighted_stop_frequency"],
        cmap="RdYlGn",
        norm=norm,
        alpha=0.90,
        edgecolor="white",
        linewidth=0.16,
        zorder=3,
    )
    label_offsets = {
        "Beijing": (2.2, 1.35), "Shanghai": (-3.4, 1.20), "Guangzhou": (-2.7, -2.20),
        "Shenzhen": (3.0, -2.35), "Dongguan": (-4.2, -0.82), "Huizhou": (2.6, 0.95),
        "Zhengzhou": (1.8, 1.75), "Nanjing": (2.15, 2.50), "Suzhou": (4.05, 1.70),
        "Chengdu": (-4.8, 1.15), "Chongqing": (2.35, -1.65), "Changsha": (2.35, -2.10),
        "Hangzhou": (3.55, -2.00), "Jinan": (2.2, 2.25), "Wuhan": (2.2, 0.85),
    }
    for _, r in city.nlargest(10, "station_service_score").iterrows():
        label = city_label(r["city"])
        dx, dy = label_offsets.get(label, (1.0, 0.8))
        ax.annotate(
            label,
            xy=(r["lon"], r["lat"]),
            xytext=(r["lon"] + dx, r["lat"] + dy),
            fontsize=4.8,
            ha="left" if dx >= 0 else "right",
            va="center",
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.68, pad=0.25),
            arrowprops=dict(arrowstyle="-", color="#4a4a4a", lw=0.55, shrinkA=1.5, shrinkB=3.5),
            zorder=5,
        )
    panel_label(ax, "b")

    handles = [ax.scatter([], [], s=s, facecolor="#d8d8d8", edgecolor="#666666", linewidth=0.28)
               for s in size_levels]
    leg1 = ax.legend(
        handles, [r"$<10^5$", r"$10^5$-$10^6$", r"$10^6$-$10^7$", r"$>10^7$"],
        title="Population",
        loc="lower left",
        bbox_to_anchor=(0.012, 0.02),
        frameon=False,
        labelspacing=0.8,
        handletextpad=1.2,
        borderpad=0.2,
    )
    leg1.get_title().set_fontsize(5.1)
    ax.add_artist(leg1)
    line_handles = [
        Line2D([0], [0], color="#2b6cb0", lw=0.35, alpha=0.55),
        Line2D([0], [0], color="#2b6cb0", lw=0.95, alpha=0.55),
    ]
    ax.legend(
        line_handles, ["Lower", "Higher"],
        title="Intercity\nservice link",
        loc="lower left",
        bbox_to_anchor=(0.17, 0.02),
        frameon=False,
        labelspacing=0.65,
        borderpad=0.2,
    )
    ax.get_legend().get_title().set_fontsize(5.1)
    return sc


def cdf_panel(ax, city):
    vals = city.loc[city["weighted_stop_frequency"] > 0, "weighted_stop_frequency"].sort_values().to_numpy()
    y = np.arange(1, len(vals) + 1) / len(vals)
    ax.plot(vals / vals.max() * 100, y, color="#087f5b", lw=1.8)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("")
    ax.set_ylabel("CDF proportion\nof cities")
    panel_label(ax, "a")
    ax.grid(color="#e5e5e5", lw=0.55)
    full_box(ax)


def hubs_bar(ax, city):
    top = city.nlargest(10, "station_service_score").sort_values("station_service_score")
    ax.barh([city_label(x) for x in top["city"]], top["station_service_score"], color="#b8c8c5", edgecolor="white")
    ax.set_xlabel("")
    panel_label(ax, "c")
    ax.grid(axis="x", color="#e5e5e5", lw=0.55)
    ax.tick_params(axis="y", labelsize=5.0)
    ax.tick_params(axis="x", labelsize=4.8)
    full_box(ax)


def cluster_compare(ax, city, panel="d"):
    g = city.groupby("urban_cluster", as_index=False).agg(
        service=("weighted_stop_frequency", "sum"),
        hubs=("station_service_score", "sum"),
        cities=("city_id", "count"),
    )
    g["cluster_en"] = g["urban_cluster"].map(CLUSTER_EN).fillna(g["urban_cluster"])
    g = g[g["urban_cluster"] != "其他城市"].sort_values("service")
    y = np.arange(len(g))
    ax.barh(y - 0.17, g["service"] / g["service"].sum() * 100, height=0.30, color="#74a9cf", label="Scheduled service")
    ax.barh(y + 0.17, g["hubs"] / g["hubs"].sum() * 100, height=0.30, color="#fdae6b", label="Hub score")
    ax.set_yticks(y)
    ax.set_yticklabels(g["cluster_en"])
    ax.set_xlabel("Share among clusters (%)", fontsize=5.0, labelpad=1)
    panel_label(ax, panel)
    ax.legend(frameon=False, fontsize=5.2, loc="lower right")
    ax.grid(axis="x", color="#e5e5e5", lw=0.55)
    ax.tick_params(axis="y", labelsize=4.8)
    ax.tick_params(axis="x", labelsize=4.8)
    full_box(ax)


def top_intercity_links(ax, edge, city, panel="d"):
    top = edge.sort_values("service_weight", ascending=False).head(10).copy()
    top["pair"] = top.apply(lambda r: f"{city_label(r['city_a'])} - {city_label(r['city_b'])}", axis=1)
    cluster_map = {}
    for r in city[["city", "urban_cluster"]].itertuples(index=False):
        cluster_map[city_label(r.city)] = r.urban_cluster
    top["cluster_a"] = top["city_a"].map(lambda x: cluster_map.get(city_label(x), "其他城市"))
    top["cluster_b"] = top["city_b"].map(lambda x: cluster_map.get(city_label(x), "其他城市"))
    top["link_cluster"] = np.where(top["cluster_a"] == top["cluster_b"], top["cluster_a"], "跨城市群")
    top["color"] = top["link_cluster"].map(CLUSTER_COLORS).fillna(CLUSTER_COLORS["其他城市"])
    top = top.sort_values("service_weight")
    y = np.arange(len(top))
    ax.barh(y, top["service_weight"], color=top["color"], edgecolor="white", height=0.62)
    ax.set_yticks(y)
    xmax = top["service_weight"].max() * 1.20
    xmin = -xmax * 0.34
    ax.set_xlim(xmin, xmax)
    ax.set_xticks([0, 200, 400, 600, 800, 1000])
    ax.set_yticklabels([])
    ax.tick_params(axis="y", length=0)
    for yi, pair in zip(y, top["pair"]):
        ax.text(-xmax * 0.018, yi, pair, va="center", ha="right", fontsize=4.8, color="#222222")
    for yi, val in zip(y, top["service_weight"]):
        ax.text(val + xmax * 0.015, yi, f"{val:.0f}", va="center", fontsize=4.8, color="#333333")
    ax.set_xlabel("Intercity link service weight", fontsize=5.4, labelpad=1)
    panel_label(ax, panel)
    ax.grid(axis="x", color="#e5e5e5", lw=0.55)
    ax.tick_params(axis="x", labelsize=4.8)
    shown = []
    handles = []
    for cluster in top.sort_values("service_weight", ascending=False)["link_cluster"]:
        if cluster not in shown:
            shown.append(cluster)
            handles.append(Line2D([0], [0], marker="s", color="none", markerfacecolor=CLUSTER_COLORS.get(cluster, "#9c9c9c"),
                                  markeredgecolor="none", markersize=4.2, label=CLUSTER_EN.get(cluster, "Cross-cluster")))
    ax.legend(handles=handles, frameon=False, fontsize=4.6, loc="lower right", ncol=1, handletextpad=0.3)
    full_box(ax)


def hub_to_hub_matrix(ax, city, edge, panel="e"):
    hubs = city.nlargest(10, "station_service_score")[["city_id", "city"]].copy()
    ids = hubs["city_id"].astype(str).tolist()
    labels = [city_label(x) for x in hubs["city"]]
    idx = {cid: i for i, cid in enumerate(ids)}
    mat = np.zeros((len(ids), len(ids)))
    for r in edge.itertuples():
        a, b = str(r.city_id_a), str(r.city_id_b)
        if a in idx and b in idx:
            mat[idx[a], idx[b]] += r.service_weight
            mat[idx[b], idx[a]] += r.service_weight
    mat[np.eye(len(ids), dtype=bool)] = 0
    masked = np.ma.masked_where(mat <= 0, mat)
    cmap = plt.cm.YlOrRd.copy()
    cmap.set_bad("#ffffff")
    im = ax.imshow(masked, cmap=cmap)
    ax.set_facecolor("#ffffff")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=5.6)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=5.6)
    ax.set_title(f"{panel}  Service intensity among major hubs", loc="left", fontweight="bold")
    ax.set_xticks(np.arange(-0.5, len(labels), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(labels), 1), minor=True)
    ax.grid(which="minor", color="#f0f0f0", linewidth=0.55)
    ax.tick_params(which="minor", bottom=False, left=False)
    cb = plt.colorbar(im, ax=ax, fraction=0.038, pad=0.012)
    cb.ax.set_ylabel("Service weight", fontsize=6)
    cb.ax.tick_params(labelsize=5.5)


def write_legend():
    legend = """Fig. 1 | Passenger rail service intensity and intercity service structure in China. a, Cumulative distribution of city-level passenger rail service intensity. Service intensity is a supply-side timetable indicator derived from 12306 scheduled passenger services; it measures the weighted density of scheduled passenger train stops in each city and should be interpreted as service supply rather than observed ridership or ticket sales. b, National map of city-level passenger rail service intensity and major intercity service links. Point colour indicates passenger rail service intensity, point size indicates city population aggregated from the 2025 SSP2-RCP4.5 gridded population dataset using four powers-of-ten classes (<10^5, 10^5-10^6, 10^6-10^7 and >10^7 people), and blue line width indicates the relative strength of scheduled intercity passenger rail links aggregated from adjacent stop-to-stop train legs between cities. Taiwan is retained in the national basemap and shown without service data where no matched timetable records are available; the South China Sea inset uses local vector layers for islands and the nine-dash line. c, Ranking of the ten leading passenger rail service hubs, measured by a hub score that combines scheduled stop intensity and station connectivity. d, Comparison of service concentration across major urban agglomerations, showing each agglomeration's share of scheduled service intensity and hub score among the selected urban clusters. e, The ten strongest intercity passenger rail links, listing the city pair and aggregated intercity link service weight. Together, the panels describe the baseline passenger rail service geography used later for service-flow disruption analysis; PLP, SLP and ILP are not combined in this figure because they represent distinct impact dimensions.
"""
    (OUT / "fig1_service_only_english_legend.md").write_text(legend, encoding="utf-8")
    (OUT / "fig1_service_only_english_legend.txt").write_text(legend, encoding="utf-8")


def make_figure():
    setup()
    city_rows, city, edge = load_data()
    fig = plt.figure(figsize=(10.24, 6.40), dpi=600)
    ax_a = fig.add_axes([0.125, 0.690, 0.125, 0.205])
    cdf_panel(ax_a, city)
    hubs_bar(fig.add_axes([0.125, 0.470, 0.125, 0.160]), city)
    cluster_compare(fig.add_axes([0.125, 0.145, 0.125, 0.265]), city, panel="d")

    ax_map = fig.add_axes([0.285, 0.405, 0.535, 0.490])
    sc = draw_main_map(ax_map, city, edge, city_rows=city_rows)
    cax = ax_map.inset_axes([0.28, 0.91, 0.46, 0.035])
    cb = fig.colorbar(sc, cax=cax, orientation="horizontal")
    cb.ax.xaxis.set_label_position("top")
    cb.ax.set_xlabel("Passenger rail service intensity", fontsize=5.8, labelpad=1)
    cb.ax.tick_params(labelsize=5.3)

    ax_e = fig.add_axes([0.285, 0.145, 0.535, 0.205])
    top_intercity_links(ax_e, edge, city, panel="e")
    fig.canvas.draw()
    pos_b = ax_map.get_position()
    pos_e = ax_e.get_position()
    ax_e.set_position([pos_b.x0, pos_e.y0, pos_b.width, pos_e.height])
    for txt in list(ax_a.texts):
        if txt.get_text() == "a":
            txt.remove()
    for txt in list(ax_map.texts):
        if txt.get_text() == "b":
            txt.remove()
    pos_a = ax_a.get_position()
    pos_b = ax_map.get_position()
    label_y = max(pos_a.y1, pos_b.y1) + 0.006
    fig.text(pos_a.x0 - 0.006, label_y, "a", ha="left", va="bottom", fontsize=7.4, fontweight="bold")
    fig.text(pos_b.x0 - 0.006, label_y, "b", ha="left", va="bottom", fontsize=7.4, fontweight="bold")
    write_legend()
    fig.savefig(OUT / "fig1_service_only_english.png", dpi=300)
    fig.savefig(OUT / "fig1_service_only_english.pdf")
    plt.close(fig)

    with zipfile.ZipFile(OUT / "fig1_service_only_english_outputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        bundle = (
            list(OUT.glob("fig1_service_only_english.*"))
            + list(OUT.glob("fig1_service_only_english_legend.*"))
            + list(OUT.glob("city_population_2025_ssp2_rcp45.csv"))
        )
        for p in bundle:
            z.write(p, arcname=p.name)
    print(OUT / "fig1_service_only_english.png")


if __name__ == "__main__":
    make_figure()
