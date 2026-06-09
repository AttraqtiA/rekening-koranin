# Runtime Models

The application expects these inference-only weights:

```text
models/
├── stage1_table_detector.pt
└── stage2_structure_detector.pt
```

Current local mapping:

- `stage1_table_detector.pt` -> `trained_model/models/table_detector_stage1/weights/best.pt`
- `stage2_structure_detector.pt` -> `trained_model/models/structure_detector/weights/best.pt`

Stage 1 class mapping:

- `0 = table`

Stage 2 class mapping:

- `0 = column`
- `1 = row`

Do not place training notebooks or datasets in the runtime image. Docker Compose mounts only the two concrete weight files into the API and worker containers.
