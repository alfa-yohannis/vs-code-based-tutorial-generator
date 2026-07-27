"""Window layout helpers (9:16 portrait, pinned to the right monitor edge)."""
import time

from . import xdo
from .config import MONITOR_RIGHT_EDGE


def setup_portrait(wid, w=576, h=1024, right_edge=MONITOR_RIGHT_EDGE,
                   close_sidebar=True):
    """Resize to an exact 9:16 box and pin its right edge to `right_edge`.

    576x1024 is exact 9:16 and fits under the KDE Plasma panel (work area is
    1032px tall). For true 1080 height, hide the panel or use VS Code fullscreen.
    """
    xdo.activate(wid); time.sleep(0.3)
    if close_sidebar:
        xdo.key("ctrl+1"); time.sleep(0.1)
        xdo.key("ctrl+b"); time.sleep(0.3)      # toggle the side bar off
    xdo.windowsize(wid, w, h)
    xdo.windowmove(wid, right_edge - w, 0)
    time.sleep(0.4)
    g = xdo.getgeometry(wid)
    print(f"window: {g['w']}x{g['h']} +{g['x']}+{g['y']}  "
          f"aspect={g['w'] / g['h']:.4f} (9:16=0.5625)  right={g['x'] + g['w']}")
    return g
