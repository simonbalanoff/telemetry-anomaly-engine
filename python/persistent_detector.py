"""Causal persistence filter for consecutive native AR(1) scores."""

import numpy as np


def complete_windows(mask, width):
    """Mark endpoints with every required input, including the oldest one."""
    mask = np.asarray(mask, dtype=bool)
    if mask.ndim != 1 or width < 1:
        raise ValueError("Expected a mask vector and positive window length")
    result = np.zeros_like(mask)
    if len(mask) >= width:
        result[width - 1 :] = np.logical_and.reduce(
            np.lib.stride_tricks.sliding_window_view(mask, width), axis=1
        )
    return result


def persistent_scores(scores):
    """Second largest of four forecast errors. NaN resets the window."""
    scores = np.asarray(scores, dtype=float)
    result = np.full_like(scores, np.nan)
    if len(scores) >= 4:
        # Pairwise min/max propagates missing scores, unlike partial sorting.
        a, b, c, d = np.lib.stride_tricks.sliding_window_view(scores, 4).T
        result[3:] = np.maximum(
            np.maximum(np.minimum(a, b), np.minimum(c, d)),
            np.minimum(np.maximum(a, b), np.maximum(c, d)),
        )
    return result


def calibrate(forecast, times, values, clean):
    """Use original order so annotation removal cannot stitch two runs together."""
    stop = np.searchsorted(times, forecast.training_end_us)
    scores = persistent_scores(forecast.scores(times[:stop], values[:stop]))
    valid = complete_windows(clean[:stop], 5) & np.isfinite(scores)
    if not valid.any():
        raise ValueError("No complete eligible training windows")
    return float(np.quantile(scores[valid], forecast.quantile)), int(valid.sum())
