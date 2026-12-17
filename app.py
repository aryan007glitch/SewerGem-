import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="Carbon Captains — Hydraulic Verification",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------
# 7-Stage P&ID Pipeline Definition
# ---------------------------------------------------------
STAGES = [
    ("N1", "Vertical Stack & Bypass", "Exhaust entry & emergency bypass"),
    ("N2", "Sloped Horizontal Duct", "Primary condensate drainage zone"),
    ("N3", "ID Fan", "Induced draft pressure boost"),
    ("N4", "Cyclone Dust Collector", "Fly ash & particulate removal"),
    ("N5", "Water Scrubber", "Gas cooling & soluble scrubbing"),
    ("N6", "Shell & Tube Cooler", "Final thermal conditioning"),
    ("N7", "CO2 Curing Chamber", "Precast block & kerb outfall"),
]

# ---------------------------------------------------------
# Sidebar Controls (Engineering Inputs)
# ---------------------------------------------------------
st.sidebar.header("Hydraulic Parameters")

slope_mode = st.sidebar.radio(
    "Slope Preset",
    options=["1:200 Gentle Slope (0.50%)", "3° Condensate Duct Slope (5.24%)", "Custom Ratio (1:N)"],
    index=0,
)

if slope_mode == "1:200 Gentle Slope (0.50%)":
    slope = 1.0 / 200.0
    slope_label = "1:200 (0.50%)"
elif slope_mode == "3° Condensate Duct Slope (5.24%)":
    slope = math.tan(math.radians(3.0))
    slope_label = "3° (5.24%)"
else:
    ratio_n = st.sidebar.number_input("Custom Slope Ratio (1 : N)", min_value=10, max_value=1000, value=200, step=10)
    slope = 1.0 / ratio_n
    slope_label = f"1:{ratio_n} ({slope * 100:.2f}%)"

total_length = st.sidebar.slider("Total Horizontal Length L (m)", min_value=10.0, max_value=200.0, value=30.0, step=5.0)
start_rl = st.sidebar.number_input("Starting Invert R.L. at N1 (m)", min_value=0.0, max_value=500.0, value=100.00, step=0.50, format="%.2f")
diameter_mm = st.sidebar.slider("Pipe Inner Diameter D (mm)", min_value=100, max_value=1000, value=300, step=25)
flow_rate_m3s = st.sidebar.slider("Volumetric Flow Rate Q (m³/s)", min_value=0.01, max_value=1.50, value=0.25, step=0.01)
friction_f = st.sidebar.number_input("Darcy Friction Factor (f)", min_value=0.010, max_value=0.060, value=0.020, step=0.002, format="%.3f")

# ---------------------------------------------------------
# Hydraulic Engine (Node-by-Node & Conduit Calculations)
# ---------------------------------------------------------
g = 9.81
D = diameter_mm / 1000.0
area = math.pi * (D ** 2) / 4.0
velocity = flow_rate_m3s / area
velocity_head = (velocity ** 2) / (2.0 * g)

num_segments = len(STAGES) - 1
seg_length = total_length / num_segments
seg_hf = friction_f * (seg_length / D) * velocity_head
total_hf = seg_hf * num_segments
total_drop = slope * total_length

# Build Nodes (FlexTable: Manholes / Junctions)
nodes_data = []
for i, (node_id, name, role) in enumerate(STAGES):
    station = i * seg_length
    invert_rl = start_rl - (slope * station)
    crown_rl = invert_rl + D
    # HGL modeled as crown-referenced energy line declining with friction head loss
    hgl = (start_rl + D + velocity_head) - (seg_hf * i)
    nodes_data.append({
        "Node ID": node_id,
        "Stage Name": name,
        "Role": role,
        "Station (m)": round(station, 2),
        "Invert R.L. (m)": round(invert_rl, 4),
        "Crown R.L. (m)": round(crown_rl, 4),
        "HGL (m)": round(hgl, 4),
        "Velocity (m/s)": round(velocity, 3),
        "Cumulative Head Loss (m)": round(seg_hf * i, 4),
    })

nodes_df = pd.DataFrame(nodes_data)

# Build Conduits (FlexTable: Pipes)
conduits_data = []
for i in range(num_segments):
    u = nodes_data[i]
    d = nodes_data[i + 1]
    conduits_data.append({
        "Pipe ID": f"P{i+1}",
        "Upstream Node": u["Node ID"],
        "Downstream Node": d["Node ID"],
        "Length (m)": round(seg_length, 2),
        "Diameter (mm)": diameter_mm,
        "Slope": slope_label,
        "Upstream R.L. (m)": u["Invert R.L. (m)"],
        "Downstream R.L. (m)": d["Invert R.L. (m)"],
        "Drop ΔZ (m)": round(u["Invert R.L. (m)"] - d["Invert R.L. (m)"], 4),
        "Velocity (m/s)": round(velocity, 3),
        "Head Loss hf (m)": round(seg_hf, 4),
    })

