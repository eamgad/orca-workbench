"""Where the main window opens, and how it remembers where it was left.

The window used to open at a fixed 1400x900, which on a small laptop or a
scaled display ran off the edge of the screen. It now opens at about 50% of the
area of the screen it actually opens on, centred there, and never smaller than
a size where the panes stop fitting. The size and position it is left at are
stored and used next time, clamped back onto whatever screen it opens on.

No Qt widgets here: the arithmetic takes QRect values and gives a QRect back, so
it can be tested without a display.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QGuiApplication, QScreen

# Below this the input pane, the log and the table stop fitting side by side.
MIN_WIDTH = 900
MIN_HEIGHT = 640

# Of the available area, which excludes the taskbar and any dock.
DEFAULT_FRACTION = 0.50


def _clamp(value: int, low: int, high: int) -> int:
    if high < low:
        return low
    return max(low, min(high, value))


def startup_geometry(
    available: QRect,
    saved_size: QSize | None = None,
    saved_position: QPoint | None = None,
    fraction: float = DEFAULT_FRACTION,
) -> QRect:
    """The rectangle the window should take on a screen with this available area.

    * No saved size: about 50% of the available area, never below the minimum
      and never bigger than the screen.
    * A saved size: that size, clamped the same way, so a window left on a big
      monitor still fits a small one.
    * A saved position: kept if the window would still be fully on the screen,
      otherwise pulled back inside it. Without one, the window is centred.
    """
    area = QRect(available)
    if area.width() <= 0 or area.height() <= 0:
        return QRect(0, 0, MIN_WIDTH, MIN_HEIGHT)

    if saved_size is not None and saved_size.width() > 0 and saved_size.height() > 0:
        width, height = saved_size.width(), saved_size.height()
    else:
        width = int(area.width() * fraction)
        height = int(area.height() * fraction)

    # The minimum is a floor, but the screen itself is a hard ceiling: on a
    # display smaller than the minimum the window fills it rather than hanging
    # off the edge.
    width = min(max(width, MIN_WIDTH), area.width())
    height = min(max(height, MIN_HEIGHT), area.height())

    if saved_position is not None:
        x = _clamp(saved_position.x(), area.left(), area.right() - width + 1)
        y = _clamp(saved_position.y(), area.top(), area.bottom() - height + 1)
    else:
        x = area.left() + (area.width() - width) // 2
        y = area.top() + (area.height() - height) // 2
    return QRect(x, y, width, height)


def screen_for(position: QPoint | None) -> QScreen | None:
    """The screen holding this point, else the primary screen."""
    if position is not None:
        screen = QGuiApplication.screenAt(position)
        if screen is not None:
            return screen
    return QGuiApplication.primaryScreen()


def place_window(window, saved_size: QSize | None = None,
                 saved_position: QPoint | None = None) -> QRect:
    """Size and centre (or restore) the window on the screen it belongs to."""
    screen = screen_for(saved_position)
    if screen is None:
        return window.geometry()
    rect = startup_geometry(screen.availableGeometry(), saved_size, saved_position)
    window.setGeometry(rect)
    return rect


def remembered_size(window) -> QSize:
    """The size to store: the normal one, even if the window is maximised now."""
    normal = window.normalGeometry()
    if normal.isValid() and normal.width() > 0:
        return normal.size()
    return window.size()


def remembered_position(window) -> QPoint:
    normal = window.normalGeometry()
    if normal.isValid() and normal.width() > 0:
        return normal.topLeft()
    return window.pos()
