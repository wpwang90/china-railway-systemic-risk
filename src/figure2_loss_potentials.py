from pathlib import Path
import importlib.util
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Circle
import numpy as np
import pandas as pd
from scipy import stats


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
SRC = BASE / "outputs" / "nature_cities_city_figures"
OUT = BASE / "outputs" / "nature_cities_city_figures_v3"
OUT.mkdir(parents=True, exist_ok=True)
FIG1_OUT = BASE / "outputs" / "nature_cities_fig1_service_only_en"
DATA = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/ForRailway/Data")
NINE_DASH = DATA / "shapefile" / "SouthSea" / "九段线.shp"
SCS_ISLANDS = DATA / "shapefile" / "SouthSea" / "南海诸岛及其它岛屿.shp"
COUNTY_2023 = DATA / "2023年县级" / "2023年县级" / "县级.shp"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v1 = load_module("nature_city_v1", BASE / "work" / "generate_nature_cities_main_figures.py")


def read_shp_geoms(path):
    if not path.exists():
        return []
    return [v1.shape(sr.shape.__geo_interface__) for sr in v1.shapefile.Reader(str(path), encoding="utf-8", encodingErrors="replace").iterShapeRecords()]


NINE_DASH_GEOMS = read_shp_geoms(NINE_DASH)
SCS_ISLAND_GEOMS = read_shp_geoms(SCS_ISLANDS)


def taiwan_geoms():
    if not COUNTY_2023.exists():
        return []
    out = []
    reader = v1.shapefile.Reader(str(COUNTY_2023), encoding="utf-8", encodingErrors="replace")
    for sr in reader.iterShapeRecords():
        rec = sr.record.as_dict()
        txt = " ".join(map(str, rec.values()))
        if "台湾" in txt or "台灣" in txt or "Taiwan" in txt:
            out.append(v1.shape(sr.shape.__geo_interface__))
    return out


TAIWAN_GEOMS = taiwan_geoms()

METRICS = {
    "PLP": ("plp_yuan", "#2c7fb8", "Physical asset loss"),
    "SLP": ("slp_yuan", "#41ab5d", "Systemic service loss"),
    "ILP": ("ilp_yuan", "#d73027", "Passenger time-loss cost"),
}

CLUSTER_EN = {
    "京津冀": "BTH",
    "长三角": "YRD",
    "珠三角": "Pearl Delta",
    "成渝": "Chengdu-\nChongqing",
    "长江中游": "Middle Yangtze",
    "中原": "Central Plains",
    "关中": "Guanzhong",
    "其他城市": "Other cities",
}

CITY_EN = {
    "北京": "Beijing", "上海": "Shanghai", "广州": "Guangzhou", "深圳": "Shenzhen",
    "武汉": "Wuhan", "郑州": "Zhengzhou", "南京": "Nanjing", "杭州": "Hangzhou",
    "成都": "Chengdu", "重庆": "Chongqing", "天津": "Tianjin", "西安": "Xi'an",
    "长沙": "Changsha", "合肥": "Hefei", "济南": "Jinan", "青岛": "Qingdao",
    "沈阳": "Shenyang", "哈尔滨": "Harbin", "南昌": "Nanchang", "福州": "Fuzhou",
    "石家庄": "Shijiazhuang", "太原": "Taiyuan", "南宁": "Nanning", "昆明": "Kunming",
    "贵阳": "Guiyang", "兰州": "Lanzhou", "乌鲁木齐": "Urumqi", "厦门": "Xiamen",
    "苏州": "Suzhou", "无锡": "Wuxi", "东莞": "Dongguan", "惠州": "Huizhou",
    "佛山": "Foshan", "宁波": "Ningbo", "温州": "Wenzhou", "南通": "Nantong",
    "徐州": "Xuzhou", "常州": "Changzhou", "洛阳": "Luoyang", "襄阳": "Xiangyang",
    "绍兴": "Shaoxing", "嘉兴": "Jiaxing", "保定": "Baoding", "镇江": "Zhenjiang",
    "赣州": "Ganzhou", "郴州": "Chenzhou", "曲靖": "Qujing", "昆明": "Kunming",
    "六盘水": "Liupanshui", "广安": "Guang'an", "香港": "Hong Kong",
    "黔南布依族苗族": "Qiannan", "黔南布依族苗族自治州": "Qiannan",
    "上饶": "Shangrao", "宜昌": "Yichang", "三门峡": "Sanmenxia",
    "廊坊": "Langfang", "滁州": "Chuzhou", "吉安": "Ji'an",
    "长春": "Changchun", "秦皇岛": "Qinhuangdao",
    "葫芦岛": "Huludao", "漳州": "Zhangzhou",
}


