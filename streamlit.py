import streamlit as st
import subprocess
import os
import json
import pandas as pd


def present_data_opt1(data):
    st.header("🔍 Extraction Results")

# --- Top Level Metrics ---
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Fields Found", len(data.keys()))
    with col2:
        # Example: If your JSON has a 'confidence' field
        st.metric("Model Confidence", f"{data.get('confidence', 95)}%")
    with col3:
        st.metric("Processing Time", "2.4s")

# --- Organized Tabs ---
    tab1, tab2, tab3 = st.tabs(["📊 Data Summary", "📋 Detailed View", "📄 Raw JSON"])

    with tab1:
        st.subheader("Key Information")
        # Display important keys in a nice grid
        for key, value in data.items():
            if isinstance(value, (str, int, float)) and key != "raw_content":
                st.write(f"**{key.replace('_', ' ').title()}:** {value}")

    with tab2:
        # If your JSON contains lists, a DataFrame is much cleaner
        if "items" in data:
            df = pd.DataFrame(data["items"])
            st.dataframe(df, use_container_width=True)
        else:
            st.info("No list-based data to display as a table.")

    with tab3:
        st.json(data)


def present_data_opt2(data):
    with st.container(border=True):
        st.subheader("General Information")
        c1, c2 = st.columns(2)
        c1.text_input("Entity Name", data.get("entity_name", "N/A"), disabled=True)
        c2.text_input("Date Extracted", data.get("date", "N/A"), disabled=True)

        st.text_area("Summary/Description", data.get("summary", ""), height=100, disabled=True)


def present_data_opt3(data):
    st.divider()

    # --- Section 1: Top Level Info ---
    st.subheader(f"📌 {data.get('title', 'N/A')}")
    st.caption(f"Code: {data.get('code', 'N/A')} | Source: {data.get('fundingSourceCode', 'N/A')}")

    # --- Section 2: Key Metrics ---
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Min Funding", f"€{data.get('minFundingAmount', 0):,}")
    m2.metric("Max Funding", f"€{data.get('maxFundingAmount', 0):,}")
    m3.metric("Max Requests/AFM", data.get("maxRequestPerAFM", 1))

    # Calculate support rate range
    rates = [r.get("percentage") for r in data.get("supportRates", [])]
    rate_str = f"{min(rates)}% - {max(rates)}%" if rates else "N/A"
    m4.metric("Support Rate", rate_str)

    # --- Section 3: Visualizations ---
    tab1, tab2, tab3, tab4 = st.tabs(["📊 Expense Analytics", "🗺️ Eligibility", "📜 Full Details", "🛠️ Raw JSON"])

    with tab1:
        st.write("### Expense Distribution by Category")
        expenses_df = pd.DataFrame(data.get("expenses", []))

        if not expenses_df.empty:
            # Count expenses per category
            cat_counts = expenses_df["category"].value_counts().reset_index()
            cat_counts.columns = ["Category", "Count"]

            st.bar_chart(data=cat_counts, x="Category", y="Count", color="#ff4b4b")

            st.write("### Detailed Expense List")
            st.dataframe(
                expenses_df[["category", "subcategory", "maxAmount"]],
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("No expense data found.")

    with tab2:
        col_a, col_b = st.columns(2)
        with col_a:
            st.write("**Eligible Regions**")
            st.write(", ".join(data.get("regionCodes", [])))
        with col_b:
            st.write("**Company Sizes**")
            for size in data.get("companySizeCodes", []):
                st.markdown(f"- {size}")

        st.divider()
        st.write(f"**Submission Period:** {data.get('startOfSubmissionText', 'N/A')} — {data.get('endOfSubmissionText', 'N/A')}")

    with tab3:
        st.write("**Program Description**")
        st.info(data.get("description", "No description available."))

        with st.expander("Show KAD Codes"):
            st.write(data.get("kadCodes", []))

        with st.expander("Applicable Laws"):
            for law in data.get("laws", []):
                st.write(f"• {law.get('lawCode')}")

    with tab4:
        st.json(data)

    # --- Download Button ---
    st.divider()
    st.download_button(
        label="📩 Download Extracted Data (JSON)",
        data=json.dumps(data, indent=4, ensure_ascii=False),
        file_name="extracted_data.json",
        mime="application/json",
        use_container_width=True
    )

# Page styling
st.set_page_config(page_title="PDF to JSON Extractor", page_icon="📝")

st.title("📄 ESPA funding extractor")
st.write("Upload an ESPA PDF file.")

# 1. File Uploader
uploaded_file = st.file_uploader("Choose a PDF file", type="pdf")

if uploaded_file is not None:
    # Define temporary file names
    input_filename = "main_challenge.pdf"
    output_filename = "streamlit_output.json"

    # Save the uploaded file to disk so the script can read it
    with open(input_filename, "wb") as f:
        f.write(uploaded_file.getbuffer())

    # 2. Trigger the extraction
    if st.button("Start Extraction"):
        with st.spinner("Processing... Be patient."):
            try:
                # Run the command exactly as you provided
                # subprocess.run is synchronous and will wait until finished
                result = subprocess.run([
                    "python", "espa_extractor_gemini_pdf.py",
                    "--input", input_filename,
                    "--output", output_filename
                ], capture_output=True, text=True)

                # Check if the script executed successfully
                if result.returncode == 0:
                    if os.path.exists(output_filename):
                        # Read the JSON file created by your script
                        with open(output_filename, "r") as f:
                            data = json.load(f)

                        st.success("Extraction complete!")

                        # 3. Preview and Download
                        # st.json(data)
                        # present_data_opt1(data)
                        # present_data_opt2(data)
                        present_data_opt3(data)
                    else:
                        st.error("Error: The script finished but no JSON file was created.")
                else:
                    st.error("The script encountered an error:")
                    st.code(result.stderr)

            except Exception as e:
                st.error(f"An unexpected error occurred: {e}")

            finally:
                # 4. Cleanup
                if os.path.exists(input_filename):
                    # os.remove(input_filename)
                    pass
                if os.path.exists(output_filename):
                    # os.remove(output_filename)
                    pass
