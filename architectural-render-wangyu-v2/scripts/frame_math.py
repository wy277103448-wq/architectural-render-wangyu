"""Projection of a centered crop, including the original 2D camera shift."""
import math


def projection(camera, w, h, scale=1.0, center=(0, 0)):
    # Horizontal sensor fit uses output width as the shift unit on both axes.
    target = w / h
    source = camera.get('frame_source_aspect') or target
    if not math.isfinite(source) or source <= 0:
        raise ValueError('Invalid original viewport aspect')
    crop = max(1.0, source / target)
    if camera['perspective']:
        ortho = None
        lens = 18.0 / math.tan(math.radians(camera['fov']) / 2)
        lens *= crop / ((source if camera['isheight'] else 1.0) * scale)
    else:
        ortho = camera['h'] * source / crop
        lens = 50.0
    unit = 0.5 * crop / scale
    return ortho, lens, unit * center[0], unit * center[1] / source
