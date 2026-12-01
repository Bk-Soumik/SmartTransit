
from pathlib import Path
import re

import pandas as pd
import networkx as nx


# ==========================================
# PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

SEGMENTS_PATH = (
    BASE_DIR / "dataset" / "processed"
    / "transport_segments.csv"
)


# ==========================================
# LOAD DATA
# ==========================================

def load_segments():

    if not SEGMENTS_PATH.exists():
        raise FileNotFoundError(SEGMENTS_PATH)

    return pd.read_csv(SEGMENTS_PATH)


# ==========================================
# HELPERS
# ==========================================

def normalize_name(name):

    return re.sub(
        r"[^a-z0-9]",
        "",
        str(name).lower()
    )


def clean_id(value):
    return str(value).strip()


def get_matching_stop_ids(name, route_data):

    query = normalize_name(name)

    stops = pd.concat([
        route_data[
            ["from_stop_id", "from_stop_name"]
        ].rename(columns={
            "from_stop_id": "stop_id",
            "from_stop_name": "stop_name"
        }),

        route_data[
            ["to_stop_id", "to_stop_name"]
        ].rename(columns={
            "to_stop_id": "stop_id",
            "to_stop_name": "stop_name"
        })
    ]).drop_duplicates()

    stops["normalized"] = stops["stop_name"].apply(
        normalize_name
    )

    # Prefer exact stop-name matches
    exact = stops[
        stops["normalized"] == query
    ]

    if not exact.empty:
        matches = exact
    else:
        matches = stops[
            stops["normalized"].apply(
                lambda value: (
                    query in value or value in query
                ) if query and value else False
            )
        ]

    return {
        clean_id(row.stop_id): row.stop_name
        for row in matches.itertuples(index=False)
    }


# ==========================================
# BUILD ONE GRAPH PER BUS ROUTE
# ==========================================

def build_route_graph(route_data):

    graph = nx.DiGraph()

    for row in route_data.itertuples(index=False):

        start = clean_id(row.from_stop_id)
        end = clean_id(row.to_stop_id)

        minutes = float(row.travel_minutes)

        if minutes < 0:
            continue

        # Keep the fastest observed segment
        if (
            not graph.has_edge(start, end)
            or minutes < graph[start][end]["travel_minutes"]
        ):

            graph.add_edge(
                start,
                end,
                travel_minutes=minutes
            )

    return graph


# ==========================================
# FIND DIRECT BUS JOURNEYS
# ==========================================

def find_journeys(origin, destination, max_routes=3):

    segments = load_segments()

    required_columns = [
        "transport_mode",
        "route_short_name",
        "from_stop_id",
        "from_stop_name",
        "to_stop_id",
        "to_stop_name",
        "travel_minutes"
    ]

    missing = [
        column for column in required_columns
        if column not in segments.columns
    ]

    if missing:
        return {
            "error": f"Missing columns in transport_segments.csv: {missing}"
        }

    # Only search bus services
    bus_data = segments[
        segments["transport_mode"]
        .astype(str)
        .str.lower()
        .str.contains("bus", na=False)
    ].copy()

    if bus_data.empty:
        return {"error": "No bus routes found in the dataset."}

    # Use route_id when available to keep services separate
    if "route_id" in bus_data.columns:
        bus_data["route_key"] = (
            bus_data["route_id"]
            .fillna(bus_data["route_short_name"])
            .astype(str)
        )
    else:
        bus_data["route_key"] = (
            bus_data["route_short_name"].astype(str)
        )

    results = []
    seen_route_names = set()

    # Search each bus route independently
    for route_key, route_data in bus_data.groupby("route_key"):

        route_name = str(
            route_data["route_short_name"].iloc[0]
        ).strip()

        if not route_name or route_name.lower() == "nan":
            continue

        # Avoid duplicate bus-number results
        if route_name in seen_route_names:
            continue

        origin_matches = get_matching_stop_ids(
            origin,
            route_data
        )

        destination_matches = get_matching_stop_ids(
            destination,
            route_data
        )

        if not origin_matches or not destination_matches:
            continue

        graph = build_route_graph(route_data)

        best_path = None
        best_time = float("inf")

        # Find a connected path within this bus route only
        for start_id in origin_matches:

            for end_id in destination_matches:

                if start_id == end_id:
                    continue

                if not (
                    start_id in graph
                    and end_id in graph
                ):
                    continue

                try:
                    path = nx.shortest_path(
                        graph,
                        source=start_id,
                        target=end_id,
                        weight="travel_minutes"
                    )

                    travel_time = sum(
                        graph[path[i]][path[i + 1]]["travel_minutes"]
                        for i in range(len(path) - 1)
                    )

                    if travel_time < best_time:
                        best_time = travel_time
                        best_path = path

                except nx.NetworkXNoPath:
                    continue

        if best_path is None:
            continue

        seen_route_names.add(route_name)

        # Show only the selected starting point and destination
        actual_origin = origin_matches[best_path[0]]
        actual_destination = destination_matches[best_path[-1]]

        results.append({
            "origin": actual_origin,
            "destination": actual_destination,
            "total_travel_minutes": round(best_time, 2),
            "number_of_segments": 1,
            "transport_modes": ["Bus"],

            "journey": [
                {
                    "from_stop": actual_origin,
                    "to_stop": actual_destination,
                    "transport_mode": "Bus",
                    "route": route_name,
                    "travel_minutes": round(best_time, 2),
                    "edge_type": "transport",

                    # Keep the displayed journey compact
                    "stops": [
                        actual_origin,
                        actual_destination
                    ]
                }
            ]
        })

    # Fastest bus options first
    results.sort(
        key=lambda item: item["total_travel_minutes"]
    )

    results = results[:max_routes]

    if not results:
        return {
            "error": (
                f"No direct bus route found from "
                f"'{origin}' to '{destination}'."
            )
        }

    return results
