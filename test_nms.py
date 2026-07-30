def dedupe(boxes):
    filtered = []
    for box in boxes:
        x1, x2 = box
        keep = True
        for f_box in filtered:
            fx1, fx2 = f_box
            intersection = max(0, min(x2, fx2) - max(x1, fx1))
            
            # Old union
            old_union = max(x2, fx2) - min(x1, fx1)
            old_iou = intersection / old_union if old_union > 0 else 0
            
            # New union
            new_union = (x2 - x1) + (fx2 - fx1) - intersection
            new_iou = intersection / new_union if new_union > 0 else 0
            
            print(f"Comparing {box} with {f_box}: Old IoU={old_iou:.2f}, New IoU={new_iou:.2f}")
            if new_iou > 0.5:
                keep = False
                break
        if keep:
            filtered.append(box)
    return filtered

dedupe([(0, 100), (10, 110), (0, 100), (50, 150)])
