from pathlib import Path
import importlib.util
import zipfile

import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd
from scipy import stats
from matplotlib.ticker import LogFormatterMathtext, LogLocator, NullFormatter


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
SRC = BASE / "outputs" / "nature_cities_city_figures"
V2 = BASE / "outputs" / "nature_cities_city_figures_v2"
OUT = BASE / "outputs" / "nature_cities_results_report"
OUT.mkdir(parents=True, exist_ok=True)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v1 = load_module("nature_city_v1", BASE / "work" / "generate_nature_cities_main_figures.py")

HAZARDS = ["River flooding", "Coastal flooding", "Landslides"]
HAZARD_COLORS = {"River flooding": "#2b8cbe", "Coastal flooding": "#8c6bb1", "Landslides": "#31a354"}
METRIC_COLORS = {"PLP": "#2c7fb8", "SLP": "#41ab5d", "ILP": "#d95f0e"}
REGION_COLORS = {
    "North China": "#77c8c2", "Northeast": "#9d95c9", "East China": "#6fa8dc",
    "Central China": "#e97873", "South China": "#f3ae5f", "Southwest": "#9cc96b",
    "Northwest": "#e7a6c8", "Other": "#cfcfcf",
}


def setup():
    v1.setup_style()
    plt.rcParams.update({
        "font.size": 7.5,
        "axes.titlesize": 8.8,
        "axes.labelsize": 7.5,
        "xtick.labelsize": 6.5,
        "ytick.labelsize": 6.5,
        "legend.fontsize": 6.5,
    })


def patches_for_rows(city_rows, value_map=None):
    patches, vals = [], []
    for r in city_rows:
        ps = v1.patches_for_geom(r["geometry"], simplify=0.04)
        patches.extend(ps)
        if value_map is not None:
            vals.extend([value_map.get(str(r["city_id"]), np.nan)] * len(ps))
    return patches, vals


def clean_map(ax):
    ax.set_xlim(73, 135.5)
    ax.set_ylim(18, 54.8)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def draw_gdp_map(ax, city_rows, city):
    vals = dict(zip(city["city_id"], city["gdp_ssp245_2081_2100_usd2005yr"]))
    patches, arr = patches_for_rows(city_rows, vals)
    arr = np.asarray(arr, dtype=float)
    pos = arr[np.isfinite(arr) & (arr > 0)]
    bounds = np.nanpercentile(pos, [0, 20, 40, 60, 80, 100])
    for i in range(1, len(bounds)):
        if bounds[i] <= bounds[i - 1]:
            bounds[i] = bounds[i - 1] + max(pos.max(), 1) * 1e-6
    cm = plt.get_cmap("YlGnBu")
    disc = ListedColormap([cm(0.18), cm(0.34), cm(0.50), cm(0.68), cm(0.86)])
    disc.set_bad("#eeeeee")
    pc = PatchCollection(patches, cmap=disc, norm=BoundaryNorm(bounds, disc.N, clip=True), edgecolor="#b3b3b3", linewidth=0.08)
    pc.set_array(np.ma.masked_where(arr <= 0, arr))
    ax.add_collection(pc)
    clean_map(ax)
    ax.set_title("a  Late-century city GDP under SSP245", loc="left", fontweight="bold")
    cb = plt.colorbar(pc, ax=ax, fraction=0.026, pad=0.01)
    cb.ax.tick_params(labelsize=5.5)
    cb.ax.set_ylabel("GDP", fontsize=6, labelpad=1)