def city_label(name, city_id=None):
    s = str(name)
    for suffix in ["特别行政区", "自治州", "地区", "市", "县"]:
        s = s.replace(suffix, "")
    return CITY_EN.get(s, f"City {city_id}" if city_id is not None else s)


def known_city_label(name):
    s = str(name)
    for suffix in ["特别行政区", "自治州", "地区", "市", "县"]:
        s = s.replace(suffix, "")
    return CITY_EN.get(s)


def setup():
    v1.setup_style()
    plt.rcParams.update({
        "font.family": "Arial",
        "font.size": 12.0,
        "axes.titlesize": 13.8,
        "axes.labelsize": 12.0,
        "xtick.labelsize": 10.2,
        "ytick.labelsize": 10.2,
        "legend.fontsize": 10.2,
        "figure.dpi": 300,
    })


def panel_label(ax, label):
    ax.text(-0.045, 1.035, label, transform=ax.transAxes, ha="left", va="bottom",
            fontsize=15.8, fontweight="bold", clip_on=False)


def full_box(ax, lw=0.55):
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(lw)
        spine.set_color("#333333")


def project_geom(geom):
    return geom


def patches_for_projected_geom(geom, simplify=0.05):
    patches = []
    g = geom.simplify(simplify, preserve_topology=True)
    if g.geom_type == "Polygon":
        patches.append(v1.MplPolygon(np.asarray(g.exterior.coords), closed=True))
    elif g.geom_type == "MultiPolygon":
        for part in g.geoms:
            if not part.is_empty:
                patches.append(v1.MplPolygon(np.asarray(part.exterior.coords), closed=True))
    return patches


def clean_projected_map(ax, bounds):
    minx, miny, maxx, maxy = bounds
    dx = maxx - minx
    dy = maxy - miny
    ax.set_xlim(minx - dx * 0.015, maxx + dx * 0.015)
    ax.set_ylim(miny - dy * 0.04, maxy + dy * 0.04)
    ax.set_aspect("equal", adjustable="box")
    ax.set_anchor("W")
    ax.set_xticks([])
    ax.set_yticks([])
    full_box(ax, lw=0.45)


def point_label_offsets(n, scale=1.0):
    base = [
        (1.9, 1.2), (-2.0, 1.0), (1.8, -1.2), (-1.8, -1.1), (2.4, 0.35),
        (-2.4, 0.25), (1.2, 1.9), (-1.2, 1.8), (1.1, -1.8), (-1.1, -1.8),
    ]
    return [(x * scale, y * scale) for x, y in base[:n]]


def spread_label_positions(points, offsets, min_dx=2.2, min_dy=0.95, max_iter=8):
    labels = [[x + dx, y + dy] for (x, y), (dx, dy) in zip(points, offsets)]
    for _ in range(max_iter):
        moved = False
        for i in range(len(labels)):
            for j in range(i):
                if abs(labels[i][0] - labels[j][0]) < min_dx and abs(labels[i][1] - labels[j][1]) < min_dy:
                    direction = 1 if labels[i][1] >= labels[j][1] else -1
                    labels[i][1] += direction * min_dy * 0.72
                    labels[i][0] += np.sign(labels[i][0] - points[i][0] or 1) * min_dx * 0.18
                    moved = True
        if not moved:
            break
    return labels


def population_sizes(pop):
    bins = np.array([0, 1e5, 1e6, 1e7, np.inf], dtype=float)
    sizes = np.array([10, 20, 34, 58], dtype=float)
    cls = pd.cut(pd.Series(pop).fillna(0), bins=bins, labels=False, include_lowest=True).fillna(0).astype(int)
    return sizes[cls.to_numpy()]


