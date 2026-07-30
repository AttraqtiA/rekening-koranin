from pathlib import Path

import pandas as pd


def parse_date(date_str: str) -> tuple[int, int]:
    try:
        parts = date_str.split('/')
        if len(parts) >= 2:
            return (int(parts[1]), int(parts[0]))
    except:
        pass
    return (99, 99)

def write_exports(rows: list[dict[str, str]], csv_path: Path, xlsx_path: Path) -> tuple[int, Path, Path]:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)
    import re
    year_pattern = re.compile(r"\b(201\d|202\d|203\d)\b")

    for r in rows:
        # Find the date column
        date_col = None
        for k in r.keys():
            if "tanggal" in k.lower() or "date" in k.lower():
                date_col = k
                break
        
        if date_col:
            date_val = str(r.get(date_col, ""))
            year = r.get("Year", "Unknown")
            
            # Extract year from the row's date value if present
            ymatch = year_pattern.search(date_val)
            if ymatch:
                year = ymatch.group(1)
                r["Year"] = year
                
            # If date is short (e.g. 05/03) and we know the year, append it
            if date_val and year != "Unknown" and len(date_val) <= 5 and "/" in date_val:
                r[date_col] = f"{date_val}/{year}"

    rows.sort(key=lambda x: (
        x.get("Bank", "Unknown"),
        int(x.get("Year")) if x.get("Year", "Unknown").isdigit() else 9999,
        *parse_date(next((x[k] for k in x if "tanggal" in k.lower() or "date" in k.lower()), ""))
    ))
    
    dataframe = pd.DataFrame(rows)
    if "Year" in dataframe.columns and "Bank" in dataframe.columns:
        dataframe["SheetKey"] = dataframe.apply(
            lambda row: f"{row.get('Bank', 'Unknown')} {row.get('Year', 'Unknown')}".replace("Unknown", "").strip(), axis=1
        )
        # If both were Unknown, the above makes it empty. Default to "Data"
        dataframe["SheetKey"] = dataframe["SheetKey"].replace("", "Data")
        
    csv_df = dataframe.drop(columns=["Year", "SheetKey"], errors="ignore")
    csv_df.to_csv(csv_path, index=False)
    
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        if "SheetKey" in dataframe.columns and not dataframe.empty:
            for key, group in dataframe.groupby("SheetKey", sort=False):
                sheet_name = str(key)[:31]
                if not sheet_name:
                    sheet_name = "Data"
                group_clean = group.drop(columns=["Year", "SheetKey"], errors="ignore")
                group_clean.to_excel(writer, sheet_name=sheet_name, index=False)
        else:
            csv_df.to_excel(writer, sheet_name="Data", index=False)

    return len(rows), csv_path, xlsx_path

