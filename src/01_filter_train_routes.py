from pathlib import Path
import csv
import json
import re
import zipfile

import pandas as pd

OUT = Path("outputs/integrated_train_routes")
STOPS = OUT / "train_route_stops_1108_with_coordinates.csv"
EDGES = OUT / "train_route_edges_1108_with_coordinates.csv"


def train_type(code):
    code = str(code).strip().upper()
    m = re.match(r"^[A-Z]+", code)
    return m.group(0) if m else "NUMERIC"


def speed_threshold_kmh(code):
    t = train_type(code)
    if t.startswith(("G", "C", "D")):
        return 430
    if t.startswith("S"):
        return 220
    if t.startswith(("Z", "T", "K", "Y")):
        return 240
    if t == "NUMERIC":
        return 220
    return 300


def coord_out_of_china_like(lat, lon):
    if pd.isna(lat) or pd.isna(lon):
        return False
    return not (18 <= float(lat) <= 54.8 and 73 <= float(lon) <= 135.8)


def reason_join(reasons):
    return ";".join(sorted(set([r for r in reasons if r])))


def write_points_geojson(df, path):
    features = []
    for _, r in df.iterrows():
        if pd.isna(r.get("lat")) or pd.isna(r.get("lon")):
            continue
        props = {k: (None if pd.isna(v) else v) for k, v in r.items() if k not in {"lat", "lon"}}
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
            "properties": props,
        })
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def write_lines_geojson(df, path):
    features = []
    for _, r in df.iterrows():
        if any(pd.isna(r.get(k)) for k in ["from_lat", "from_lon", "to_lat", "to_lon"]):
            continue
        props = {k: (None if pd.isna(v) else v) for k, v in r.items() if k not in {"from_lat", "from_lon", "to_lat", "to_lon"}}
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[float(r["from_lon"]), float(r["from_lat"])], [float(r["to_lon"]), float(r["to_lat"])]],
            },
            "properties": props,
        })
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def main():
    stops = pd.read_csv(STOPS, dtype={"train_code": str})
    edges = pd.read_csv(EDGES, dtype={"train_code": str})

    for col in [
        "from_depart_elapsed_minutes", "to_arrive_elapsed_minutes", "travel_minutes",
        "great_circle_km", "from_lat", "from_lon", "to_lat", "to_lon",
    ]:
        edges[col] = pd.to_numeric(edges[col], errors="coerce")

    flags = []
    for _, r in edges.iterrows():
        reasons = []
        completeness_reasons = []

        if str(r.get("endpoint_coord_complete", "")) != "1" or pd.isna(r["from_lat"]) or pd.isna(r["to_lat"]):
            completeness_reasons.append("missing_endpoint_coordinate")
        else:
            if coord_out_of_china_like(r["from_lat"], r["from_lon"]) or coord_out_of_china_like(r["to_lat"], r["to_lon"]):
                reasons.append("coordinate_out_of_china_bbox")

        if pd.isna(r["travel_minutes"]):
            reasons.append("missing_travel_minutes")
        elif r["travel_minutes"] <= 0:
            reasons.append("nonpositive_travel_time")
        elif r["travel_minutes"] > 1440:
            reasons.append("single_edge_travel_time_over_24h")

        speed = None
        if not pd.isna(r["great_circle_km"]) and not pd.isna(r["travel_minutes"]) and r["travel_minutes"] > 0:
            speed = r["great_circle_km"] / (r["travel_minutes"] / 60)
            if speed > speed_threshold_kmh(r["train_code"]):
                reasons.append("excessive_great_circle_speed")
            if r["great_circle_km"] > 1200 and r["travel_minutes"] < 360:
                reasons.append("extreme_spatial_jump_short_time")
            if r["great_circle_km"] > 2500:
                reasons.append("extreme_adjacent_station_distance")

        flags.append({
            "edge_valid_for_route": "1" if not reasons else "0",
            "edge_valid_for_spatial_matching": "1" if (not reasons and not completeness_reasons) else "0",
            "edge_invalid_reason": reason_join(reasons),
            "edge_incomplete_reason": reason_join(completeness_reasons),
            "great_circle_speed_kmh": "" if speed is None else round(speed, 3),
            "speed_threshold_kmh": speed_threshold_kmh(r["train_code"]),
        })

    flag_df = pd.DataFrame(flags)
    edges_flagged = pd.concat([edges, flag_df], axis=1)

    train_groups = []
    for (train_index, train_code), g in edges_flagged.groupby(["train_index", "train_code"], sort=False):
        invalid_edges = g[g["edge_valid_for_route"].astype(str).eq("0")]
        incomplete_edges = g[g["edge_valid_for_spatial_matching"].astype(str).eq("0")]
        reasons = []
        for value in invalid_edges["edge_invalid_reason"].dropna():
            reasons.extend([x for x in str(value).split(";") if x])
        train_groups.append({
            "train_index": train_index,
            "train_code": train_code,
            "first_station": g["first_station"].iloc[0],
            "terminal_station": g["terminal_station"].iloc[0],
            "edge_count": len(g),
            "invalid_edge_count": len(invalid_edges),
            "spatial_incomplete_or_invalid_edge_count": len(incomplete_edges),
            "train_valid_for_route": "1" if len(invalid_edges) == 0 else "0",
            "train_valid_for_spatial_matching": "1" if len(incomplete_edges) == 0 else "0",
            "train_invalid_reason": reason_join(reasons),
        })
    train_validity = pd.DataFrame(train_groups)

    valid_train_keys = set(
        zip(
            train_validity.loc[train_validity["train_valid_for_route"].astype(str).eq("1"), "train_index"],
            train_validity.loc[train_validity["train_valid_for_route"].astype(str).eq("1"), "train_code"],
        )
    )

    stops["train_key"] = list(zip(stops["train_index"], stops["train_code"]))
    filtered_stops = stops[stops["train_key"].isin(valid_train_keys)].drop(columns=["train_key"])
    filtered_edges = edges_flagged[edges_flagged["edge_valid_for_route"].astype(str).eq("1")].copy()
    spatial_edges = edges_flagged[edges_flagged["edge_valid_for_spatial_matching"].astype(str).eq("1")].copy()

    paths = {
        "edges_flagged": OUT / "train_route_edges_1108_flagged_unreasonable.csv",
        "train_validity": OUT / "train_route_train_validity_flags.csv",
        "filtered_stops": OUT / "train_route_stops_1108_filtered_reasonable.csv",
        "filtered_edges": OUT / "train_route_edges_1108_filtered_reasonable.csv",
        "spatial_edges": OUT / "train_route_edges_1108_spatial_matching_ready.csv",
        "filtered_stops_geojson": OUT / "train_route_stops_1108_filtered_reasonable.geojson",
        "filtered_edges_geojson": OUT / "train_route_edges_1108_filtered_reasonable.geojson",
        "spatial_edges_geojson": OUT / "train_route_edges_1108_spatial_matching_ready.geojson",
    }
    edges_flagged.to_csv(paths["edges_flagged"], index=False, encoding="utf-8-sig")
    train_validity.to_csv(paths["train_validity"], index=False, encoding="utf-8-sig")
    filtered_stops.to_csv(paths["filtered_stops"], index=False, encoding="utf-8-sig")
    filtered_edges.to_csv(paths["filtered_edges"], index=False, encoding="utf-8-sig")
    spatial_edges.to_csv(paths["spatial_edges"], index=False, encoding="utf-8-sig")
    write_points_geojson(filtered_stops, paths["filtered_stops_geojson"])
    write_lines_geojson(filtered_edges, paths["filtered_edges_geojson"])
    write_lines_geojson(spatial_edges, paths["spatial_edges_geojson"])

    reason_counts = (
        edges_flagged.loc[edges_flagged["edge_invalid_reason"].astype(str).ne(""), "edge_invalid_reason"]
        .str.get_dummies(sep=";")
        .sum()
        .sort_values(ascending=False)
        .to_dict()
    )
    incomplete_counts = (
        edges_flagged.loc[edges_flagged["edge_incomplete_reason"].astype(str).ne(""), "edge_incomplete_reason"]
        .str.get_dummies(sep=";")
        .sum()
        .sort_values(ascending=False)
        .to_dict()
    )

    summary = {
        "algorithm": {
            "time_filters": [
                "travel_minutes must be positive",
                "single adjacent-stop travel time must not exceed 24 hours",
            ],
            "space_time_filters": [
                "great-circle speed must not exceed train-type threshold",
                "adjacent station great-circle distance > 1200 km with travel time < 360 minutes is invalid",
                "adjacent station great-circle distance > 2500 km is invalid",
                "coordinates must be inside broad China bbox for route validity",
            ],
            "speed_thresholds_kmh": {
                "G/C/D": 430,
                "S": 220,
                "Z/T/K/Y": 240,
                "numeric_regular": 220,
                "other_letter": 300,
            },
            "missing_coordinates_policy": "not a route-validity failure, but excluded from spatial-matching-ready edge table",
        },
        "input_trains": int(train_validity.shape[0]),
        "input_stops": int(stops.shape[0]),
        "input_edges": int(edges_flagged.shape[0]),
        "route_valid_trains": int((train_validity["train_valid_for_route"].astype(str) == "1").sum()),
        "route_invalid_trains": int((train_validity["train_valid_for_route"].astype(str) == "0").sum()),
        "route_valid_edges": int((edges_flagged["edge_valid_for_route"].astype(str) == "1").sum()),
        "route_invalid_edges": int((edges_flagged["edge_valid_for_route"].astype(str) == "0").sum()),
        "spatial_matching_ready_edges": int((edges_flagged["edge_valid_for_spatial_matching"].astype(str) == "1").sum()),
        "filtered_stop_rows_route_valid_trains": int(filtered_stops.shape[0]),
        "edge_invalid_reason_counts": reason_counts,
        "edge_incomplete_reason_counts": incomplete_counts,
    }
    (OUT / "train_route_filtering_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    xlsx = OUT / "train_route_filtering_summary.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as writer:
        pd.DataFrame([summary | {"algorithm": json.dumps(summary["algorithm"], ensure_ascii=False)}]).to_excel(writer, sheet_name="Summary", index=False)
        train_validity.sort_values(["train_valid_for_route", "invalid_edge_count"], ascending=[True, False]).head(5000).to_excel(writer, sheet_name="Train_flags", index=False)
        edges_flagged[edges_flagged["edge_valid_for_route"].astype(str).eq("0")].head(5000).to_excel(writer, sheet_name="Invalid_edges", index=False)
        pd.DataFrame([{"reason": k, "count": v} for k, v in reason_counts.items()]).to_excel(writer, sheet_name="Reason_counts", index=False)

    zip_path = OUT / "filtered_reasonable_train_routes_outputs.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in [
            paths["edges_flagged"],
            paths["train_validity"],
            paths["filtered_stops"],
            paths["filtered_edges"],
            paths["spatial_edges"],
            paths["filtered_stops_geojson"],
            paths["filtered_edges_geojson"],
            paths["spatial_edges_geojson"],
            OUT / "train_route_filtering_summary.json",
            xlsx,
        ]:
            zf.write(p, arcname=p.name)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(zip_path)


if __name__ == "__main__":
    main()
