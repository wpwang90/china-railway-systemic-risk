from pathlib import Path
import csv
import json
import math
import re
import zipfile

import pandas as pd

BASE = Path("/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616")
OUT = BASE / "outputs" / "integrated_train_routes"
OUT.mkdir(parents=True, exist_ok=True)

INPUT_XLSX = Path("/Users/Astro1/Library/CloudStorage/OneDrive-个人/Dir/MacFiles/研究/洪水对铁路影响/1108train_route_results.xlsx")
STATION_COORDS = BASE / "outputs" / "12306_data" / "stations_12306_national_with_coordinates.csv"
STATION_MISSING = BASE / "outputs" / "12306_data" / "stations_12306_national_without_coordinates.csv"
OSM_STATION_NODES = BASE / "outputs" / "integrated_train_routes" / "osm_china_railway_station_nodes.csv"
SHEET = "1108删除两列跨境列车"


def split_list(value):
    if pd.isna(value):
        return []
    return [x.strip() for x in str(value).split(",")]


def norm_station(name):
    name = re.sub(r"\s+", "", str(name).strip())
    if name.endswith("站"):
        name = name[:-1]
    return name


def parse_minutes(text):
    if not text or text == "----" or pd.isna(text):
        return ""
    m = re.search(r"(\d+)", str(text))
    return int(m.group(1)) if m else ""