def plot_line_geom(ax, geom, **kwargs):
    if geom.geom_type == "LineString":
        xs, ys = geom.xy
        ax.plot(xs, ys, **kwargs)
    elif geom.geom_type == "MultiLineString":
        for part in geom.geoms:
            xs, ys = part.xy
            ax.plot(xs, ys, **kwargs)


def add_scs_inset(ax, city_rows):
    inset = ax.inset_axes([0.835, 0.018, 0.135, 0.255])
    inset.set_facecolor("#ffffff")
    for r in city_rows:
        geom = r["geometry"]
        if geom.bounds[0] > 126 or geom.bounds[2] < 104 or geom.bounds[1] > 28 or geom.bounds[3] < 0:
            continue
        pc = PatchCollection(
            patches_for_projected_geom(geom, simplify=0.03),
            facecolor="#f7f7f7",
            edgecolor="#d6d6d6",
            linewidth=0.10,
            zorder=0,
        )
        inset.add_collection(pc)
    for geom in SCS_ISLAND_GEOMS:
        pc = PatchCollection(
            patches_for_projected_geom(geom, simplify=0.01),
            facecolor="#f1f1f1",
            edgecolor="#aaaaaa",
            linewidth=0.14,
            zorder=1,
        )
        inset.add_collection(pc)
    for geom in TAIWAN_GEOMS:
        pc = PatchCollection(
            patches_for_projected_geom(geom, simplify=0.01),
            facecolor="#efefef",
            edgecolor="#aaaaaa",
            linewidth=0.14,
            zorder=1,
        )
        inset.add_collection(pc)
    for geom in NINE_DASH_GEOMS:
        plot_line_geom(inset, geom, color="#3f3f3f", lw=0.62, ls=(0, (4.2, 3.0)), zorder=3)
    inset.set_xlim(105.2, 125.2)
    inset.set_ylim(2.4, 26.9)
    inset.set_aspect("equal")
    inset.set_xticks([])
    inset.set_yticks([])
    for spine in inset.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(0.42)
        spine.set_color("#333333")


