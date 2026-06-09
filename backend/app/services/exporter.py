from pathlib import Path

import pandas as pd


def write_exports(rows: list[dict[str, str]], csv_path: Path, xlsx_path: Path) -> tuple[int, Path, Path]:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    xlsx_path.parent.mkdir(parents=True, exist_ok=True)

    dataframe = pd.DataFrame(rows)
    dataframe.to_csv(csv_path, index=False)
    dataframe.to_excel(xlsx_path, index=False, engine="openpyxl")
    return len(dataframe.index), csv_path, xlsx_path