def time_to_minutes(t):
    if not t or t == "----" or pd.isna(t):
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(t).strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def haversine_km(lat1, lon1, lat2, lon2):
    return 6371.0088 * 2 * math.asin(math.sqrt(
        math.sin(math.radians(lat2 - lat1) / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
        * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    ))


def load_station_coords():
    df = pd.read_csv(STATION_COORDS, dtype=str).fillna("")
    by_name = {}
    by_norm = {}
    for _, r in df.iterrows():
        item = r.to_dict()
        by_name.setdefault(item["station_name_zh"], item)
        by_norm.setdefault(norm_station(item["station_name_zh"]), item)
    if OSM_STATION_NODES.exists():
        osm = pd.read_csv(OSM_STATION_NODES, dtype=str).fillna("")
        osm_candidates = {}
        for _, r in osm.iterrows():
            names = []
            if r.get("name", ""):
                names.append(r["name"])
            if r.get("name_candidates", ""):
                names.extend([x for x in str(r["name_candidates"]).split(";") if x])
            names = list(dict.fromkeys(names))
            for name in names:
                osm_candidates.setdefault(norm_station(name), []).append(r.to_dict())
        for item in list(by_name.values()):
            if item.get("lat"):
                continue
            target = item["station_name_zh"]
            candidates = osm_candidates.get(norm_station(target), [])
            if not candidates:
                continue
            def osm_score(c):
                score = 0
                names = [c.get("name", "")]
                names.extend([x for x in c.get("name_candidates", "").split(";") if x])
                if target in names:
                    score += 100
                elif norm_station(target) in [norm_station(x) for x in names]:
                    score += 92
                if c.get("railway") == "station":
                    score += 8
                if c.get("train") == "yes":
                    score += 3
                return score
            best = max(candidates, key=osm_score)
            if osm_score(best) >= 92:
                item.update({
                    "lat": best.get("lat", ""),
                    "lon": best.get("lon", ""),
                    "coord_source": "osm_china_260615_pbf_node",
                    "coord_station_name": best.get("name", ""),
                    "coord_match_type": "osm_pbf_name_exact_or_normalized",
                    "province_coord": item.get("province_coord", ""),
                    "city_coord": item.get("city_coord", ""),
                    "railway_bureau_coord": item.get("railway_bureau_coord", ""),
                    "station_nature_coord": item.get("station_nature_coord", ""),
                })
        # Rebuild norm index after OSM supplementation.
        by_norm = {}
        for item in by_name.values():
            by_norm.setdefault(norm_station(item["station_name_zh"]), item)
    return df, by_name, by_norm


def make_geojson_points(rows, path):
    features = []
    for r in rows:
        if not r.get("lat") or not r.get("lon"):
            continue
        props = {k: v for k, v in r.items() if k not in {"lat", "lon"}}
        features.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
            "properties": props,
        })
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def make_geojson_lines(rows, path):
    features = []
    for r in rows:
        if not all(r.get(k) for k in ["from_lat", "from_lon", "to_lat", "to_lon"]):
            continue
        props = {k: v for k, v in r.items() if k not in {"from_lat", "from_lon", "to_lat", "to_lon"}}
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [float(r["from_lon"]), float(r["from_lat"])],
                    [float(r["to_lon"]), float(r["to_lat"])],
                ],
            },
            "properties": props,
        })
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def main():
    station_df, by_name, by_norm = load_station_coords()
    raw = pd.read_excel(INPUT_XLSX, sheet_name=SHEET, dtype=str).fillna("")

    stop_rows = []
    malformed = []
    for train_idx, row in raw.iterrows():
        train_code = str(row["车次"]).strip()
        stations = split_list(row["路线"])
        arrivals = split_list(row["到达时间"])
        stops = split_list(row["停留时间"])
        departures = split_list(row["出发时间"])
        lengths = {len(stations), len(arrivals), len(stops), len(departures)}
        if len(lengths) != 1:
            malformed.append({
                "train_code": train_code,
                "stations_n": len(stations),
                "arrivals_n": len(arrivals),
                "stopovers_n": len(stops),
                "departures_n": len(departures),
            })
        n = min(len(stations), len(arrivals), len(stops), len(departures))
        first_station = stations[0] if stations else ""
        terminal_station = stations[-1] if stations else ""
        prev_depart_min = None
        day_offset = 0
        for i in range(n):
            raw_station_name = stations[i]
            station_name = re.sub(r"\s+", "", raw_station_name)
            coord = by_name.get(station_name) or by_norm.get(norm_station(station_name)) or {}
            arr = arrivals[i]
            dep = departures[i]
            arr_min0 = time_to_minutes(arr)
            dep_min0 = time_to_minutes(dep)
            compare_min = dep_min0 if dep_min0 is not None else arr_min0
            if prev_depart_min is not None and compare_min is not None:
                while compare_min + day_offset * 1440 < prev_depart_min - 720:
                    day_offset += 1
            arr_elapsed = "" if arr_min0 is None else arr_min0 + day_offset * 1440
            dep_elapsed = "" if dep_min0 is None else dep_min0 + day_offset * 1440
            if dep_elapsed != "":
                prev_depart_min = dep_elapsed
            elif arr_elapsed != "":
                prev_depart_min = arr_elapsed
            stop_rows.append({
                "train_index": train_idx + 1,
                "train_code": train_code,
                "first_station": first_station,
                "terminal_station": terminal_station,
                "station_seq": i + 1,
                "station_name": station_name,
                "station_name_raw": raw_station_name,
                "arrive_time": arr,
                "depart_time": dep,
                "stopover_time": stops[i],
                "stopover_minutes": parse_minutes(stops[i]),
                "arrive_elapsed_minutes": arr_elapsed,
                "depart_elapsed_minutes": dep_elapsed,
                "telecode": coord.get("telecode", ""),
                "pinyin": coord.get("pinyin", ""),
                "area_code": coord.get("area_code", ""),
                "city_12306": coord.get("city", ""),
                "lat": coord.get("lat", ""),
                "lon": coord.get("lon", ""),
                "coord_source": coord.get("coord_source", "unmatched"),
                "coord_match_type": coord.get("coord_match_type", "unmatched"),
            })

    edge_rows = []
    for train_code, group in pd.DataFrame(stop_rows).groupby(["train_index", "train_code"], sort=False):
        records = group.sort_values("station_seq").to_dict("records")
        for a, b in zip(records, records[1:]):
            dist = ""
            if a.get("lat") and b.get("lat"):
                dist = round(haversine_km(float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])), 3)
            travel_minutes = ""
            dep = a.get("depart_elapsed_minutes")
            arr = b.get("arrive_elapsed_minutes")
            if dep != "" and arr != "":
                travel_minutes = arr - dep
            edge_rows.append({
                "train_index": a["train_index"],
                "train_code": a["train_code"],
                "first_station": a["first_station"],
                "terminal_station": a["terminal_station"],
                "from_seq": a["station_seq"],
                "from_station": a["station_name"],
                "from_depart_time": a["depart_time"],
                "from_depart_elapsed_minutes": dep,
                "from_lat": a["lat"],
                "from_lon": a["lon"],
                "to_seq": b["station_seq"],
                "to_station": b["station_name"],
                "to_arrive_time": b["arrive_time"],
                "to_arrive_elapsed_minutes": arr,
                "to_lat": b["lat"],
                "to_lon": b["lon"],
                "travel_minutes": travel_minutes,
                "great_circle_km": dist,
                "endpoint_coord_complete": "1" if a.get("lat") and b.get("lat") else "0",
            })

    stop_path = OUT / "train_route_stops_1108_with_coordinates.csv"
    edge_path = OUT / "train_route_edges_1108_with_coordinates.csv"
    pd.DataFrame(stop_rows).to_csv(stop_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(edge_rows).to_csv(edge_path, index=False, encoding="utf-8-sig")
    make_geojson_points(stop_rows, OUT / "train_route_stops_1108_with_coordinates.geojson")
    make_geojson_lines(edge_rows, OUT / "train_route_edges_1108_with_coordinates.geojson")

    stop_df = pd.DataFrame(stop_rows)
    edge_df = pd.DataFrame(edge_rows)
    station_missing = sorted(set(stop_df.loc[stop_df["lat"].eq(""), "station_name"].tolist()))
    missing_rows = [{"station_name": s} for s in station_missing]
    pd.DataFrame(missing_rows).to_csv(OUT / "train_route_station_names_without_coordinates.csv", index=False, encoding="utf-8-sig")
    if malformed:
        pd.DataFrame(malformed).to_csv(OUT / "train_route_malformed_rows.csv", index=False, encoding="utf-8-sig")

    summary = {
        "source_excel": str(INPUT_XLSX),
        "source_sheet": SHEET,
        "train_rows": int(raw.shape[0]),
        "stop_rows": int(len(stop_rows)),
        "edge_rows": int(len(edge_rows)),
        "stop_rows_with_coordinates": int(stop_df["lat"].ne("").sum()),
        "stop_coordinate_rate": round(float(stop_df["lat"].ne("").mean()), 4),
        "unique_station_names": int(stop_df["station_name"].nunique()),
        "unique_station_names_with_coordinates": int(stop_df.loc[stop_df["lat"].ne(""), "station_name"].nunique()),
        "unique_station_names_without_coordinates": int(len(station_missing)),
        "edge_rows_with_complete_endpoint_coordinates": int(edge_df["endpoint_coord_complete"].eq("1").sum()),
        "edge_coordinate_rate": round(float(edge_df["endpoint_coord_complete"].eq("1").mean()), 4),
        "malformed_source_rows": len(malformed),
    }
    (OUT / "train_route_integration_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # Compact Excel summary; full long tables stay as CSV/GeoJSON because they may grow beyond comfortable workbook size.
    xlsx_path = OUT / "train_route_integration_summary_1108.xlsx"
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        pd.DataFrame([summary]).to_excel(writer, sheet_name="Summary", index=False)
        stop_df.head(5000).to_excel(writer, sheet_name="Stops_sample", index=False)
        edge_df.head(5000).to_excel(writer, sheet_name="Edges_sample", index=False)
        pd.DataFrame(missing_rows).to_excel(writer, sheet_name="Missing_station_coords", index=False)

    zip_path = OUT / "integrated_train_route_outputs.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in OUT.iterdir():
            if p.name == zip_path.name:
                continue
            zf.write(p, arcname=p.name)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(zip_path)


if __name__ == "__main__":
    main()