def city_choropleth(ax, city_rows, city, value_col, label, cmap_name, subtitle):
    value_map = dict(zip(city["city_id"], city[value_col]))
    patches, vals = [], []
    projected_rows = []
    map_bounds = [np.inf, np.inf, -np.inf, -np.inf]
    for r in city_rows:
        geom_proj = project_geom(r["geometry"])
        projected_rows.append((r, geom_proj))
        b = geom_proj.bounds
        map_bounds[0] = min(map_bounds[0], b[0])
        map_bounds[1] = min(map_bounds[1], b[1])
        map_bounds[2] = max(map_bounds[2], b[2])
        map_bounds[3] = max(map_bounds[3], b[3])
        ps = patches_for_projected_geom(geom_proj, simplify=0.05)
        patches.extend(ps)
        vals.extend([value_map.get(str(r["city_id"]), np.nan)] * len(ps))
    for geom in TAIWAN_GEOMS:
        geom_proj = project_geom(geom)
        b = geom_proj.bounds
        map_bounds[0] = min(map_bounds[0], b[0])
        map_bounds[1] = min(map_bounds[1], b[1])
        map_bounds[2] = max(map_bounds[2], b[2])
        map_bounds[3] = max(map_bounds[3], b[3])
        ps = patches_for_projected_geom(geom_proj, simplify=0.03)
        patches.extend(ps)
        vals.extend([np.nan] * len(ps))
    arr = np.asarray(vals, dtype=float)
    pos = arr[np.isfinite(arr) & (arr > 0)]
    if len(pos) == 0:
        class_bounds = np.array([0, 1, 2, 3, 4], dtype=float)
    else:
        class_bounds = np.nanpercentile(pos, [0, 1, 5, 25, 50, 100])
        for i in range(1, len(class_bounds)):
            if class_bounds[i] <= class_bounds[i - 1]:
                class_bounds[i] = class_bounds[i - 1] + max(pos.max(), 1) * 1e-6
    base = plt.get_cmap(cmap_name)
    cmap = ListedColormap([base(0.12), base(0.30), base(0.48), base(0.68), base(0.90)])
    cmap.set_bad("#eeeeee")
    masked = np.ma.masked_where(~np.isfinite(arr) | (arr <= 0), arr)
    pc = PatchCollection(
        patches,
        cmap=cmap,
        norm=BoundaryNorm(class_bounds, cmap.N, clip=True),
        edgecolor="#b9b9b9",
        linewidth=0.045,
    )
    pc.set_array(masked)
    ax.add_collection(pc)
    for geom in NINE_DASH_GEOMS:
        plot_line_geom(ax, geom, color="#4a4a4a", lw=0.42, ls=(0, (3.2, 2.4)), zorder=4, alpha=0.90)
    clean_projected_map(ax, map_bounds)
    panel_label(ax, label)
    add_scs_inset(ax, city_rows)
    cax = ax.inset_axes([0.255, -0.112, 0.490, 0.035])
    cb = plt.colorbar(pc, cax=cax, orientation="horizontal")
    cb.ax.tick_params(labelsize=8.2, pad=1)
    cb.ax.set_xlabel("RMB", fontsize=9.3, labelpad=1)
    top = city.nlargest(10, value_col).copy().reset_index(drop=True)
    points = [(float(r["lon"]), float(r["lat"])) for _, r in top.iterrows()]
    label_positions = spread_label_positions(
        points,
        point_label_offsets(len(top), scale=1.55),
        min_dx=4.0,
        min_dy=1.65,
        max_iter=24,
    )
    for (idx, r), (tx, ty) in zip(top.iterrows(), label_positions):
        lab = known_city_label(r["city"])
        if lab:
            x, y = float(r["lon"]), float(r["lat"])
            ax.plot(x, y, marker="o", ms=1.6, color="#262626", zorder=5)
            ax.annotate(
                lab,
                xy=(x, y),
                xytext=(tx, ty),
                fontsize=6.0,
                ha="center",
                va="center",
                arrowprops=dict(arrowstyle="-", lw=0.35, color="#333333", shrinkA=0, shrinkB=1.5),
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.70, pad=0.15),
                zorder=6,
                clip_on=False,
            )


def metric_row_sidebar(ax, city, value_col, metric, color):
    d = city[city[value_col] > 0].nlargest(7, value_col).copy()
    total = max(city[value_col].sum(), 1)
    d["share"] = d[value_col] / total * 100
    d["label"] = [city_label(name, cid) for name, cid in zip(d["city"], d["city_id"])]
    y = np.arange(len(d))[::-1]
    ax.barh(y, d["share"], color=color, alpha=0.82, height=0.62)
    ax.set_yticks(y)
    ax.set_yticklabels(d["label"], fontsize=8.7)
    ax.set_xlabel(f"Share of national {metric} (%)", fontsize=9.3)
    ax.grid(axis="x", color="#e6e6e6", lw=0.5)
    ax.tick_params(axis="x", labelsize=8.2)
    ax.tick_params(axis="y", length=0)
    ax.text(0.0, 1.04, "Largest city contributions", transform=ax.transAxes,
            ha="left", va="bottom", fontsize=10.5, fontweight="bold")
    for yi, val in zip(y, d["share"]):
        ax.text(val + max(d["share"].max(), 1) * 0.018, yi, f"{val:.1f}",
                va="center", fontsize=8.1, color="#333333")
    ax.set_xlim(0, d["share"].max() * 1.18 if len(d) else 1)
    full_box(ax, lw=0.45)


