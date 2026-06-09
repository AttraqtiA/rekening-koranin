from pathlib import Path


REQUIRED_MODELS = {
    "stage1_table_detector.pt": "table detector",
    "stage2_structure_detector.pt": "structure detector",
}


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    model_dir = root / "models"
    missing: list[str] = []

    for filename, label in REQUIRED_MODELS.items():
        path = model_dir / filename
        if not path.exists():
            missing.append(f"{filename} ({label})")
            continue
        target = path.resolve()
        print(f"{filename}: {target}")

    if missing:
        print("Missing required models:")
        for item in missing:
            print(f"- {item}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