def admin_validation(ax, city_rows):
    type_counts = pd.Series([r["type"] for r in city_rows]).value_counts()
    order = ["地级市", "副省级市", "直辖市", "自治州", "地区", "盟", "特别行政区", "省直辖县"]
    type_counts = type_counts.reindex([x for x in order if x in type_counts.index])
    y = np.arange(len(type_counts))
    ax.barh(y, type_counts.values, color="#969696")
    ax.set_yticks(y)
    ax.set_yticklabels(type_counts.index)
    ax.invert_yaxis()
    ax.set_xlabel("administrative units")
    ax.set_title("b  City-boundary composition", loc="left", fontweight="bold")
    ax.grid(axis="x", color="#e6e6e6", lw=0.55)
    ax.text(0.98, 0.04, "367 city-level or equivalent units\n2853 counties mapped; 0 unmapped", transform=ax.transAxes,
            ha="right", va="bottom", fontsize=6.5, bbox=dict(facecolor="white", edgecolor="#bbbbbb", pad=2.5))


def exposure_violin(ax, city, hazard_city):
    d = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    positions, values, colors = [], [], []
    xlabels = []
    pos = 0
    for h in HAZARDS:
        merged = city[["city_id", "gdp_ssp245_2081_2100_usd2005yr"]].merge(
            d[d["hazard"] == h][["city_id", "damage_rate"]], on="city_id", how="left").fillna(0)
        for exposed, color in [(False, "#f4a582"), (True, HAZARD_COLORS[h])]:
            vals = np.log10(merged.loc[(merged["damage_rate"] > 0) == exposed, "gdp_ssp245_2081_2100_usd2005yr"].clip(lower=1))
            values.append(vals)
            positions.append(pos)
            colors.append(color)
            pos += 1
        xlabels.append(h.replace(" flooding", ""))
        pos += 0.8
    parts = ax.violinplot(values, positions=positions, widths=0.72, showextrema=False)
    for body, color in zip(parts["bodies"], colors):
        body.set_facecolor(color)
        body.set_edgecolor("#333333")
        body.set_alpha(0.75)
        body.set_linewidth(0.45)
    ax.boxplot(values, positions=positions, widths=0.18, showfliers=False, patch_artist=True,
               boxprops=dict(facecolor="white", color="#666", lw=0.5), medianprops=dict(color="#111", lw=0.65))
    centers = [(positions[i * 2] + positions[i * 2 + 1]) / 2 for i in range(3)]
    ax.set_xticks(centers)
    ax.set_xticklabels(["River", "Coastal", "Landslides"])
    ax.set_ylabel("log10 GDP")
    ax.set_title("c  GDP distribution by exposure", loc="left", fontweight="bold")
    ax.grid(axis="y", color="#e6e6e6", lw=0.55)
    ax.legend(
        handles=[
            plt.Line2D([0], [0], marker="s", color="none", markerfacecolor="#f4a582", label="Unexposed", markersize=6),
            plt.Line2D([0], [0], marker="s", color="none", markerfacecolor="#5ab4ac", label="Exposed", markersize=6),
        ],
        frameon=False, loc="upper left",
    )


def exposure_heatmap(ax, city, hazard_city):
    d = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    rows = []
    for h in HAZARDS:
        merged = city[["city_id", "city_tier"]].merge(d[d["hazard"] == h][["city_id", "damage_rate"]], on="city_id", how="left").fillna(0)
        for tier, g in merged.groupby("city_tier", observed=False):
            rows.append({"hazard": h, "tier": str(tier), "exposure_share": (g["damage_rate"] > 0).mean() * 100})
    tab = pd.DataFrame(rows).pivot(index="hazard", columns="tier", values="exposure_share").loc[HAZARDS]
    im = ax.imshow(tab.values, cmap="YlOrRd", vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(tab.shape[1])); ax.set_xticklabels(tab.columns)
    ax.set_yticks(range(tab.shape[0])); ax.set_yticklabels(["River", "Coastal", "Landslides"])
    for i in range(tab.shape[0]):
        for j in range(tab.shape[1]):
            ax.text(j, i, f"{tab.values[i,j]:.0f}", ha="center", va="center", fontsize=6.4)
    ax.set_title("d  Exposure share by GDP tier (%)", loc="left", fontweight="bold")
    cb = plt.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.ax.tick_params(labelsize=5.5)
    return tab