def conceptual_framework(ax):
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.text(-0.030, 0.900, "a", transform=ax.transAxes, ha="left", va="bottom",
            fontsize=15.8, fontweight="bold", clip_on=False)
    blue = "#2c7fb8"
    green = "#41ab5d"
    red = "#d73027"
    blue_fill = "#d9ecf7"
    green_fill = "#ddf1df"
    red_fill = "#f6d5d0"
    cols = [
        {
            "head": "PLP",
            "edge": blue,
            "fill": blue_fill,
            "object": "Railway tracks,\nbridges and stations",
            "calc": "Cost to replace\nassets damaged by\nnatural hazards",
            "output": "Direct physical\nasset loss",
        },
        {
            "head": "SLP",
            "edge": green,
            "fill": green_fill,
            "object": "Scheduled passenger\ntrain services",
            "calc": "Services that cannot\nbe carried by the network",
            "output": "Network-mediated\nfunction loss",
        },
        {
            "head": "ILP",
            "edge": red,
            "fill": red_fill,
            "object": "Passenger trips\nusing affected services",
            "calc": "Delay and cancellation\ntime valued in money",
            "output": "Passenger time-cost\nservice loss",
        },
    ]
    gap = 0.035
    w = (1.0 - 2.0 * gap) / 3.0
    x0s = [0.0, w + gap, 2.0 * (w + gap)]
    for i, (x, c) in enumerate(zip(x0s, cols)):
        ax.add_patch(FancyBboxPatch((x, 0.055), w, 0.795, boxstyle="round,pad=0.000,rounding_size=0.020",
                                    facecolor=c["fill"], edgecolor=c["edge"], lw=1.45, alpha=0.96,
                                    clip_on=False))
        ax.text(x + w / 2, 0.742, c["head"], ha="center", va="center",
                fontsize=26.4, fontweight="bold", color=c["edge"])

        rows = [("Focus", c["object"]), ("Measure", c["calc"]), ("Meaning", c["output"])]
        for yy, (title, body) in zip([0.535, 0.355, 0.175], rows):
            ax.add_patch(FancyBboxPatch((x + 0.020, yy - 0.066), w - 0.040, 0.132,
                                        boxstyle="round,pad=0.006,rounding_size=0.010",
                                        facecolor="white", edgecolor="none", alpha=0.55))
            ax.text(x + 0.034, yy, title, ha="left", va="center",
                    fontsize=10.5, color=c["edge"], fontweight="bold")
            ax.text(x + 0.125, yy, body, ha="left", va="center",
                    fontsize=10.2, color="#222222", linespacing=0.98)
        if i < 2:
            ax.add_patch(FancyArrowPatch((x + w + 0.004, 0.455), (x0s[i + 1] - 0.004, 0.455),
                                         arrowstyle="-|>", mutation_scale=20.0, lw=1.35, color="#333333"))
    full_box(ax)


def concentration_panel(ax, city, label="e"):
    rows = []
    for metric, (col, color, _) in METRICS.items():
        total = max(city[col].sum(), 1)
        rows.append({"metric": metric, "Top 10 cities": city.nlargest(10, col)[col].sum() / total * 100,
                     "Top 30 cities": city.nlargest(30, col)[col].sum() / total * 100, "color": color})
    df = pd.DataFrame(rows)
    x = np.arange(len(df))
    width = 0.34
    ax.bar(x - width / 2, df["Top 10 cities"], width=width, color=df["color"], alpha=0.86,
           label="Top 10 cities")
    ax.bar(x + width / 2, df["Top 30 cities"], width=width, color=df["color"], alpha=0.30,
           edgecolor=df["color"], linewidth=0.9, label="Top 30 cities")
    for xi, v in zip(x - width / 2, df["Top 10 cities"]):
        ax.text(xi, v + 0.45, f"{v:.1f}", ha="center", va="bottom", fontsize=8.0)
    for xi, v in zip(x + width / 2, df["Top 30 cities"]):
        ax.text(xi, v + 0.45, f"{v:.1f}", ha="center", va="bottom", fontsize=8.0)
    ax.set_xticks(x)
    ax.set_xticklabels(df["metric"])
    ax.set_ylabel("Share (%)")
    ax.set_ylim(0, max(df["Top 30 cities"].max(), df["Top 10 cities"].max()) * 1.18)
    ax.grid(axis="y", color="#e6e6e6", lw=0.55)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.00, 1.20), fontsize=7.4, ncol=2)
    panel_label(ax, label)
    full_box(ax)


