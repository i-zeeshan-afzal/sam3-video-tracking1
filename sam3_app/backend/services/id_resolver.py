"""
IoU-based ID resolution for cross-chunk object matching.
"""

import numpy as np
from typing import List, Dict, Tuple


def compute_iou(box1: List[float], box2: List[float]) -> float:
    """
    Compute IoU between two boxes in xywh format (relative coordinates 0-1).

    Args:
        box1, box2: [x, y, w, h] where x,y is top-left corner

    Returns:
        IoU score (0-1)
    """
    x1, y1, w1, h1 = box1
    x2, y2, w2, h2 = box2

    # Convert to x1, y1, x2, y2 format
    box1_x1, box1_y1 = x1, y1
    box1_x2, box1_y2 = x1 + w1, y1 + h1
    box2_x1, box2_y1 = x2, y2
    box2_x2, box2_y2 = x2 + w2, y2 + h2

    # Compute intersection
    inter_x1 = max(box1_x1, box2_x1)
    inter_y1 = max(box1_y1, box2_y1)
    inter_x2 = min(box1_x2, box2_x2)
    inter_y2 = min(box1_y2, box2_y2)

    if inter_x2 <= inter_x1 or inter_y2 <= inter_y1:
        return 0.0

    inter_area = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)

    # Compute union
    box1_area = w1 * h1
    box2_area = w2 * h2
    union_area = box1_area + box2_area - inter_area

    if union_area <= 0:
        return 0.0

    return inter_area / union_area


def match_detections_across_chunks(
    prev_detections: List[dict],
    curr_detections: List[dict],
    iou_threshold: float = 0.3
) -> Tuple[Dict[int, int], int]:
    """
    Match detections from previous chunk's last frame to current chunk's first frame.
    Uses greedy matching based on IoU.

    Args:
        prev_detections: List of dicts with 'global_id', 'box_xywh'
        curr_detections: List of dicts with 'local_id', 'box_xywh'
        iou_threshold: Minimum IoU to consider a match

    Returns:
        Tuple of:
        - id_mapping: dict mapping local_id -> global_id for matched objects
        - next_global_id: next available global ID for unmatched objects
    """
    if not prev_detections or not curr_detections:
        max_prev_id = max([d['global_id'] for d in prev_detections], default=-1)
        return {}, max_prev_id + 1

    # Compute IoU matrix
    iou_matrix = np.zeros((len(curr_detections), len(prev_detections)))
    for i, curr in enumerate(curr_detections):
        for j, prev in enumerate(prev_detections):
            iou_matrix[i, j] = compute_iou(curr['box_xywh'], prev['box_xywh'])

    # Greedy matching (highest IoU first)
    id_mapping = {}
    used_prev = set()
    used_curr = set()

    # Sort all pairs by IoU descending
    pairs = []
    for i in range(len(curr_detections)):
        for j in range(len(prev_detections)):
            if iou_matrix[i, j] >= iou_threshold:
                pairs.append((iou_matrix[i, j], i, j))
    pairs.sort(reverse=True)

    for iou, curr_idx, prev_idx in pairs:
        if curr_idx in used_curr or prev_idx in used_prev:
            continue
        local_id = curr_detections[curr_idx]['local_id']
        global_id = prev_detections[prev_idx]['global_id']
        id_mapping[local_id] = global_id
        used_curr.add(curr_idx)
        used_prev.add(prev_idx)

    # Find next available global ID
    max_global_id = max([d['global_id'] for d in prev_detections], default=-1)
    next_global_id = max_global_id + 1

    return id_mapping, next_global_id
