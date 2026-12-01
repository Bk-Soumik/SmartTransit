
import streamlit as st
import pandas as pd

from pathlib import Path
from datetime import datetime, timedelta, time

from route_finder import (
    load_segments,
    find_journeys
)

from prediction import predict_crowd


# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="SmartTransit",
    page_icon="🚍",
    layout="wide"
)


# ==========================================
# PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

CSS_PATH = (
    BASE_DIR / "assets" / "styles" / "style.css"
)


# ==========================================
# LOAD CSS
# ==========================================

if CSS_PATH.exists():

    with open(CSS_PATH, "r", encoding="utf-8") as file:

        st.markdown(
            f"<style>{file.read()}</style>",
            unsafe_allow_html=True
        )


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def get_mode_icon(mode):

    icons = {
        "Bus": "🚌",
        "Metro": "🚇",
        "Suburban Train": "🚆",
        "Transfer": "🚶"
    }

    return icons.get(mode, "🚍")


def get_route_label(leg):

    mode = leg["transport_mode"]
    route = leg["route"]

    if mode == "Bus":
        return f"Bus {route}"

    elif mode == "Metro":
        return f"Metro | {route}"

    elif mode == "Suburban Train":
        return f"Suburban Train | {route}"

    return route


def get_crowd_color(level):

    colors = {
        "Low": "success",
        "Moderate": "info",
        "High": "warning",
        "Very High": "error"
    }

    return colors.get(level, "secondary")


# ==========================================
# LOAD STOP DATA
# ==========================================

@st.cache_data
def get_stop_options():

    df = load_segments()

    stops = pd.concat([
        df["from_stop_name"],
        df["to_stop_name"]
    ]).dropna().unique()

    return sorted(stops)


try:

    stop_options = get_stop_options()

except Exception as error:

    st.error(f"Unable to load transport data: {error}")
    st.stop()


# ==========================================
# HEADER
# ==========================================

st.markdown(
    """
    <div class="main-header">
        <h1>SmartTransit</h1>
        <p>KOLKATA PUBLIC TRANSPORT INTELLIGENCE</p>
    </div>
    """,
    unsafe_allow_html=True
)


# ==========================================
# JOURNEY SEARCH
# ==========================================

st.markdown("## Plan your journey")

st.write(
    "Find transport options across Bus, Metro "
    "and Suburban Train networks in Kolkata."
)

with st.container(border=True):

    col1, col2 = st.columns(2)

    with col1:

        origin = st.selectbox(
            "Starting point",
            stop_options,
            index=None,
            placeholder="Choose starting point"
        )

    with col2:

        destination = st.selectbox(
            "Destination",
            stop_options,
            index=None,
            placeholder="Choose destination"
        )

    col3, col4 = st.columns(2)

    with col3:

        travel_date = st.date_input(
            "Travel date"
        )

    with col4:

        departure_time = st.time_input(
            "Departure time",
            value=time(8, 30)
        )

    search_button = st.button(
        "Find My Journey",
        type="primary",
        use_container_width=True
    )


# ==========================================
# DISPLAY JOURNEY RESULTS
# ==========================================