def cluster_contribution_panel(ax, city, label="f"):
    rows = []
    for cluster, g in city.groupby("urban_cluster"):
        if cluster == "其他城市":
            continue
        row = {"cluster": CLUSTER_EN.get(cluster, cluster)}
        for metric, (col, _, _) in METRICS.items():
            row[metric] = g[col].sum() / max(city[col].sum(), 1) * 100
        rows.append(row)
    df = pd.DataFrame(rows).sort_values("ILP", ascending=False)
    mat = df[["PLP", "SLP", "ILP"]].to_numpy()
    im = ax.imshow(mat, cmap="YlGnBu", aspect="auto")
    ax.set_xticks(range(3))
    ax.set_xticklabels(["PLP", "SLP", "ILP"])
    ax.set_yticks(range(len(df)))
    ax.set_yticklabels(df["cluster"], fontsize=7.6)
    for tick in ax.get_yticklabels():
        tick.set_rotation(10)
        tick.set_ha("right")
        tick.set_va("center")
        tick.set_rotation_mode("anchor")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat[i, j]:.1f}", ha="center", va="center", fontsize=8.7,
                    color="white" if mat[i, j] > np.nanmax(mat) * 0.55 else "#222222")
    ax.set_xlabel("Contribution to national loss (%)", fontsize=9.8)
    ax.tick_params(axis="x", labelsize=9.0)
    cb = plt.colorbar(im, ax=ax, fraction=0.030, pad=0.012)
    cb.ax.tick_params(labelsize=8.2)
    panel_label(ax, label)
    full_box(ax)


def relation_label_position(label, lab, fallback_index):
    fallback = [
        (0.28, 0.84), (0.40, 0.72), (0.52, 0.88), (0.64, 0.72), (0.76, 0.88),
        (0.88, 0.72), (0.32, 0.56), (0.50, 0.58), (0.70, 0.58), (0.90, 0.56),
    ]
    if label == "g":
        positions = {
            "Chuzhou": (0.31, 0.88),
            "Sanmenxia": (0.22, 0.72),
            "Ji'an": (0.43, 0.84),
            "Langfang": (0.53, 0.74),
            "Changchun": (0.66, 0.88),
            "Baoding": (0.56, 0.60),
            "Harbin": (0.36, 0.50),
            "Chengdu": (0.85, 0.60),
            "Nanning": (0.86, 0.86),
            "Chongqing": (0.94, 0.74),
        }
    else:
        positions = {
            "Qinhuangdao": (0.27, 0.84),
            "Wuhan": (0.37, 0.94),
            "Huludao": (0.31, 0.68),
            "Zhengzhou": (0.43, 0.72),
            "Fuzhou": (0.58, 0.94),
            "Hangzhou": (0.73, 0.94),
            "Zhangzhou": (0.65, 0.70),
            "Tianjin": (0.84, 0.66),
            "Harbin": (0.94, 0.84),
            "Chongqing": (0.92, 0.72),
        }
    return positions.get(lab, fallback[fallback_index % len(fallback)])


