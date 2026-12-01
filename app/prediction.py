
from pathlib import Path
from functools import lru_cache
import re

import pandas as pd


# ==========================================
# DATASET PATH
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

CROWD_DATA_PATH = (
    BASE_DIR
    / "dataset"
    / "simulated"
    / "smarttransit_hourly_crowd_simulated_2025.csv"
)


# ==========================================
# NORMALIZE NAMES
# ==========================================

def normalize_name(name):

    value = re.sub(
        r"[^a-z0-9]",
        "",
        str(name).lower()
    )

    # Allow "Bus 47B" and "47B" to match
    if value.startswith("bus"):
        value = value[3:]

    return value


# ==========================================
# LOAD CROWD DATASET
# ==========================================

@lru_cache(maxsize=1)
def load_crowd_data():

    if not CROWD_DATA_PATH.exists():

        raise FileNotFoundError(
            f"Crowd dataset not found: {CROWD_DATA_PATH}"
        )

    df = pd.read_csv(CROWD_DATA_PATH)

    required_columns = [
        "hour",
        "is_weekend",
        "transport_mode",
        "entity_name",
        "passenger_count",
        "assumed_hourly_capacity",
        "occupancy_percentage"
    ]

    missing = [
        column for column in required_columns
        if column not in df.columns
    ]

    if missing:

        raise ValueError(
            f"Missing columns in crowd dataset: {missing}"
        )

    df["hour"] = pd.to_numeric(
        df["hour"], errors="coerce"
    )

    df["is_weekend"] = pd.to_numeric(
        df["is_weekend"], errors="coerce"
    )

    df["entity_normalized"] = (
        df["entity_name"].apply(normalize_name)
    )

    return df.dropna(
        subset=[
            "hour",
            "is_weekend",
            "passenger_count",
            "occupancy_percentage"
        ]
    )


# ==========================================
# DETERMINE CROWD LEVEL
# ==========================================

def get_crowd_level(occupancy):

    if occupancy < 30:
        return "Low"

    elif occupancy < 60:
        return "Moderate"

    elif occupancy < 85:
        return "High"

    return "Very High"


# ==========================================
# FIND ENTITY MATCH
# ==========================================

def find_entity_rows(df, entity_name):

    query = normalize_name(entity_name)

    if not query:
        return df.iloc[0:0]

    # Exact match
    exact = df[
        df["entity_normalized"] == query
    ]

    if not exact.empty:
        return exact

    # Partial match for station names
    partial = df[
        df["entity_normalized"].apply(
            lambda value:
            query in value or value in query
        )
    ]

    return partial


# ==========================================
# GET EXPECTED CROWD
# ==========================================

def predict_crowd(
    transport_mode,
    entity_name,
    departure_datetime
):

    df = load_crowd_data()

    hour = departure_datetime.hour

    is_weekend = int(
        departure_datetime.weekday() >= 5
    )

    mode = str(transport_mode).strip()

    mode_data = df[
        df["transport_mode"].str.lower() == mode.lower()
    ]

    if mode_data.empty:

        return {
            "error": f"No data available for {mode}."
        }

    # --------------------------------------
    # TRY TO MATCH ROUTE OR STATION
    # --------------------------------------

    entity_data = find_entity_rows(
        mode_data,
        entity_name
    )

    matched_entity = None
    match_type = "Mode-level estimate"

    if not entity_data.empty:

        matched_entity = entity_data.iloc[0]["entity_name"]

        match_type = "Route/station estimate"

        selected_data = entity_data[
            (entity_data["hour"] == hour)
            &
            (entity_data["is_weekend"] == is_weekend)
        ]

        if selected_data.empty:

            selected_data = entity_data[
                entity_data["hour"] == hour
            ]

    else:

        selected_data = mode_data[
            (mode_data["hour"] == hour)
            &
            (mode_data["is_weekend"] == is_weekend)
        ]

    # --------------------------------------
    # FALLBACK TO MODE-LEVEL AVERAGE
    # --------------------------------------

    if selected_data.empty:

        selected_data = mode_data[
            mode_data["hour"] == hour
        ]

        match_type = "Mode-level estimate"

        matched_entity = None

    if selected_data.empty:

        return {
            "error": "No crowd records found for this time."
        }

    # --------------------------------------
    # CALCULATE EXPECTED VALUES
    # --------------------------------------

    expected_passengers = float(
        selected_data["passenger_count"].mean()
    )

    expected_occupancy = float(
        selected_data["occupancy_percentage"].mean()
    )

    expected_capacity = float(
        selected_data["assumed_hourly_capacity"].mean()
    )

    crowd_level = get_crowd_level(
        expected_occupancy
    )

    return {

        "transport_mode": mode,

        "entity_name": matched_entity or entity_name,

        "expected_passengers": round(
            expected_passengers
        ),

        "expected_occupancy": round(
            expected_occupancy, 1
        ),

        "expected_capacity": round(
            expected_capacity
        ),

        "crowd_level": crowd_level,

        "hour": hour,

        "match_type": match_type,

        "data_source": "SIMULATED_DEMO"

    }