def gdp_ilp_scatter(ax, city, hazard_city, hazard):
    sub = hazard_city[(hazard_city["ssp_file"] == "ssp245") & (hazard_city["hazard"] == hazard)]
    merged = city[["city_id", "city", "gdp_ssp245_2081_2100_usd2005yr", "region"]].merge(sub[["city_id", "ilp_yuan"]], on="city_id", how="left").fillna(0)
    x = merged["gdp_ssp245_2081_2100_usd2005yr"].to_numpy(float)
    y = merged["ilp_yuan"].to_numpy(float) / 1e9
    mask = (x > 0) & (y > 1e-9)
    ax.scatter(x[mask], y[mask], s=16, c=HAZARD_COLORS[hazard], alpha=0.62, edgecolor="white", lw=0.2)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.xaxis.set_major_locator(LogLocator(base=10, numticks=4))
    ax.yaxis.set_major_locator(LogLocator(base=10, numticks=5))
    ax.xaxis.set_major_formatter(LogFormatterMathtext())
    ax.yaxis.set_major_formatter(LogFormatterMathtext())
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())
    if mask.sum() > 4:
        lx, ly = np.log10(x[mask]), np.log10(y[mask])
        slope, intercept, r, p, _ = stats.linregress(lx, ly)
        xx = np.linspace(lx.min(), lx.max(), 120)
        ax.plot(10**xx, 10**(intercept + slope * xx), color="#225ea8", lw=1.1)
        txt = f"R={r:.2f}, p<0.01" if p < 0.01 else f"R={r:.2f}, p={p:.2f}"
        ax.text(0.05, 0.08, txt, transform=ax.transAxes, fontsize=7)
    ax.set_xlabel("GDP (US$2005/yr)")
    ax.set_ylabel("ILP (billion RMB)")
    ax.set_title(hazard.replace(" flooding", ""), loc="left", fontweight="bold")
    ax.grid(color="#e6e6e6", lw=0.55)


def tier_loss_bars(ax, city, hazard_city):
    d = hazard_city[hazard_city["ssp_file"] == "ssp245"].copy()
    merged = d.merge(city[["city_id", "city_tier"]], on="city_id", how="left")
    rows = []
    for tier, g in merged.groupby("city_tier", observed=False):
        rows.append({
            "tier": str(tier),
            "PLP": g["plp_yuan"].sum(),
            "SLP": g["slp_yuan"].sum(),
            "ILP": g["ilp_yuan"].sum(),
        })
    tab = pd.DataFrame(rows).set_index("tier")
    share = tab.div(tab.sum(axis=0), axis=1) * 100
    bottom = np.zeros(3)
    colors = ["#fdd0a2", "#fdae6b", "#fd8d3c", "#e6550d", "#a63603"]
    x = np.arange(3)
    for i, tier in enumerate(share.index):
        vals = share.loc[tier, ["PLP", "SLP", "ILP"]].to_numpy()
        ax.bar(x, vals, bottom=bottom, color=colors[i], label=tier, width=0.65)
        bottom += vals
    ax.set_xticks(x); ax.set_xticklabels(["PLP", "SLP", "ILP"])
    ax.set_ylabel("share of national loss (%)")
    ax.set_title("h  Loss contributions by GDP tier", loc="left", fontweight="bold")
    ax.legend(frameon=False, ncol=3, fontsize=5.8, loc="upper center")
    ax.grid(axis="y", color="#e6e6e6", lw=0.55)
    return share


def mismatch_bars(ax, city):
    def short_name(name):
        for suffix in ["特别行政区", "自治州", "地区", "市", "县"]:
            name = str(name).replace(suffix, "")
        return name[:8]
    top = city.nlargest(12, "mismatch_ilp_vs_plp").sort_values("mismatch_ilp_vs_plp")
    ax.barh(top["city"].map(short_name), top["mismatch_ilp_vs_plp"], color="#d95f0e")
    ax.set_xlabel("standardized ILP - standardized PLP")
    ax.set_title("i  Cities with service loss exceeding local asset exposure", loc="left", fontweight="bold")
    ax.grid(axis="x", color="#e6e6e6", lw=0.55)