def relation_panel(ax, city, xcol, ycol, label, color, xlabel, ylabel, size_legend=False):
    d = city[(city[xcol] > 0) & (city[ycol] > 0)].copy()
    x = np.log10(d[xcol].to_numpy(float))
    y = np.log10(d[ycol].to_numpy(float))
    sizes = population_sizes(d["population_2025"].to_numpy(float)) if "population_2025" in d else np.full(len(d), 16.0)
    ax.scatter(x, y, s=sizes, color=color, alpha=0.52, edgecolor="white", lw=0.25)
    slope, intercept, r, p, _ = stats.linregress(x, y)
    xx = np.linspace(np.nanmin(x), np.nanmax(x), 120)
    ax.plot(xx, intercept + slope * xx, color="#222222", lw=1.2)
    ax.margins(x=0.10, y=0.16)
    top = d.nlargest(10, ycol).copy().reset_index(drop=True)
    for fallback_index, (_, row) in enumerate(top.iterrows()):
        lab = known_city_label(row["city"])
        if lab:
            tx, ty = relation_label_position(label, lab, fallback_index)
            px, py = np.log10(row[xcol]), np.log10(row[ycol])
            ax.annotate(
                lab,
                xy=(px, py),
                xycoords="data",
                xytext=(tx, ty),
                textcoords="axes fraction",
                fontsize=5.8,
                ha="center",
                va="center",
                arrowprops=dict(arrowstyle="-", lw=0.35, color="#333333", shrinkA=1.0, shrinkB=1.5),
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.76, pad=0.10),
                zorder=5,
                clip_on=False,
            )
    ax.text(0.04, 0.91, f"R = {r:.2f}\np {'< 0.01' if p < 0.01 else '= ' + format(p, '.2f')}",
            transform=ax.transAxes, fontsize=12.3, va="top")
    if size_legend:
        handles = [
            plt.Line2D([0], [0], marker="o", color="none", markerfacecolor="#9e9e9e",
                       markeredgecolor="white", markersize=np.sqrt(s), label=lab, alpha=0.72)
            for s, lab in zip([10, 20, 34, 58], [r"$<10^5$", r"$10^5$-$10^6$", r"$10^6$-$10^7$", r"$>10^7$"])
        ]
        ax.legend(handles=handles, title="Population", frameon=False, loc="lower right",
                  fontsize=8.7, title_fontsize=9.3, handletextpad=0.5, borderpad=0.2)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(color="#e6e6e6", lw=0.55)
    panel_label(ax, label)
    full_box(ax)


def make_figure():
    setup()
    city_rows, _, _ = v1.load_city_geometries()
    city = pd.read_csv(SRC / "nature_cities_city_metrics.csv", dtype={"city_id": str})
    pop_path = FIG1_OUT / "city_population_2025_ssp2_rcp45.csv"
    if pop_path.exists():
        pop = pd.read_csv(pop_path, dtype={"city_id": str})
        city = city.merge(pop[["city_id", "population_2025"]], on="city_id", how="left")

    fig = plt.figure(figsize=(11.2, 13.6), dpi=300)
    conceptual_framework(fig.add_axes([0.055, 0.805, 0.890, 0.160]))

    # Four-row layout: mechanism, PLP/SLP maps, ILP plus summaries, and
    # pairwise relationships. Map frame width is matched to panel g.
    left_x, left_w, map_h = 0.055, 0.415, 0.201
    right_x, right_w = 0.560, 0.385
    city_choropleth(fig.add_axes([left_x, 0.592, left_w, map_h]), city_rows, city, "plp_yuan", "b", "Blues", "City-level PLP")
    city_choropleth(fig.add_axes([right_x, 0.592, right_w, map_h]), city_rows, city, "slp_yuan", "c", "Greens", "City-level SLP")
    city_choropleth(fig.add_axes([left_x, 0.342, left_w, map_h]), city_rows, city, "ilp_yuan", "d", "OrRd", "City-level ILP")

    concentration_panel(fig.add_axes([right_x, 0.455, right_w, 0.080]), city, label="e")
    cluster_contribution_panel(fig.add_axes([right_x, 0.342, right_w, 0.080]), city, label="f")
    relation_panel(fig.add_axes([left_x, 0.135, left_w, 0.150]), city, "plp_yuan", "slp_yuan", "g", "#41ab5d", "log10 PLP (RMB)", "log10 SLP (RMB)", size_legend=True)
    relation_panel(fig.add_axes([right_x, 0.135, right_w, 0.150]), city, "slp_yuan", "ilp_yuan", "h", "#d73027", "log10 SLP (RMB)", "log10 ILP (RMB)", size_legend=True)

    fig.savefig(OUT / "fig2_v3_plp_slp_ilp_framework_and_relationships.png", dpi=300)
    fig.savefig(OUT / "fig2_v3_plp_slp_ilp_framework_and_relationships.pdf")
    with zipfile.ZipFile(OUT / "fig2_v3_outputs.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in OUT.glob("fig2_v3_plp_slp_ilp_framework_and_relationships.*"):
            z.write(p, arcname=p.name)
    plt.close(fig)
    print(OUT / "fig2_v3_plp_slp_ilp_framework_and_relationships.png")


if __name__ == "__main__":
    make_figure()
