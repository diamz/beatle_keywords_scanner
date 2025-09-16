import streamlit as st
import pandas as pd
import json
import re

# --------------------------
# Utility functions
# --------------------------

def is_in_text(keyword: str, text: str) -> bool:
    """Case-insensitive check if keyword is in text (raw or cleaned)."""
    if not isinstance(keyword, str) or not isinstance(text, str):
        return False
    k = keyword.lower()
    t = text.lower()
    k_clean = re.sub(r"[\W_]+", "", k)
    t_clean = re.sub(r"[\W_]+", "", t)
    return (k in t) or (k_clean in t_clean)

def extract_all_names_descriptions(schemas):
    """Collect all 'name' and 'description' values from schema dicts/lists."""
    names, descs = [], []
    if not isinstance(schemas, list):
        return names, descs

    def collect(node):
        if isinstance(node, dict):
            if "name" in node:
                names.append(str(node["name"]))
            if "description" in node:
                descs.append(str(node["description"]))

    for s in schemas:
        if isinstance(s, dict) and "@graph" in s and isinstance(s["@graph"], list):
            for node in s["@graph"]:
                collect(node)
        else:
            collect(s)
    return names, descs

def safe_json_load(x, fallback):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except Exception:
            return fallback
    return x if isinstance(x, (list, dict)) else fallback

# --------------------------
# Streamlit app
# --------------------------

st.set_page_config(page_title="Beetle Keyword Scanner", layout="wide")
st.title("🐞🧩 Beetle Keyword Scanner")

st.write("Upload two files:")
st.markdown("""
1️⃣ **Crawl data** (CSV/XLSX with columns like `url`, `title`, `meta_description`, `text`, `headings`, `images`, `schemas`)  
2️⃣ **Keywords file** (CSV/XLSX with columns `url`, `keywords`)
""")

# File uploaders
file1 = st.file_uploader("Upload Crawl Data", type=["csv", "xlsx"])
file2 = st.file_uploader("Upload Keywords File", type=["csv", "xlsx"])

if file1 and file2:
    # Load crawl file
    dfcrawl = pd.read_csv(file1) if file1.name.endswith(".csv") else pd.read_excel(file1)
    # Load keywords file
    df_keywords = pd.read_csv(file2) if file2.name.endswith(".csv") else pd.read_excel(file2)

    # Preview
    st.subheader("📂 Preview: Crawl Data")
    st.write(dfcrawl.head())
    st.subheader("📂 Preview: Keywords Data")
    st.write(df_keywords.head())

    # Clean keywords file
    df_keywords = df_keywords.dropna(how="all").drop(columns=["vol"], errors="ignore")
    if "url" in df_keywords.columns:
        df_keywords["url"] = df_keywords["url"].ffill()
    else:
        st.error("❌ Keywords file must contain a 'url' column")
        st.stop()

    if "keywords" not in df_keywords.columns:
        st.error("❌ Keywords file must contain a 'keywords' column")
        st.stop()

    urls_and_keywords = (
        df_keywords.groupby("url")["keywords"]
        .apply(lambda x: list(set(x.dropna())))
        .to_dict()
    )

    # Filter crawl data
    if "url" not in dfcrawl.columns:
        st.error("❌ Crawl data must contain a 'url' column")
        st.stop()

    df = dfcrawl[dfcrawl["url"].isin(urls_and_keywords.keys())].reset_index(drop=True)
    if df.empty:
        st.warning("⚠️ No matching URLs found between crawl data and keywords file")
        st.stop()

    # Final results
    final_tab_columns = [
        "URL","Term","Meta Title","Meta Description","Text",
        "H1","H2","Images","Schema Names","Schema Descriptions"
    ]
    final_tab = pd.DataFrame(columns=final_tab_columns)

    for _, row in df.iterrows():
        url = row.get("url", "")
        keywords_list = row.get("keywords", urls_and_keywords.get(url, []))
        meta_title = row.get("title", "") or ""
        meta_description = row.get("meta_description", "") or ""
        text = row.get("text", "") or ""

        # Safe parse fields
        headings = safe_json_load(row.get("headings", {}), {})
        h1 = headings.get("h1", []) if isinstance(headings, dict) else []
        h2 = headings.get("h2", []) if isinstance(headings, dict) else []
        images = safe_json_load(row.get("images", []), [])
        schemas = safe_json_load(row.get("schemas", []), [])
        sc_names, sc_descs = extract_all_names_descriptions(schemas)

        # Build keyword matches
        df1 = pd.DataFrame(columns=final_tab_columns)
        for t, term in enumerate(keywords_list):
            df1.loc[t, "URL"] = url
            df1.loc[t, "Term"] = term
            df1.loc[t, "Meta Title"] = is_in_text(term, meta_title)
            df1.loc[t, "Meta Description"] = is_in_text(term, meta_description)
            df1.loc[t, "Text"] = is_in_text(term, text)
            df1.loc[t, "H1"] = any(is_in_text(term, h) for h in h1)
            df1.loc[t, "H2"] = any(is_in_text(term, h) for h in h2)
            df1.loc[t, "Images"] = any(
                is_in_text(term, img.get("alt", "")) for img in images if isinstance(img, dict)
            )
            df1.loc[t, "Schema Names"] = any(is_in_text(term, sc) for sc in sc_names)
            df1.loc[t, "Schema Descriptions"] = any(is_in_text(term, sc) for sc in sc_descs)
        final_tab = pd.concat([final_tab, df1], ignore_index=True)

    # Convert booleans to 1/0
    bool_cols = [c for c in final_tab.columns if c not in ("URL","Term")]
    final_tab[bool_cols] = final_tab[bool_cols].astype(int)

    # Show results
    st.subheader("🔎 Matched Keywords")
    st.dataframe(final_tab)

    # Downloads
    csv = final_tab.to_csv(index=False).encode("utf-8")
    st.download_button("💾 Download as CSV", data=csv, file_name="matched_keywords.csv", mime="text/csv")

    excel_file = "matched_keywords.xlsx"
    with pd.ExcelWriter(excel_file, engine="openpyxl") as writer:
        final_tab.to_excel(writer, index=False)
    with open(excel_file, "rb") as f:
        st.download_button("📊 Download as Excel", data=f, file_name="matched_keywords.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