conduits_df = pd.DataFrame(conduits_data)

# ---------------------------------------------------------
# Header & Live KPI Verification Cards
# ---------------------------------------------------------
st.title("Carbon Captains — SewerGEMS Hydraulic Verification Dashboard")
st.caption("7-Stage Horizontal Flue Gas Carbon Capture System | Longitudinal Profile, R.L. & HGL Verification")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Elevation Drop (ΔZ)", f"{total_drop:.3f} m", f"Slope: {slope_label}")
c2.metric("Flow Velocity (v)", f"{velocity:.2f} m/s", "Self-cleansing" if velocity >= 0.6 else "Low velocity")
c3.metric("Total Head Loss (hf)", f"{total_hf:.4f} m", f"f = {friction_f:.3f}")
c4.metric("Gravity Flow Status", "CONTINUOUS" if total_drop > 0 else "ADVERSE", "No pooling pockets")

# ---------------------------------------------------------
# Interactive Plotly Longitudinal Profile
# ---------------------------------------------------------
fig = go.Figure()

# Pipe Invert Line
fig.add_trace(go.Scatter(
    x=nodes_df["Station (m)"],
    y=nodes_df["Invert R.L. (m)"],
    mode="lines+markers",
    name="Pipe Invert (R.L.)",
    line=dict(color="#1E293B", width=3),
    marker=dict(size=9, color="#0F172A"),
    customdata=nodes_df[["Node ID", "Stage Name", "Velocity (m/s)", "Cumulative Head Loss (m)"]],
    hovertemplate=(
        "<b>%{customdata[0]} — %{customdata[1]}</b><br>"
        "Station: %{x:.2f} m<br>"
        "Invert R.L.: %{y:.4f} m<br>"
        "Velocity: %{customdata[2]:.3f} m/s<br>"
        "Head Loss: %{customdata[3]:.4f} m<extra></extra>"
    ),
))

# Pipe Crown Line
fig.add_trace(go.Scatter(
    x=nodes_df["Station (m)"],
    y=nodes_df["Crown R.L. (m)"],
    mode="lines",
    name="Pipe Crown",
    line=dict(color="#64748B", width=2, dash="dash"),
    fill="tonexty",
    fillcolor="rgba(148, 163, 184, 0.18)",
    hovertemplate="Station: %{x:.2f} m<br>Crown R.L.: %{y:.4f} m<extra></extra>",
))

# Hydraulic Grade Line (HGL)
fig.add_trace(go.Scatter(
    x=nodes_df["Station (m)"],
    y=nodes_df["HGL (m)"],
    mode="lines+markers",
    name="Hydraulic Grade Line (HGL)",
    line=dict(color="#0284C7", width=3),
    marker=dict(size=7, symbol="diamond", color="#0284C7"),
    hovertemplate="Station: %{x:.2f} m<br>HGL: %{y:.4f} m<extra></extra>",
))

# Annotate Node IDs cleanly above crown
for _, row in nodes_df.iterrows():
    fig.add_annotation(
        x=row["Station (m)"],
        y=row["HGL (m)"],
        text=row["Node ID"],
        showarrow=True,
        arrowhead=0,
        ax=0,
        ay=-24,
        font=dict(size=11, color="#0F172A"),
    )

fig.update_layout(
    title="Longitudinal Profile — Invert R.L., Pipe Crown & HGL",
    xaxis_title="Horizontal Distance / Chainage (m)",
    yaxis_title="Elevation / Reduced Level (m)",
    hovermode="closest",
    height=460,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    margin=dict(l=40, r=20, t=60, b=40),
)

st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------
# Tabbed SewerGEMS-Style FlexTables + CSV Export
# ---------------------------------------------------------
tab_nodes, tab_conduits = st.tabs(["Nodes FlexTable (Manholes / Stages)", "Conduits FlexTable (Pipes)"])

with tab_nodes:
    st.dataframe(nodes_df, use_container_width=True, hide_index=True)
    st.download_button(
        label="Export Nodes FlexTable (CSV)",
        data=nodes_df.to_csv(index=False).encode("utf-8"),
        file_name="carbon_captains_nodes_flextable.csv",
        mime="text/csv",
    )

with tab_conduits:
    st.dataframe(conduits_df, use_container_width=True, hide_index=True)
    st.download_button(
        label="Export Conduits FlexTable (CSV)",
        data=conduits_df.to_csv(index=False).encode("utf-8"),
        file_name="carbon_captains_conduits_flextable.csv",
        mime="text/csv",
    )