def make_fig4():
    setup()
    city_rows, _, _ = v1.load_city_geometries()
    city = pd.read_csv(SRC / "nature_cities_city_metrics.csv", dtype={"city_id": str})
    hazard_city = pd.read_csv(SRC / "nature_cities_city_hazard_losses.csv", dtype={"city_id": str})
    fig = plt.figure(figsize=(13.4, 8.8), dpi=300)
    gs = fig.add_gridspec(3, 4, width_ratios=[1.32, 1.0, 1.0, 1.08], height_ratios=[1.1, 1.0, 1.05], hspace=0.46, wspace=0.42)
    draw_gdp_map(fig.add_subplot(gs[:, 0]), city_rows, city)
    admin_validation(fig.add_subplot(gs[0, 1]), city_rows)
    exposure_violin(fig.add_subplot(gs[0, 2]), city, hazard_city)
    exposure_heatmap(fig.add_subplot(gs[0, 3]), city, hazard_city)
    for j, hazard in enumerate(HAZARDS):
        gdp_ilp_scatter(fig.add_subplot(gs[1, j + 1]), city, hazard_city, hazard)
    tier_loss_bars(fig.add_subplot(gs[2, 1]), city, hazard_city)
    ax = fig.add_subplot(gs[2, 2:])
    mismatch_bars(ax, city)
    fig.savefig(OUT / "fig4_v3_city_socioeconomic_exposure_and_service_loss.png", dpi=300)
    fig.savefig(OUT / "fig4_v3_city_socioeconomic_exposure_and_service_loss.pdf")
    plt.close(fig)
    return OUT / "fig4_v3_city_socioeconomic_exposure_and_service_loss.png"


def write_city_validation():
    city_rows, _, _ = v1.load_city_geometries()
    df = pd.DataFrame([{k: r[k] for k in ["city_id", "city", "province", "type", "region", "urban_cluster", "lon", "lat"]} for r in city_rows])
    cross = pd.read_csv(SRC / "county_to_city_crosswalk.csv", dtype={"county_id": str, "city_id": str})
    summary = pd.DataFrame({
        "item": [
            "city_boundary_units",
            "prefecture_cities",
            "subprovincial_cities",
            "municipalities",
            "autonomous_prefectures",
            "prefectures",
            "leagues",
            "special_administrative_regions",
            "province_administered_county_level_units",
            "county_units_mapped",
            "unmapped_county_units",
            "city_units_without_county_mapping",
        ],
        "value": [
            len(df),
            int((df["type"] == "地级市").sum()),
            int((df["type"] == "副省级市").sum()),
            int((df["type"] == "直辖市").sum()),
            int((df["type"] == "自治州").sum()),
            int((df["type"] == "地区").sum()),
            int((df["type"] == "盟").sum()),
            int((df["type"] == "特别行政区").sum()),
            int((df["type"] == "省直辖县").sum()),
            len(cross),
            int(cross["city_id"].isna().sum()),
            int(len(set(df["city_id"].astype(str)) - set(cross["city_id"].astype(str)))),
        ],
    })
    df.to_csv(OUT / "city_boundary_validation_units.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(OUT / "city_boundary_validation_summary.csv", index=False, encoding="utf-8-sig")
    return summary


if __name__ == "__main__":
    fig = make_fig4()
    write_city_validation()
    with zipfile.ZipFile(OUT / "fig4_v3_and_city_validation.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in [
            OUT / "fig4_v3_city_socioeconomic_exposure_and_service_loss.png",
            OUT / "fig4_v3_city_socioeconomic_exposure_and_service_loss.pdf",
            OUT / "city_boundary_validation_units.csv",
            OUT / "city_boundary_validation_summary.csv",
        ]:
            z.write(p, arcname=p.name)
    print(fig)
