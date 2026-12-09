"""RapidOCR 封装：扫描版 PDF / 图片页的文字识别。"""
from __future__ import annotations

import logging
import os
import threading

_engine = None
_engine_lock = threading.Lock()
_orig_stdout = None


def get_engine():
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                os.environ.setdefault("OMP_NUM_THREADS", "4")
                logging.getLogger().setLevel(logging.ERROR)
                from rapidocr_onnxruntime import RapidOCR  # 延迟导入，启动更快
                _engine = RapidOCR()
    return _engine


def ocr_lines(image_path: str) -> list[dict]:
    """返回按阅读顺序的行：[{text, x, y, w, h, conf}]"""
    engine = get_engine()
    result, _elapse = engine(image_path)
    items = []
    if not result:
        return items
    for entry in result:
        try:
            box, text, score = entry[0], entry[1], entry[2]
        except Exception:
            continue
        text = (text or "").strip()
        if not text:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        items.append({
            "text": text,
            "x": min(xs),
            "y": min(ys),
            "x1": max(xs),
            "y1": max(ys),
            "w": max(xs) - min(xs),
            "h": max(ys) - min(ys),
            "conf": float(score),
        })
    items.sort(key=lambda d: (d["y"], d["x"]))

    # 合并同一行被切碎的识别框
    lines: list[dict] = []
    for it in items:
        placed = False
        for ln in lines:
            cy = (it["y"] + it["y1"]) / 2
            lcy = (ln["y"] + ln["y1"]) / 2
            if abs(cy - lcy) < max(it["h"], ln["h"]) * 0.55:
                ln["parts"].append(it)
                ln["y"] = min(ln["y"], it["y"])
                ln["y1"] = max(ln["y1"], it["y1"])
                ln["x1"] = max(ln["x1"], it["x1"])
                ln["x"] = min(ln["x"], it["x"])
                placed = True
                break
        if not placed:
            lines.append({
                "parts": [it], "x": it["x"], "y": it["y"],
                "x1": it["x1"], "y1": it["y1"], "h": it["h"],
            })
    out = []
    for ln in lines:
        ln["parts"].sort(key=lambda d: d["x"])
        text = " ".join(p["text"] for p in ln["parts"])
        out.append({
            "text": text, "x": ln["x"], "y": ln["y"],
            "w": ln["x1"] - ln["x"], "h": max(1.0, ln["y1"] - ln["y"]),
        })
    out.sort(key=lambda d: (d["y"], d["x"]))
    return out