if search_button:

    if not origin or not destination:

        st.warning(
            "Please select both locations."
        )

    elif origin == destination:

        st.warning(
            "Starting point and destination cannot be the same."
        )

    else:

        st.markdown("---")

        st.markdown("## Your journey options")

        st.caption(
            f"{origin} → {destination} | "
            f"{travel_date.strftime('%d %B %Y')} | "
            f"{departure_time.strftime('%I:%M %p')}"
        )

        with st.spinner("Finding the best journeys..."):

            try:

                results = find_journeys(
                    origin=origin,
                    destination=destination,
                    max_routes=5
                )

            except Exception as error:

                st.error(
                    f"Unable to find journeys: {error}"
                )

                results = None

        if results is None:
            pass

        elif isinstance(results, dict) and "error" in results:

            st.info(results["error"])

        else:

            st.success(
                f"Found {len(results)} journey option(s)."
            )

            start_datetime = datetime.combine(
                travel_date,
                departure_time
            )

            # ==================================
            # EACH JOURNEY OPTION
            # ==================================

            for index, result in enumerate(results):

                journey_start = start_datetime

                arrival_time = (
                    journey_start
                    + timedelta(
                        minutes=result["total_travel_minutes"]
                    )
                )

                with st.container(border=True):

                    # ----------------------------------
                    # JOURNEY SUMMARY
                    # ----------------------------------

                    col1, col2, col3 = st.columns([2, 1, 1])

                    with col1:

                        st.subheader(
                            f"Option {index + 1}"
                        )

                        if index == 0:

                            st.success(
                                "Fastest estimated option"
                            )

                        modes = result["transport_modes"]

                        mode_display = " → ".join(
                            [
                                f"{get_mode_icon(mode)} {mode}"
                                for mode in modes
                            ]
                        )

                        st.write(mode_display)

                    with col2:

                        st.metric(
                            "Travel duration",
                            f"{result['total_travel_minutes']:.0f} min"
                        )

                    with col3:

                        st.metric(
                            "Estimated arrival",
                            arrival_time.strftime("%I:%M %p")
                        )

                    st.markdown(
                        f"**Departure:** "
                        f"{journey_start.strftime('%I:%M %p')}"
                    )

                    st.markdown(
                        f"**Arrival:** "
                        f"{arrival_time.strftime('%I:%M %p')}"
                    )

                    st.caption(
                        f"{result['number_of_segments']} combined "
                        f"journey segments"
                    )

                    # ----------------------------------
                    # JOURNEY DETAILS
                    # ----------------------------------

                    with st.expander(
                        "View journey and expected crowd"
                    ):

                        st.markdown(
                            "### Journey route"
                        )

                        current_time = journey_start

                        for leg_number, leg in enumerate(
                            result["journey"],
                            start=1
                        ):

                            mode = leg["transport_mode"]

                            duration = float(
                                leg["travel_minutes"]
                            )

                            next_time = (
                                current_time
                                + timedelta(minutes=duration)
                            )

                            # ==========================
                            # WALKING TRANSFER
                            # ==========================

                            if leg["edge_type"] == "transfer":

                                st.info(
                                    f"🚶 Walking transfer: "
                                    f"{leg['from_stop']} → "
                                    f"{leg['to_stop']}"
                                )

                                st.caption(
                                    f"Distance: "
                                    f"{leg.get('distance_meters', 0)} metres "
                                    f"| Estimated time: {duration:.1f} min"
                                )

                                if (
                                    leg.get("verification_status")
                                    == "unverified"
                                ):

                                    st.warning(
                                        "This interchange is an "
                                        "unverified candidate."
                                    )

                            # ==========================
                            # TRANSPORT SEGMENT
                            # ==========================

                            else:

                                st.markdown(
                                    f"**{get_mode_icon(mode)} "
                                    f"{get_route_label(leg)}**"
                                )

                                # Show only selected intermediate stops
                                stops = leg.get("stops", [])

                                if len(stops) >= 3:

                                    middle_stop = stops[
                                        len(stops) // 2
                                    ]

                                    second_last_stop = stops[-2]

                                    if middle_stop == second_last_stop:

                                        route_display = (
                                            f"{leg['from_stop']} → "
                                            f"{middle_stop} → "
                                            f"{leg['to_stop']}"
                                        )

                                    else:

                                        route_display = (
                                            f"{leg['from_stop']} → "
                                            f"{middle_stop} → "
                                            f"{second_last_stop} → "
                                            f"{leg['to_stop']}"
                                        )

                                else:

                                    route_display = (
                                        f"{leg['from_stop']} → "
                                        f"{leg['to_stop']}"
                                    )

                                st.write(route_display)

                                st.caption(
                                    f"Estimated segment duration: "
                                    f"{duration:.1f} min"
                                )

                                # ======================
                                # CROWD PREDICTION
                                # ======================

                                if mode == "Bus":

                                    entity_name = leg["route"]

                                else:

                                    entity_name = leg["from_stop"]

                                try:

                                    crowd = predict_crowd(
                                        transport_mode=mode,
                                        entity_name=entity_name,
                                        departure_datetime=current_time
                                    )

                                    if "error" in crowd:

                                        st.warning(
                                            crowd["error"]
                                        )

                                    else:

                                        st.markdown(
                                            "##### Expected crowd"
                                        )

                                        crowd_col1, crowd_col2, crowd_col3 = (
                                            st.columns(3)
                                        )

                                        with crowd_col1:

                                            st.metric(
                                                "Crowd level",
                                                crowd["crowd_level"]
                                            )

                                        with crowd_col2:

                                            st.metric(
                                                "Passengers/hour",
                                                f"{crowd['expected_passengers']:,}"
                                            )

                                        with crowd_col3:

                                            st.metric(
                                                "Occupancy",
                                                f"{crowd['expected_occupancy']:.1f}%"
                                            )

                                        st.progress(
                                            min(
                                                max(
                                                    crowd["expected_occupancy"] / 100,
                                                    0
                                                ),
                                                1
                                            )
                                        )

                                        st.caption(
                                            f"Estimate for "
                                            f"{crowd['entity_name']} "
                                            f"| {crowd['match_type']}"
                                        )

                                except Exception as error:

                                    st.warning(
                                        f"Crowd prediction unavailable: {error}"
                                    )

                            # Update time for next segment
                            current_time = next_time

                            st.divider()

                        # ----------------------------------
                        # TOTAL JOURNEY SUMMARY
                        # ----------------------------------

                        st.markdown("### Journey summary")

                        summary_col1, summary_col2 = st.columns(2)

                        with summary_col1:

                            st.metric(
                                "Total estimated travel time",
                                f"{result['total_travel_minutes']:.1f} min"
                            )

                        with summary_col2:

                            st.metric(
                                "Number of transport segments",
                                result["number_of_segments"]
                            )


# ==========================================
# DISCLAIMER
# ==========================================

st.markdown("---")

st.caption(
    "Journey durations are estimates based on observed "
    "transport segments. Departure and arrival times are "
    "calculated estimates, not confirmed live schedules."
)

st.caption(
    "Crowd estimates are based on simulated passenger data "
    "and are not actual live passenger counts."
)

st.caption(
    "Walking interchanges are unverified candidates."
)

st.caption(
    "SMARTTRANSIT | KOLKATA | "
    "ML-POWERED PUBLIC TRANSPORT ASSISTANT"
)
