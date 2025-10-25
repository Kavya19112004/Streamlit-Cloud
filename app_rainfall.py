import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
import re

st.set_page_config(page_title="Samarth — Rainfall Q&A (IMD)", layout="wide")
st.title("Project Samarth — Rainfall Q&A (IMD)")

CSV_PATH = "Sub_Division_IMD_2017.csv"

@st.cache_data
def load_rainfall(csv_path):
    
    df = pd.read_csv(csv_path, low_memory=False)
    return df

try:
    rain_raw = load_rainfall(CSV_PATH)
except Exception as e:
    st.error(f"Could not load CSV at `{CSV_PATH}`. Error: {e}")
    st.stop()

st.sidebar.header("Dataset provenance")
st.sidebar.write("Source file (local):")
st.sidebar.code(CSV_PATH)
st.sidebar.caption("If you used the data.gov.in IMD resource page, mention that link in your submission.")

st.write("**Loaded columns:**", list(rain_raw.columns))

df = rain_raw.copy()

col_lower = [c.lower() for c in df.columns]

year_col = None
for c in df.columns:
    if c.lower() in ("year", "yr"):
        year_col = c
        break
if year_col is None:
   
    for c in df.columns:
        if 'year' in c.lower():
            year_col = c
            break

subdiv_col = None
for c in df.columns:
    if any(k in c.lower() for k in ['subdivision','sub-division','sub division','state','region','subdivision']):
        subdiv_col = c
        break

month_names = ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec']
monthly_cols = [c for c in df.columns if any(m in c.lower() for m in month_names)]

annual_cols = [c for c in df.columns if 'annual' in c.lower() or 'annual total' in c.lower() or 'annualrain' in c.lower()]

st.markdown("**Detected fields:**")
st.write({
    "year_col": year_col,
    "subdivision_col (guessed)": subdiv_col,
    "monthly_cols_count": len(monthly_cols),
    "annual_cols_found": annual_cols[:3]
})

norm_rows = []

if len(annual_cols)>0:
    
    ann = annual_cols[0]
    for _, r in df.iterrows():
        state = r[subdiv_col] if subdiv_col else "Unknown"
        year = r[year_col] if year_col else np.nan
        try:
            val = float(r[ann])
        except:
            val = np.nan
        norm_rows.append({"State": str(state).strip().title(), "Year": int(year), "Annual_Rain_mm": val})
else:
    
    if monthly_cols:
        for _, r in df.iterrows():
            state = r[subdiv_col] if subdiv_col else "Unknown"
            year = r[year_col] if year_col else np.nan
            vals = []
            for m in monthly_cols:
                try:
                    vals.append(float(r[m]))
                except:
                    vals.append(np.nan)
            # sum of monthly values -> total annual rainfall (ignoring NaNs)
            annual = np.nansum(vals)
            norm_rows.append({"State": str(state).strip().title(), "Year": int(year), "Annual_Rain_mm": annual})
    else:
        st.error("Could not find monthly or annual columns in the CSV automatically. Inspect the loaded columns and adjust the script.")
        st.stop()

norm_df = pd.DataFrame(norm_rows).dropna(subset=['Year']).reset_index(drop=True)

st.sidebar.header("Aggregation options")
agg_level = st.sidebar.selectbox("Aggregate by", options=["State (as-is)", "Subdivision (as-is)"])

available_regions = sorted(norm_df['State'].unique())[:200]
sel_region = st.sidebar.multiselect("Pick up to 2 regions to compare (or leave empty)", options=available_regions, max_selections=2)

st.subheader("Ask rainfall questions (examples below).")
st.markdown("""
Examples:
- `Compare average annual rainfall in Maharashtra and Karnataka for the last 5 years`  
- `Show rainfall trend for Tamil Nadu from 2010 to 2017`  
- `What was average rainfall in Kerala in 2015`  
Type your question below and press Enter.
""")

q = st.text_input("Your natural language question here:")

def parse_states_from_text(text):
    
    found = []
    for reg in available_regions:
        if reg.lower() in text.lower():
            found.append(reg)
    return list(dict.fromkeys(found))  

def parse_years_from_text(text):
    years = re.findall(r'(19|20)\d{2}', text)
    years = [int(y) for y in years]
    if len(years)==2:
        return min(years), max(years)
    if len(years)==1:
        return years[0], years[0]
    
    m = re.search(r'last\s+(\d+)\s+years', text.lower())
    if m:
        n = int(m.group(1))
        max_year = int(norm_df['Year'].max())
        return max_year - n + 1, max_year
    return None, None

def answer_rainfall_question(q_text):
    ql = q_text.lower()
    states = parse_states_from_text(q_text)
    y0, y1 = parse_years_from_text(q_text)
    if not states:
        return "Could not detect any region names in your question. Try including exact region names as seen in the detected fields list above.", None
    if y0 is None:
        
        maxy = int(norm_df['Year'].max())
        y0, y1 = maxy - 4, maxy

    dff = norm_df[(norm_df['Year']>=y0) & (norm_df['Year']<=y1) & (norm_df['State'].isin(states))]
    if dff.empty:
        return f"No data found for {states} between {y0}-{y1}.", None

    
    avg = dff.groupby('State')['Annual_Rain_mm'].mean().round(2).reset_index().sort_values('Annual_Rain_mm', ascending=False)
    
    chart_df = dff.pivot(index='Year', columns='State', values='Annual_Rain_mm')
    
    lines = []
    lines.append(f"Average annual rainfall ({y0}-{y1}):")
    for _, r in avg.iterrows():
        lines.append(f"- {r['State']}: {r['Annual_Rain_mm']} mm (mean)")
    return {"summary": "\n".join(lines), "avg_table": avg, "chart_df": chart_df, "years": (y0,y1)}

if q:
    result = answer_rainfall_question(q)
    if isinstance(result, tuple) and result[0]:
        st.warning(result[0])
    elif isinstance(result, dict):
        st.subheader("Summary")
        st.text(result['summary'])
        st.subheader("Average table")
        st.dataframe(result['avg_table'])
        st.subheader("Trend chart")
        fig, ax = plt.subplots(figsize=(8,4))
        result['chart_df'].plot(ax=ax, marker='o')
        ax.set_ylabel("Annual rainfall (mm)")
        ax.grid(True, linestyle=':', alpha=0.6)
        st.pyplot(fig)
        st.markdown(f"**Provenance:** Local CSV file: `{CSV_PATH}` (original source: IMD via data.gov.in)")
    else:
        st.info(result)

st.markdown("---")
st.caption("Prototype notes: This app uses only the IMD rainfall CSV you downloaded. To answer crop + correlation questions, attach the crop production CSV (district-wise) and extend the app to load it and perform joins on State/District and Year.")
