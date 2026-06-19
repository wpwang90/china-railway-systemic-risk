from pathlib import Path
import math

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, Rectangle
import networkx as nx
import numpy as np
import pandas as pd


BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
OUT = BASE / "outputs" / "plp_slp_ilp_county"

COLORS = {
    "rerouted": "#2c7fb8",
    "topological_disconnection": "#7b3294",
    "operational_time_constraint": "#fdae61",
    "residual_capacity_constraint": "#d7191c",
    "other_feasibility_constraint": "#999999",
}

LABELS = {
    "rerouted": "Rerouted\n(delay only)",
    "topological_disconnection": "Topological\ndisconnection",
    "operational_time_constraint": "Operational\ntime constraint",
    "residual_capacity_constraint": "Residual\ncapacity constraint",
    "other_feasibility_constraint": "Other\nconstraint",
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
    plt.rcParams["font.size"] = 9


def annotate_panel(ax, letter):
    ax.text(-0.08, 1.06, letter, transform=ax.transAxes, fontsize=13, fontweight="bold", va="top")


def operational_diagnostic_figure():
    audit = pd.read_csv(OUT / "service_flow_leg_rerouting_audit.csv")
    scenarios = pd.read_csv(OUT / "service_flow_county_scenarios.csv")
    metrics = pd.read_csv(OUT / "county_plp_slp_ilp_metrics.csv", usecols=["county_id", "county", "province", "slp", "ilp"])

    order = [
        "rerouted",
        "topological_disconnection",
        "operational_time_constraint",
        "residual_capacity_constraint",
        "other_feasibility_constraint",
    ]
    audit["failure_mechanism"] = pd.Categorical(audit["failure_mechanism"], categories=order, ordered=True)

    fig, axes = plt.subplots(2, 2, figsize=(12.5, 9.0), constrained_layout=True)

    # A. Count and passenger-km shares by mechanism.
    ax = axes[0, 0]
    count_share = audit["failure_mechanism"].value_counts(normalize=True).reindex(order).fillna(0) * 100
    pkm_share = audit.groupby("failure_mechanism", observed=False)["slp_passenger_km_loss"].sum().reindex(order).fillna(0)
    pkm_share = pkm_share / pkm_share.sum() * 100
    x = np.arange(len(order))
    width = 0.38
    ax.bar(x - width / 2, count_share.values, width, color=[COLORS[o] for o in order], alpha=0.85, label="Affected legs")
    ax.bar(x + width / 2, pkm_share.values, width, color=[COLORS[o] for o in order], alpha=0.42, hatch="//", label="SLP passenger-km")
    ax.set_xticks(x)
    ax.set_xticklabels([LABELS[o] for o in order], rotation=18, ha="right")
    ax.set_ylabel("Share (%)")
    ax.set_title("Outcome mechanisms: count vs service-loss share", fontweight="bold")
    ax.legend(frameon=False, loc="upper left")
    ax.grid(axis="y", color="#dddddd", linewidth=0.6)
    for i, v in enumerate(pkm_share.values):
        if v > 0.5:
            ax.text(i + width / 2, v + 1, f"{v:.1f}%", ha="center", va="bottom", fontsize=8)
    annotate_panel(ax, "a")

    # B. Feasibility funnel.
    ax = axes[0, 1]
    funnel_labels = [
        "Affected\nlegs",
        "Connected\ncandidate path",
        "Time-feasible\npath",
        "Capacity-feasible\npath",
        "Rerouted",
    ]
    funnel_values = [
        len(audit),
        int((audit["candidate_path_count"] > 0).sum()),
        int((audit["time_feasible_path_count"] > 0).sum()),
        int((audit["capacity_feasible_path_count"] > 0).sum()),
        int((audit["status"] == "rerouted").sum()),
    ]
    y = np.arange(len(funnel_labels))
    ax.barh(y, funnel_values, color=["#bdbdbd", "#9ecae1", "#fed98e", "#fb6a4a", "#2c7fb8"])
    ax.set_yticks(y)
    ax.set_yticklabels(funnel_labels)
    ax.invert_yaxis()
    ax.set_xlabel("Train legs")
    ax.set_title("Rerouting feasibility funnel", fontweight="bold")
    ax.grid(axis="x", color="#dddddd", linewidth=0.6)
    for yi, v in zip(y, funnel_values):
        ax.text(v + max(funnel_values) * 0.01, yi, f"{v:,}", va="center", fontsize=8)
    annotate_panel(ax, "b")

    # C. County-level mechanisms for top SLP counties.
    ax = axes[1, 0]
    sc = scenarios.merge(metrics, on="county_id", how="left", suffixes=("", "_metric"))
    top = sc.sort_values("slp", ascending=False).head(15).copy()
    top["label"] = top["county"].fillna(top["county_id"].astype(str)) + " (" + top["province"].fillna("") + ")"
    mech_cols = [
        ("topological_cancelled_leg_count", "topological_disconnection"),
        ("time_constraint_cancelled_leg_count", "operational_time_constraint"),
        ("capacity_constraint_cancelled_leg_count", "residual_capacity_constraint"),
        ("rerouted_leg_count", "rerouted"),
    ]
    left = np.zeros(len(top))
    for col, mech in mech_cols:
        vals = top[col].to_numpy(dtype=float)
        ax.barh(np.arange(len(top)), vals, left=left, color=COLORS[mech], label=LABELS[mech].replace("\n", " "))
        left += vals
    ax.set_yticks(np.arange(len(top)))
    ax.set_yticklabels(top["label"], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Affected train legs")
    ax.set_title("Top SLP counties: operational mechanisms", fontweight="bold")
    ax.legend(frameon=False, fontsize=7, ncol=2, loc="lower right")
    ax.grid(axis="x", color="#dddddd", linewidth=0.6)
    annotate_panel(ax, "c")

    # D. Time vs capacity constraints across county scenarios.
    ax = axes[1, 1]
    valid = sc[sc["cancelled_leg_count"] > 0].copy()
    valid["topological_share"] = valid["topological_cancelled_leg_count"] / valid["cancelled_leg_count"] * 100
    valid["time_share"] = valid["time_constraint_cancelled_leg_count"] / valid["cancelled_leg_count"] * 100
    valid["capacity_share"] = valid["capacity_constraint_cancelled_leg_count"] / valid["cancelled_leg_count"] * 100
    sizes = valid["topological_share"].clip(lower=0) * 5 + 18
    scatter = ax.scatter(
        valid["time_share"],
        valid["capacity_share"],
        s=sizes,
        c=valid["slp_yuan"],
        cmap="viridis",
        alpha=0.55,
        edgecolor="white",
        linewidth=0.3,
    )
    ax.set_xlim(-2, 102)
    ax.set_ylim(-2, 102)
    ax.set_xlabel("Cancelled legs due to time constraint (%)")
    ax.set_ylabel("Cancelled legs due to capacity constraint (%)")
    ax.set_title("County-level operational constraint mix", fontweight="bold")
    ax.grid(color="#dddddd", linewidth=0.6)
    cbar = fig.colorbar(scatter, ax=ax, fraction=0.046, pad=0.02)
    cbar.ax.set_ylabel("SLP (yuan)", fontsize=8)
    for size, label in [(18, "0% topology"), (18 + 25 * 5, "25% topology")]:
        ax.scatter([], [], s=size, color="#999999", alpha=0.45, edgecolor="white", label=label)
    ax.legend(frameon=False, fontsize=7, loc="upper right")
    annotate_panel(ax, "d")

    png = OUT / "slp_ilp_operational_diagnostic_figure.png"
    pdf = OUT / "slp_ilp_operational_diagnostic_figure.pdf"
    fig.savefig(png, dpi=300)
    fig.savefig(pdf)
    plt.close(fig)
    return png, pdf


def flowchart_figure():
    fig, ax = plt.subplots(figsize=(8.5, 10.0))
    ax.set_axis_off()
    box_lookup = {}

    def add_box(key, text, x, y, w=0.46, h=0.065, color="#edf8fb"):
        rect = Rectangle((x - w / 2, y - h / 2), w, h, facecolor=color, edgecolor="#555555", linewidth=1.0)
        ax.add_patch(rect)
        ax.text(x, y, text, ha="center", va="center", fontsize=9)
        box_lookup[key] = (x, y, w, h)

    add_box("scenario", "County failure scenario", 0.5, 0.88)
    add_box("remove", "Remove failed station-to-station legs", 0.5, 0.78)
    add_box("capacity", "Initialize residual capacity\nR_e = (phi - 1) * L_e", 0.5, 0.68)
    add_box("leg", "Affected train leg t", 0.5, 0.58, color="#ffffcc")
    add_box("connect", "Connected candidate path?", 0.5, 0.48, color="#fff7bc")
    add_box("time", "Within time threshold?", 0.5, 0.38, color="#fff7bc")
    add_box("residual", "Residual capacity sufficient?", 0.5, 0.28, color="#fff7bc")
    add_box("reroute", "Reroute and update residual capacity", 0.5, 0.16, color="#deebf7")
    add_box("aggregate", "Aggregate SLP and ILP", 0.5, 0.05, color="#e5f5e0")
    add_box("topocancel", "Cancel:\ntopological disconnection", 0.17, 0.43, w=0.30, color="#f1eef6")
    add_box("timecancel", "Cancel:\noperational time constraint", 0.83, 0.34, w=0.30, color="#fee0d2")
    add_box("capcancel", "Cancel:\nresidual capacity constraint", 0.83, 0.23, w=0.30, color="#fdd0a2")

    def arrow_xy(start, end, label=None, rad=0.0):
        arr = FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=12, color="#444444", linewidth=1.0, connectionstyle=f"arc3,rad={rad}")
        ax.add_patch(arr)
        if label:
            ax.text((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + 0.01, label, fontsize=8, ha="center", color="#333333")

    def down(a, b, label=None):
        x1, y1, _, h1 = box_lookup[a]
        x2, y2, _, h2 = box_lookup[b]
        arrow_xy((x1, y1 - h1 / 2), (x2, y2 + h2 / 2), label)

    for a, b in [("scenario", "remove"), ("remove", "capacity"), ("capacity", "leg"), ("leg", "connect")]:
        down(a, b)
    down("connect", "time", "yes")
    down("time", "residual", "yes")
    down("residual", "reroute", "yes")
    down("reroute", "aggregate")

    # Clean side branches for failure states.
    x, y, w, _ = box_lookup["connect"]
    xt, yt, wt, _ = box_lookup["topocancel"]
    arrow_xy((x - w / 2, y), (xt + wt / 2, yt), "no")
    x, y, w, _ = box_lookup["time"]
    xt, yt, wt, _ = box_lookup["timecancel"]
    arrow_xy((x + w / 2, y), (xt - wt / 2, yt), "no")
    x, y, w, _ = box_lookup["residual"]
    xt, yt, wt, _ = box_lookup["capcancel"]
    arrow_xy((x + w / 2, y), (xt - wt / 2, yt), "no")

    ax.text(0.02, 0.99, "SLP/ILP service-flow algorithm", fontsize=14, fontweight="bold", ha="left", va="top")
    ax.text(0.02, 0.965, "Largest connected component is not used as an operational failure rule.", fontsize=9, ha="left", va="top")
    ax.text(0.5, 0.105, "All rerouted and cancelled legs contribute to the final SLP/ILP aggregation.", fontsize=8, ha="center", color="#333333")
    png = OUT / "slp_ilp_operational_flowchart.png"
    pdf = OUT / "slp_ilp_operational_flowchart.pdf"
    fig.savefig(png, dpi=300, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    return png, pdf


def toy_network_figure():
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.2), constrained_layout=True)
    pos = {"A": (0, 0), "B": (1, 0), "C": (2, 0), "D": (3, 0), "E": (1.5, -1)}
    edges = [("A", "B"), ("B", "C"), ("C", "D"), ("A", "E"), ("E", "C")]
    titles = [
        "Direct county failure",
        "Feasible rerouting",
        "Connected but capacity constrained",
    ]
    notes = [
        "Failed edge B-C removes the original A-B-C-D service path.",
        "Alternative A-E-C-D is accepted if time and residual capacity are feasible.",
        "If A-E or E-C has insufficient residual capacity, service is cancelled.",
    ]
    for ax, title, note in zip(axes, titles, notes):
        ax.set_axis_off()
        nx.draw_networkx_nodes(nx.Graph(edges), pos, ax=ax, node_color="#ffffff", edgecolors="#333333", node_size=850)
        nx.draw_networkx_labels(nx.Graph(edges), pos, ax=ax, font_weight="bold")
        normal_edges = [e for e in edges if e != ("B", "C")]
        nx.draw_networkx_edges(nx.Graph(normal_edges), pos, ax=ax, edgelist=normal_edges, width=2.2, edge_color="#999999")
        nx.draw_networkx_edges(nx.Graph(edges), pos, ax=ax, edgelist=[("B", "C")], width=3.0, edge_color="#d7191c", style="dashed")
        if title == "Feasible rerouting":
            nx.draw_networkx_edges(nx.Graph(edges), pos, ax=ax, edgelist=[("A", "E"), ("E", "C"), ("C", "D")], width=4.0, edge_color="#2c7fb8")
            ax.text(1.5, -1.35, "delay = alternative time - original time", ha="center", fontsize=8)
        if title == "Connected but capacity constrained":
            nx.draw_networkx_edges(nx.Graph(edges), pos, ax=ax, edgelist=[("A", "E"), ("E", "C")], width=4.0, edge_color="#fdae61")
            ax.text(1.5, -1.35, "candidate path exists, but R_e < P_t", ha="center", fontsize=8)
        ax.set_title(title, fontweight="bold")
        ax.text(1.5, 0.55, note, ha="center", va="center", fontsize=8, wrap=True)
        ax.set_xlim(-0.4, 3.4)
        ax.set_ylim(-1.55, 0.85)

    fig.text(0.015, 0.98, "Toy-network illustration of direct failure, rerouting and capacity-driven cancellation", fontsize=13, fontweight="bold", va="top")
    fig.text(0.015, 0.035, "Example metrics: SLP uses I = delay/original time for rerouting and I = 1 for cancellation; ILP uses passenger generalized time cost.", fontsize=9)
    png = OUT / "slp_ilp_toy_network_example.png"
    pdf = OUT / "slp_ilp_toy_network_example.pdf"
    fig.savefig(png, dpi=300)
    fig.savefig(pdf)
    plt.close(fig)
    return png, pdf


def main():
    setup_font()
    outputs = []
    outputs.extend(operational_diagnostic_figure())
    outputs.extend(flowchart_figure())
    outputs.extend(toy_network_figure())
    for p in outputs:
        print(p)


if __name__ == "__main__":
    main()
