"""
Box 3 Advisor dashboard — Level 3's "shows me everything" surface.

NOT YET IMPLEMENTED — build LAST, after classify.py, system_review.py,
roadmap.py, and store.py all work from plain function calls (see
docs/LEVEL3_SPEC.md section 10, step 5). A dashboard over broken logic is
worse than no dashboard.

Run with: streamlit run app.py
"""

import streamlit as st

st.set_page_config(page_title="Box 3 Advisor", layout="wide")

st.title("Box 3 Advisor")
st.caption(
    "Automates the weak-signal scan, Box 1/2/3 classification, system "
    "review, and Davenport-sequence roadmap — grounded in NYU Tandon's "
    "Global Innovation course (MG_GY_7953)."
)

st.warning(
    "Not built yet. This is a scaffold. Build order (see "
    "docs/LEVEL3_SPEC.md section 10):\n\n"
    "1. box3_advisor/llm_client.py — prove one real API call works\n"
    "2. box3_advisor/classify.py — Step 1 end to end\n"
    "3. box3_advisor/store.py — persistence\n"
    "4. box3_advisor/system_review.py + roadmap.py — Steps 2 and 3\n"
    "5. This file — wire the above into tabs/pages\n\n"
    "Intended layout once built: tabs for **New Analysis** (subject input "
    "-> classification card -> system review form -> roadmap timeline), "
    "**History** (past runs from store.py), and **About** (the "
    "Three-Box/Davenport framework primer)."
)

# TODO: tabs = st.tabs(["New Analysis", "History", "About"])
# See docs/LEVEL3_SPEC.md section 8 for the full intended page layout.
