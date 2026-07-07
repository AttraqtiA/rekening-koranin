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

    for r in rows:
        tanggal = r.get("Tanggal", "")
        year = r.get("Year", "Unknown")
        if tanggal and year != "Unknown" and len(tanggal) <= 5:
            r["Tanggal"] = f"{tanggal}/{year}"

    rows.sort(key=lambda x: (
        int(x.get("Year")) if x.get("Year", "Unknown").isdigit() else 9999,
        *parse_date(x.get("Tanggal", ""))
    ))

    dataframe = pd.DataFrame(rows)
    
    csv_df = dataframe.drop(columns=["Year"], errors="ignore") if "Year" in dataframe.columns else dataframe
    csv_df.to_csv(csv_path, index=False)
    
    with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
        if "Year" in dataframe.columns and not dataframe.empty:
            for year, group in dataframe.groupby("Year", sort=False):
                sheet_name = str(year)
                if not sheet_name or sheet_name == "Unknown":
                    sheet_name = "Data"
                group_clean = group.drop(columns=["Year"], errors="ignore")
                group_clean.to_excel(writer, sheet_name=sheet_name, index=False)
        else:
            csv_df.to_excel(writer, sheet_name="Data", index=False)

    return len(rows), csv_path, xlsx_path

