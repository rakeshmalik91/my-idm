"""The Statistics popup: totals grid, daily-volume chart, and a live speed sparkline.

Read-only by design. Nothing here writes to the database - see
``docs/architecture/statistics.md`` for the design and its known limits.

The two charts are drawn with ``QPainter`` rather than a plotting library.
``matplotlib`` and ``numpy`` happen to be importable in this environment but are absent
from ``requirements.txt`` - they arrive transitively, which is not a contract - and
everything else in this codebase draws its own widgets the same way.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Optional, Sequence

import humanize
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from my_idm.database import Database, DownloadStats, StatsSnapshot
from my_idm.styles import Colors

log = logging.getLogger(__name__)


def _fmt_bytes(value: int) -> str:
    """Short human size for the grid: '1.2 GB'. Exact counts live in the tooltip."""
    return humanize.naturalsize(max(0, int(value)), binary=True)


def _fmt_rate(bytes_per_second: int) -> str:
    if bytes_per_second <= 0:
        return "0 B/s"
    return humanize.naturalsize(bytes_per_second, binary=True) + "/s"


class StatsChartWidget(QWidget):
    """Stacked per-day downloaded/uploaded bars, or the same two series as lines.

    Days with no activity are drawn at zero width rather than skipped: dropping them
    compresses the time axis and makes a quiet week look like a busy one.

    The line view exists because a long range flattens bars into a comb - ninety 4 px
    wide bars cannot be read, while the shape of the trend still can. Both views share
    the axis, so switching between them does not rescale the data.
    """

    AXIS_LEFT = 78
    AXIS_BOTTOM = 20
    AXIS_TOP = 8
    AXIS_RIGHT = 8

    #: The two volume views the Volumes tab toggles between, in menu order.
    CHART_KINDS = ("bar", "line")
    DEFAULT_CHART_KIND = "bar"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._days: tuple[tuple[str, DownloadStats], ...] = ()
        self._bucket = "day"
        self._cumulative = False
        self._chart_kind = self.DEFAULT_CHART_KIND
        self._hover_index: Optional[int] = None
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self._update_tooltip()

    def set_cumulative(self, cumulative: bool) -> None:
        cum = bool(cumulative)
        if self._cumulative != cum:
            self._cumulative = cum
            self._update_tooltip()
            self.update()

    def cumulative(self) -> bool:
        return self._cumulative

    def set_chart_kind(self, kind: str) -> None:
        kind = kind if kind in self.CHART_KINDS else self.DEFAULT_CHART_KIND
        if self._chart_kind != kind:
            self._chart_kind = kind
            self._update_tooltip()
            self.update()

    def chart_kind(self) -> str:
        return self._chart_kind

    def _update_tooltip(self) -> None:
        if self._bucket == "5min":
            unit = "5 minutes"
        elif self._bucket == "minute":
            unit = "minute"
        elif self._bucket == "hour":
            unit = "hour"
        elif self._bucket == "month":
            unit = "month"
        else:
            unit = "day of month"
        mode = "Cumulative volume" if self._cumulative else "Grouped"
        shape = "Lines" if self._chart_kind == "line" else "Bars"
        self.setToolTip(
            f"{shape} · {mode} by {unit}. Tracks actual bytes transferred during each interval "
            "(instead of only when downloads were added)."
        )

    def set_days(self, days: Sequence[tuple[str, DownloadStats]], bucket: str = "day") -> None:
        self._days = tuple(days)
        self._bucket = bucket if bucket in ("5min", "minute", "hour", "day", "month") else "day"
        if self._hover_index is not None and self._hover_index >= len(self._days):
            self._hover_index = None
        self._update_tooltip()
        self.update()

    def days(self):
        return self._days

    def display_days(self) -> tuple[tuple[str, DownloadStats], ...]:
        if not self._cumulative:
            return self._days
        result = []
        cum_down = 0
        cum_up = 0
        cum_count = 0
        cum_completed = 0
        for day, stats in self._days:
            cum_down += stats.downloaded
            cum_up += stats.uploaded
            cum_count += stats.count
            cum_completed += stats.completed
            result.append(
                (
                    day,
                    DownloadStats(
                        count=cum_count,
                        downloaded=cum_down,
                        uploaded=cum_up,
                        completed=cum_completed,
                    ),
                )
            )
        return tuple(result)

    def bucket(self) -> str:
        return self._bucket

    # -- hover inspection ---------------------------------------------------

    def index_at_pos(self, pos: QPointF) -> Optional[int]:
        """Return the data bucket index under *pos*, or None if outside the plot."""
        if not self._days:
            return None
        plot = self._plot_rect()
        if not plot.contains(pos):
            return None
        n = len(self._days)
        if self._chart_kind == "line":
            if n == 1:
                return 0
            step_x = plot.width() / (n - 1)
            idx = round((pos.x() - plot.left()) / step_x)
        else:
            slot = plot.width() / n
            idx = int((pos.x() - plot.left()) / slot)
        return max(0, min(n - 1, idx))

    def hover_tooltip_text(self, index: int) -> str:
        """Format the tooltip text for the bucket at *index*."""
        display_days = self.display_days()
        if not (0 <= index < len(display_days)):
            return ""
        day, stats = display_days[index]
        total = stats.downloaded + stats.uploaded
        header = f"{day} (Cumulative)" if self._cumulative else day
        lines = [
            header,
            f"Downloaded: {_fmt_bytes(stats.downloaded)}",
            f"Uploaded: {_fmt_bytes(stats.uploaded)}",
            f"Total: {_fmt_bytes(total)}",
        ]
        if not self._cumulative and stats.count > 0:
            lines.append(f"Downloads: {stats.count} ({stats.completed} completed)")
        return "\n".join(lines)

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt naming
        idx = self.index_at_pos(event.position())
        if idx != self._hover_index:
            self._hover_index = idx
            self.update()
        if idx is not None:
            QToolTip.showText(
                event.globalPosition().toPoint(),
                self.hover_tooltip_text(idx),
                self,
            )
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt naming
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            idx = self.index_at_pos(QPointF(event.pos()))
            if idx is not None:
                QToolTip.showText(
                    event.globalPos(),
                    self.hover_tooltip_text(idx),
                    self,
                )
                event.accept()
                return True
        return super().event(event)

    # -- painting -----------------------------------------------------------

    def _plot_rect(self) -> QRectF:
        return QRectF(
            self.AXIS_LEFT,
            self.AXIS_TOP,
            max(1.0, self.width() - self.AXIS_LEFT - self.AXIS_RIGHT),
            max(1.0, self.height() - self.AXIS_TOP - self.AXIS_BOTTOM),
        )

    @staticmethod
    def _tick_step(peak: int) -> int:
        """A round number near 1/4 of the peak, so the axis has 3-4 readable labels."""
        if peak <= 0:
            return 1
        step = peak / 4.0
        magnitude = 10 ** max(0, len(str(int(step))) - 1)
        for factor in (1, 2, 5, 10):
            if magnitude * factor >= step:
                return int(magnitude * factor)
        return int(magnitude * 10)

    def paintEvent(self, event):  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(Colors.BG_MID))

        plot = self._plot_rect()
        painter.setFont(QFont(self.font().family(), 8))
        metrics = QFontMetrics(painter.font())

        if not self._days:
            painter.setPen(QColor(Colors.TEXT_MUTED))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "No downloads recorded yet"
            )
            painter.end()
            return

        display_days = self.display_days()
        peak = 0
        for _day, stats in display_days:
            peak = max(peak, stats.downloaded + stats.uploaded)
        if peak <= 0:
            peak = 1

        self._paint_grid(painter, plot, peak)
        self._paint_labels(painter, plot, display_days)
        if self._chart_kind == "line":
            self._paint_lines(painter, plot, display_days, peak)
        else:
            self._paint_bars(painter, plot, display_days, peak)

        if self._hover_index is not None and 0 <= self._hover_index < len(display_days):
            self._paint_hover(painter, plot, display_days, peak, self._hover_index)

        painter.end()

    def _paint_hover(self, painter: QPainter, plot: QRectF, display_days, peak: int, index: int) -> None:
        """Draw a subtle crosshair and highlight on the hovered bucket/point."""
        n = len(display_days)
        if self._chart_kind == "line":
            step_x = plot.width() / max(1, n - 1)
            cx = plot.left() + index * step_x
        else:
            slot = plot.width() / n
            slot_x = plot.left() + index * slot
            cx = slot_x + slot / 2.0
            painter.fillRect(
                QRectF(slot_x, plot.top(), slot, plot.height()),
                QColor(255, 255, 255, 18),
            )

        painter.setPen(QPen(QColor(Colors.TEXT_MUTED), 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(cx, plot.top()), QPointF(cx, plot.bottom()))

        if self._chart_kind == "line":
            _day, stats = display_days[index]
            for val, colour in (
                (stats.uploaded, QColor(Colors.GREEN)),
                (stats.downloaded, QColor(Colors.ACCENT)),
            ):
                cy = plot.bottom() - (val / peak) * plot.height()
                painter.setPen(QPen(QColor(Colors.BG_MID), 1.5))
                painter.setBrush(colour)
                painter.drawEllipse(QPointF(cx, cy), 4.0, 4.0)

    def _paint_grid(self, painter: QPainter, plot: QRectF, peak: int) -> None:
        """Gridlines plus their value labels. Shared by both views, hence shared scale."""
        step = self._tick_step(peak)
        painter.setPen(QPen(QColor(Colors.BORDER), 1, Qt.PenStyle.DotLine))
        value = 0
        while value <= peak:
            y = plot.bottom() - (value / peak) * plot.height()
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(Colors.TEXT_MUTED))
            painter.drawText(
                QRectF(0, y - 8, self.AXIS_LEFT - 6, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                _fmt_bytes(value),
            )
            painter.setPen(QPen(QColor(Colors.BORDER), 1, Qt.PenStyle.DotLine))
            value += step

    def _paint_labels(self, painter: QPainter, plot: QRectF, display_days) -> None:
        """Sparse date ticks: roughly six labels regardless of the range."""
        label_every = max(1, len(display_days) // 6)
        same_day = len(display_days) > 0 and (display_days[0][0][:10] == display_days[-1][0][:10])
        slot = plot.width() / len(display_days)

        for index, (day, _stats) in enumerate(display_days):
            if index % label_every == 0:
                painter.setPen(QColor(Colors.TEXT_MUTED))
                if self._bucket == "month":
                    label = day
                elif self._bucket == "hour":
                    hour_part = day[11:13] if len(day) >= 13 else day
                    date_part = day[5:10] if len(day) >= 10 else day
                    label = f"{hour_part}:00" if same_day else f"{date_part} {hour_part}h"
                elif self._bucket in ("5min", "minute"):
                    min_part = day[11:16] if len(day) >= 16 else day
                    date_part = day[5:10] if len(day) >= 10 else day
                    label = min_part if same_day else f"{date_part} {min_part}"
                else:
                    label = day[5:] if len(day) >= 5 else day
                tick_x = plot.left() + index * slot + slot / 2.0
                label_w = 64.0
                painter.drawText(
                    QRectF(tick_x - label_w / 2.0, plot.bottom() + 2, label_w, 16),
                    Qt.AlignmentFlag.AlignCenter, label,
                )

    def _paint_bars(self, painter: QPainter, plot: QRectF, display_days, peak: int) -> None:
        """Stacked per-bucket downloaded/uploaded bars."""
        slot = plot.width() / len(display_days)
        bar_width = max(1.0, slot * 0.68)

        downloaded_brush = QColor(Colors.ACCENT)
        uploaded_brush = QColor(Colors.GREEN)

        for index, (day, stats) in enumerate(display_days):
            x = plot.left() + index * slot + (slot - bar_width) / 2.0
            total = stats.downloaded + stats.uploaded
            if total > 0:
                height = (total / peak) * plot.height()
                up_height = (stats.uploaded / total) * height if total else 0.0
                if stats.downloaded > 0:
                    painter.fillRect(
                        QRectF(x, plot.bottom() - height, bar_width, height - up_height),
                        downloaded_brush,
                    )
                if stats.uploaded > 0:
                    painter.fillRect(
                        QRectF(x, plot.bottom() - up_height, bar_width, up_height),
                        uploaded_brush,
                    )

    def _paint_lines(self, painter: QPainter, plot: QRectF, display_days, peak: int) -> None:
        """One line per series, on the shared scale, so no half of the pair disappears.

        A stacked area would draw one series on top of the other and hide whichever is
        smaller - always uploads, here - so the two are plotted independently instead.
        """
        step_x = plot.width() / max(1, len(display_days) - 1)
        series = (
            (lambda stats: stats.uploaded, QColor(Colors.GREEN)),
            (lambda stats: stats.downloaded, QColor(Colors.ACCENT)),
        )
        for value_of, colour in series:
            pen = QPen(colour, 1.8)
            painter.setPen(pen)
            points = []
            for index, (_day, stats) in enumerate(display_days):
                value = value_of(stats)
                points.append(
                    QPointF(
                        plot.left() + index * step_x,
                        plot.bottom() - (value / peak) * plot.height(),
                    )
                )
            if len(points) == 1:
                # A single bucket has no line to draw; a dot keeps it visible.
                painter.setBrush(colour)
                painter.drawEllipse(points[0], 3.0, 3.0)
                continue
            painter.drawPolyline(points)


class SparklineWidget(QWidget):
    """Live aggregate speed, sampled in memory while the popup is open.

    Nothing is persisted: closing the popup discards the history. That is deliberate -
    a sampled table would need a schema migration and a retention policy, which is out of
    scope for the first cut (see the design doc).
    """

    MAX_SAMPLES = 120

    def __init__(self, parent=None):
        super().__init__(parent)
        self._samples: list[int] = []
        self._hover_index: Optional[int] = None
        self.setMinimumHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)

    def add_sample(self, bytes_per_second: int) -> None:
        self._samples.append(max(0, int(bytes_per_second)))
        if len(self._samples) > self.MAX_SAMPLES:
            del self._samples[: len(self._samples) - self.MAX_SAMPLES]
        self.update()

    def samples(self) -> list[int]:
        return list(self._samples)

    def peak(self) -> int:
        return max(self._samples) if self._samples else 0

    def clear(self) -> None:
        self._samples.clear()
        self._hover_index = None
        self.update()

    def index_at_pos(self, pos: QPointF) -> Optional[int]:
        """Return the sample index nearest *pos*, or None if there are <2 samples."""
        if len(self._samples) < 2 or self.peak() <= 0 or self.width() <= 0:
            return None
        if not self.rect().contains(pos.toPoint()):
            return None
        idx = round((pos.x() / self.width()) * (len(self._samples) - 1))
        return max(0, min(len(self._samples) - 1, idx))

    def hover_tooltip_text(self, index: int) -> str:
        """Format the tooltip text for the speed sample at *index*."""
        if not (0 <= index < len(self._samples)):
            return ""
        val = self._samples[index]
        ago = len(self._samples) - 1 - index
        when = "Now" if ago == 0 else f"-{ago}s"
        return f"{when}: {_fmt_rate(val)}"

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt naming
        idx = self.index_at_pos(event.position())
        if idx != self._hover_index:
            self._hover_index = idx
            self.update()
        if idx is not None:
            QToolTip.showText(
                event.globalPosition().toPoint(),
                self.hover_tooltip_text(idx),
                self,
            )
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802 - Qt naming
        if self._hover_index is not None:
            self._hover_index = None
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            idx = self.index_at_pos(QPointF(event.pos()))
            if idx is not None:
                QToolTip.showText(
                    event.globalPos(),
                    self.hover_tooltip_text(idx),
                    self,
                )
                event.accept()
                return True
        return super().event(event)

    def paintEvent(self, event):  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(Colors.BG_MID))

        peak = self.peak()
        if peak <= 0 or len(self._samples) < 2:
            painter.setPen(QColor(Colors.TEXT_MUTED))
            painter.setFont(QFont(self.font().family(), 9))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter,
                "Collecting speed samples…"
                if not self._samples else "0 B/s",
            )
            painter.end()
            return

        # Scale to a little above the peak, so a *constant* rate draws as a line across the
        # middle rather than a solid block pinned to the ceiling - which reads as a broken
        # widget rather than a steady transfer.
        ceiling = peak * 1.15
        points = [
            QPointF(
                self.width() * index / (len(self._samples) - 1),
                self.height() - (value / ceiling) * (self.height() - 6) - 3,
            )
            for index, value in enumerate(self._samples)
        ]
        painter.setPen(QPen(QColor(Colors.ACCENT), 1.6))
        painter.setBrush(QColor(Colors.ACCENT))
        polygon = points + [
            QPointF(points[-1].x(), self.height()),
            QPointF(points[0].x(), self.height()),
        ]
        painter.drawPolygon(polygon)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(points)

        painter.setPen(QColor(Colors.TEXT_MUTED))
        painter.setFont(QFont(self.font().family(), 8))
        painter.drawText(
            QRectF(4, 2, self.width() - 8, 14),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
            f"peak {_fmt_rate(peak)}",
        )
        if self._hover_index is not None and 0 <= self._hover_index < len(points):
            pt = points[self._hover_index]
            painter.setPen(QPen(QColor(Colors.TEXT_MUTED), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(pt.x(), 0), QPointF(pt.x(), self.height()))
            painter.setPen(QPen(QColor(Colors.BG_MID), 1.5))
            painter.setBrush(QColor(Colors.ACCENT))
            painter.drawEllipse(pt, 3.5, 3.5)
        painter.end()


class StatisticsView(QWidget):
    """Bandwidth statistics view hosting three subtabs: Volumes, Current Speed, and Totals."""

    UI_STATE_KEY = "statistics_dialog_size"

    #: (label, days back or range key, or None for all time)
    RANGES = (
        ("Today", 0),
        ("This week", "this_week"),
        ("Last week", "last_week"),
        ("Last 7 days", 6),
        ("This month", "this_month"),
        ("Last month", "last_month"),
        ("Last 30 days", 29),
        ("This quarter", "this_quarter"),
        ("Last quarter", "last_quarter"),
        ("Last 90 days", 89),
        ("This year", "this_year"),
        ("Last year", "last_year"),
        ("Last 12 months", 364),
        ("All time", None),
    )
    DEFAULT_RANGE_INDEX = 6  # "Last 30 days"

    BUCKETS = (
        ("Per 5 minutes", "5min"),
        ("Per hour", "hour"),
        ("Per day", "day"),
        ("Per month", "month"),
    )

    def __init__(
        self,
        db: Database,
        parent: Optional[QWidget] = None,
        today: Optional[date] = None,
        speed_provider=None,
        range_index: int = DEFAULT_RANGE_INDEX,
        bucket: str = "day",
        cumulative: bool = False,
        chart_kind: str = StatsChartWidget.DEFAULT_CHART_KIND,
    ):
        super().__init__(parent)
        self._db = db
        self._today = today
        self._speed_provider = speed_provider
        self._snapshot: Optional[StatsSnapshot] = None
        self._timer: Optional[QTimer] = None
        self._range_index = range_index
        self._cumulative = bool(cumulative)
        valid_kinds = StatsChartWidget.CHART_KINDS
        self._chart_kind = chart_kind if chart_kind in valid_kinds else StatsChartWidget.DEFAULT_CHART_KIND
        valid_buckets = dict(self.BUCKETS).values()
        if bucket == "minute":
            self._bucket = "5min"
        elif bucket in valid_buckets:
            self._bucket = bucket
        else:
            self._bucket = "day"

        self._build_ui()
        self._restore_cumulative_preference()
        self._restore_chart_kind_preference()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        self._tabs = QTabWidget(self)

        self._tab_volumes = self._create_volumes_tab()
        self._tabs.addTab(self._tab_volumes, "Volumes")

        self._tab_speed = self._create_speed_tab()
        self._tabs.addTab(self._tab_speed, "Current Speed")

        self._tab_totals = self._create_totals_tab()
        self._tabs.addTab(self._tab_totals, "Totals")

        root.addWidget(self._tabs)

    def _create_volumes_tab(self) -> QWidget:
        widget = QWidget(self)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        controls = QHBoxLayout()
        controls.setSpacing(8)
        self._volume_header = QLabel("<b>Volume</b>")
        controls.addWidget(self._volume_header)
        controls.addStretch()

        controls.addWidget(QLabel("Range:"))
        self._range_combo = QComboBox()
        for label, _spec in self.RANGES:
            self._range_combo.addItem(label)
        self._range_combo.setCurrentIndex(
            self._range_index if 0 <= self._range_index < len(self.RANGES) else self.DEFAULT_RANGE_INDEX
        )
        self._range_combo.currentIndexChanged.connect(self._on_range_changed)
        controls.addWidget(self._range_combo)

        controls.addWidget(QLabel("Group by:"))
        self._bucket_combo = QComboBox()
        for label, key in self.BUCKETS:
            self._bucket_combo.addItem(label, key)
        self._bucket_combo.setCurrentIndex(
            max(0, self._bucket_combo.findData(self._bucket))
        )
        self._bucket_combo.currentIndexChanged.connect(self._on_bucket_changed)
        controls.addWidget(self._bucket_combo)

        self._cumulative_btn = QPushButton("📈 Cumulative")
        self._cumulative_btn.setCheckable(True)
        self._cumulative_btn.setChecked(self._cumulative)
        self._cumulative_btn.setToolTip("Toggle cumulative volume (accumulated running totals)")
        self._cumulative_btn.toggled.connect(self._on_cumulative_toggled)
        controls.addWidget(self._cumulative_btn)

        self._chart_kind_btn = QPushButton(self._chart_kind_label(self._chart_kind))
        self._chart_kind_btn.setCheckable(True)
        self._chart_kind_btn.setChecked(self._chart_kind == "line")
        self._chart_kind_btn.setToolTip("Switch the volume chart between bars and a line")
        self._chart_kind_btn.toggled.connect(self._on_chart_kind_toggled)
        controls.addWidget(self._chart_kind_btn)

        self._volumes_refresh_btn = QPushButton("🔄  Refresh")
        self._volumes_refresh_btn.setToolTip("Refresh statistics")
        self._volumes_refresh_btn.clicked.connect(self.refresh)
        controls.addWidget(self._volumes_refresh_btn)
        self._refresh_btn = self._volumes_refresh_btn

        layout.addLayout(controls)

        self._chart = StatsChartWidget()
        self._chart.set_cumulative(self._cumulative)
        self._chart.set_chart_kind(self._chart_kind)
        layout.addWidget(self._chart, 1)

        legend = QLabel(
            f'<span style="color:{Colors.ACCENT}">■</span> downloaded&nbsp;&nbsp;'
            f'<span style="color:{Colors.GREEN}">■</span> uploaded'
        )
        layout.addWidget(legend)
        return widget

    def _create_speed_tab(self) -> QWidget:
        widget = QWidget(self)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        speed_header = QLabel("<b>Current Speed</b>")
        top.addWidget(speed_header)

        self._speed_label = QLabel("0 B/s")
        self._speed_label.setStyleSheet(f"color: {Colors.ACCENT}; font-weight: bold;")
        top.addWidget(self._speed_label)
        top.addStretch()

        self._speed_refresh_btn = QPushButton("🔄  Refresh")
        self._speed_refresh_btn.setToolTip("Sample current throughput speed")
        self._speed_refresh_btn.clicked.connect(self._sample_speed)
        top.addWidget(self._speed_refresh_btn)
        layout.addLayout(top)

        self._sparkline = SparklineWidget()
        self._sparkline.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self._sparkline, 1)
        return widget

    def _create_totals_tab(self) -> QWidget:
        widget = QWidget(self)
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        header = QLabel("<b>Totals</b>")
        top.addWidget(header)
        top.addStretch()

        self._totals_refresh_btn = QPushButton("🔄  Refresh")
        self._totals_refresh_btn.setToolTip("Refresh bandwidth totals")
        self._totals_refresh_btn.clicked.connect(self.refresh)
        top.addWidget(self._totals_refresh_btn)
        layout.addLayout(top)

        grid_host = QWidget()
        self._grid = QGridLayout(grid_host)
        self._grid.setHorizontalSpacing(18)
        self._grid.setVerticalSpacing(6)
        self._grid.setColumnStretch(1, 1)
        layout.addWidget(grid_host)
        layout.addStretch(1)
        return widget

    def set_current_tab(self, index_or_name: int | str) -> None:
        if isinstance(index_or_name, int):
            if 0 <= index_or_name < self._tabs.count():
                self._tabs.setCurrentIndex(index_or_name)
        elif isinstance(index_or_name, str):
            mapping = {
                "volumes": 0,
                "volume": 0,
                "current speed": 1,
                "speed": 1,
                "totals": 2,
                "total": 2,
            }
            idx = mapping.get(index_or_name.strip().lower())
            if idx is not None:
                self._tabs.setCurrentIndex(idx)

    def current_tab(self) -> str:
        idx = self._tabs.currentIndex()
        if idx == 0:
            return "Volumes"
        elif idx == 1:
            return "Current Speed"
        elif idx == 2:
            return "Totals"
        return self._tabs.tabText(idx)

    def range_selection(self):
        """The chosen range as ``(label, spec)``."""
        return self.RANGES[max(0, self._range_combo.currentIndex())]

    def bucket_selection(self) -> str:
        return self._bucket_combo.currentData() or "day"

    def _date_bounds_for_range(self) -> tuple[Optional[date], Optional[date]]:
        _label, spec = self.range_selection()
        today = self._resolve_today()
        if spec is None:
            return None, None
        if isinstance(spec, int):
            return today - timedelta(days=spec), today
        if spec == "this_week":
            return today - timedelta(days=today.weekday()), today
        if spec == "last_week":
            mon = today - timedelta(days=today.weekday() + 7)
            sun = today - timedelta(days=today.weekday() + 1)
            return mon, sun
        if spec == "this_month":
            return today.replace(day=1), today
        if spec == "last_month":
            first_of_this_month = today.replace(day=1)
            last_of_prev_month = first_of_this_month - timedelta(days=1)
            return last_of_prev_month.replace(day=1), last_of_prev_month
        if spec == "this_quarter":
            q_month = ((today.month - 1) // 3) * 3 + 1
            return today.replace(month=q_month, day=1), today
        if spec == "last_quarter":
            q_month = ((today.month - 1) // 3) * 3 + 1
            first_of_this_q = today.replace(month=q_month, day=1)
            last_of_prev_q = first_of_this_q - timedelta(days=1)
            prev_q_month = ((last_of_prev_q.month - 1) // 3) * 3 + 1
            return last_of_prev_q.replace(month=prev_q_month, day=1), last_of_prev_q
        if spec == "this_year":
            return date(today.year, 1, 1), today
        if spec == "last_year":
            return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
        return today - timedelta(days=29), today

    def _since_for_range(self) -> Optional[date]:
        since, _until = self._date_bounds_for_range()
        return since

    def _until_for_range(self) -> Optional[date]:
        _since, until = self._date_bounds_for_range()
        return until

    def _on_range_changed(self, _index: int) -> None:
        self._range_index = self._range_combo.currentIndex()
        self.refresh()

    def _on_bucket_changed(self, _index: int) -> None:
        self._bucket = self.bucket_selection()
        self.refresh()

    def is_cumulative(self) -> bool:
        return self._cumulative

    def set_cumulative(self, cumulative: bool) -> None:
        self._cumulative = bool(cumulative)
        if hasattr(self, "_cumulative_btn"):
            self._cumulative_btn.setChecked(self._cumulative)
        if hasattr(self, "_volume_header"):
            self._volume_header.setText(
                "<b>Volume (Cumulative)</b>" if self._cumulative else "<b>Volume</b>"
            )
        if hasattr(self, "_chart"):
            self._chart.set_cumulative(self._cumulative)

    def _on_cumulative_toggled(self, checked: bool) -> None:
        self.set_cumulative(checked)
        self._save_cumulative_preference()

    def chart_kind(self) -> str:
        return self._chart_kind

    @staticmethod
    def _chart_kind_label(kind: str) -> str:
        """The button names the view currently shown, the way Cumulative does."""
        return "📈  Line" if kind == "line" else "📊  Bars"

    def set_chart_kind(self, kind: str) -> None:
        kind = kind if kind in StatsChartWidget.CHART_KINDS else StatsChartWidget.DEFAULT_CHART_KIND
        self._chart_kind = kind
        if hasattr(self, "_chart_kind_btn"):
            self._chart_kind_btn.setChecked(kind == "line")
            self._chart_kind_btn.setText(self._chart_kind_label(kind))
        if hasattr(self, "_chart"):
            self._chart.set_chart_kind(kind)

    def _on_chart_kind_toggled(self, checked: bool) -> None:
        self.set_chart_kind("line" if checked else "bar")
        self._save_chart_kind_preference()

    def _resolve_today(self) -> date:
        return self._today or datetime.now().date()

    def snapshot(self) -> Optional[StatsSnapshot]:
        return self._snapshot

    def refresh(self) -> None:
        since = self._since_for_range()
        until = self._until_for_range()
        bucket = self.bucket_selection()
        try:
            snap = self._db.get_download_stats(
                self._resolve_today(), since=since, bucket=bucket, fill_gaps=True, until=until
            )
        except Exception:
            log.warning("Could not read download statistics", exc_info=True)
            snap = None
        self._snapshot = snap
        self._populate_grid()
        self._chart.set_cumulative(self._cumulative)
        self._chart.set_chart_kind(self._chart_kind)
        self._chart.set_days(snap.series if snap else (), bucket=bucket)
        self._sample_speed()

    def _populate_grid(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        snap = self._snapshot
        rows = (
            ("Today", snap.today if snap else None),
            ("This week", snap.week if snap else None),
            ("This month", snap.month if snap else None),
            ("This year", snap.year if snap else None),
            ("All time", snap.lifetime if snap else None),
        )
        for index, (label, stats) in enumerate(rows):
            name = QLabel(label)
            name.setStyleSheet(f"color: {Colors.TEXT_MUTED};")
            self._grid.addWidget(name, index, 0)
            if stats is None:
                self._grid.addWidget(QLabel("—"), index, 1)
                continue
            value = QLabel(f"{_fmt_bytes(stats.downloaded)} down  ·  {_fmt_bytes(stats.uploaded)} up")
            try:
                dl_num = f"{int(stats.downloaded):,}"
            except (ValueError, TypeError):
                dl_num = str(stats.downloaded)
            try:
                ul_num = f"{int(stats.uploaded):,}"
            except (ValueError, TypeError):
                ul_num = str(stats.uploaded)
            try:
                files_cnt = str(stats.count)
            except Exception:
                files_cnt = "0"
            try:
                comp_cnt = str(stats.completed)
            except Exception:
                comp_cnt = "0"
            value.setToolTip(
                f"downloaded: {dl_num} bytes\n"
                f"uploaded: {ul_num} bytes\n"
                f"files: {files_cnt}  ·  completed: {comp_cnt}"
            )
            self._grid.addWidget(value, index, 1)

        if snap is not None:
            try:
                completed_fmt = f"{int(snap.lifetime.completed):,}"
            except (ValueError, TypeError, AttributeError):
                completed_fmt = str(getattr(snap.lifetime, "completed", 0))
            total_text = f"<b>{completed_fmt} files completed</b>"
        else:
            total_text = "<b>—</b>"
        total = QLabel(total_text)
        total.setStyleSheet(f"color: {Colors.ACCENT};")
        self._grid.addWidget(total, len(rows), 0, 1, 1)

    def _sample_speed(self) -> None:
        if self._speed_provider is None:
            return
        try:
            sample = int(self._speed_provider() or 0)
            self._sparkline.add_sample(sample)
            if hasattr(self, "_speed_label"):
                self._speed_label.setText(_fmt_rate(sample))
        except Exception:
            log.debug("Speed sample failed", exc_info=True)
            self._sparkline.add_sample(0)
            if hasattr(self, "_speed_label"):
                self._speed_label.setText("0 B/s")

    def start_speed_timer(self, interval_ms: int = 1000) -> None:
        if self._speed_provider is None or self._timer is not None:
            return
        timer = QTimer(self)
        timer.timeout.connect(self._sample_speed)
        timer.start(interval_ms)
        self._timer = timer

    def stop_speed_timer(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def _restore_cumulative_preference(self) -> None:
        if not self._db:
            return
        try:
            state = self._db.get_ui_state(self.UI_STATE_KEY, None)
            if isinstance(state, dict) and "cumulative" in state:
                self.set_cumulative(bool(state.get("cumulative")))
        except Exception:
            pass

    def _save_cumulative_preference(self) -> None:
        if not self._db:
            return
        try:
            state = self._db.get_ui_state(self.UI_STATE_KEY, {}) or {}
            if not isinstance(state, dict):
                state = {}
            state["cumulative"] = self._cumulative
            self._db.set_ui_state(self.UI_STATE_KEY, state)
        except Exception:
            pass

    def _restore_chart_kind_preference(self) -> None:
        """The chosen volume view survives a restart, the way Cumulative does."""
        if not self._db:
            return
        try:
            state = self._db.get_ui_state(self.UI_STATE_KEY, None)
            if isinstance(state, dict) and "chart_kind" in state:
                self.set_chart_kind(str(state.get("chart_kind")))
        except Exception:
            pass

    def _save_chart_kind_preference(self) -> None:
        if not self._db:
            return
        try:
            state = self._db.get_ui_state(self.UI_STATE_KEY, {}) or {}
            if not isinstance(state, dict):
                state = {}
            state["chart_kind"] = self._chart_kind
            self._db.set_ui_state(self.UI_STATE_KEY, state)
        except Exception:
            pass


class StatisticsPopup(QDialog):
    """Totals for today / week / month / year / all time, plus the two charts.

    Embeds StatisticsView and provides a standalone dialog wrapper with size persistence.
    """

    UI_STATE_KEY = StatisticsView.UI_STATE_KEY
    RANGES = StatisticsView.RANGES
    DEFAULT_RANGE_INDEX = StatisticsView.DEFAULT_RANGE_INDEX
    BUCKETS = StatisticsView.BUCKETS

    def __init__(
        self,
        db: Database,
        parent=None,
        today: Optional[date] = None,
        speed_provider=None,
        range_index: int = DEFAULT_RANGE_INDEX,
        bucket: str = "day",
        cumulative: bool = False,
        chart_kind: str = StatsChartWidget.DEFAULT_CHART_KIND,
    ):
        super().__init__(parent)
        self.setWindowTitle("📊  Statistics")
        self.setMinimumWidth(680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(12)

        self._view = StatisticsView(
            db=db,
            parent=self,
            today=today,
            speed_provider=speed_provider,
            range_index=range_index,
            bucket=bucket,
            cumulative=cumulative,
            chart_kind=chart_kind,
        )
        layout.addWidget(self._view, 1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self._refresh_btn = QPushButton("🔄  Refresh")
        self._refresh_btn.clicked.connect(self.refresh)
        buttons.addWidget(self._refresh_btn)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

        self._restore_size()

    @property
    def _db(self):
        return self._view._db

    @_db.setter
    def _db(self, val):
        self._view._db = val

    @property
    def _today(self):
        return self._view._today

    @_today.setter
    def _today(self, val):
        self._view._today = val

    @property
    def _speed_provider(self):
        return self._view._speed_provider

    @_speed_provider.setter
    def _speed_provider(self, val):
        self._view._speed_provider = val

    @property
    def _snapshot(self):
        return self._view._snapshot

    @_snapshot.setter
    def _snapshot(self, val):
        self._view._snapshot = val

    @property
    def _timer(self):
        return self._view._timer

    @_timer.setter
    def _timer(self, val):
        self._view._timer = val

    @property
    def _range_index(self):
        return self._view._range_index

    @_range_index.setter
    def _range_index(self, val):
        self._view._range_index = val

    @property
    def _bucket(self):
        return self._view._bucket

    @_bucket.setter
    def _bucket(self, val):
        self._view._bucket = val

    @property
    def _cumulative(self):
        return self._view._cumulative

    @_cumulative.setter
    def _cumulative(self, val):
        self._view._cumulative = val

    @property
    def _grid(self):
        return self._view._grid

    @property
    def _chart(self):
        return self._view._chart

    @property
    def _sparkline(self):
        return self._view._sparkline

    @property
    def _range_combo(self):
        return self._view._range_combo

    @property
    def _bucket_combo(self):
        return self._view._bucket_combo

    @property
    def _cumulative_btn(self):
        return self._view._cumulative_btn

    @property
    def _chart_kind_btn(self):
        return self._view._chart_kind_btn

    @property
    def _volume_header(self):
        return self._view._volume_header

    def range_selection(self):
        return self._view.range_selection()

    def bucket_selection(self) -> str:
        return self._view.bucket_selection()

    def _date_bounds_for_range(self):
        return self._view._date_bounds_for_range()

    def _since_for_range(self):
        return self._view._since_for_range()

    def _until_for_range(self):
        return self._view._until_for_range()

    def is_cumulative(self) -> bool:
        return self._view.is_cumulative()

    def set_cumulative(self, cumulative: bool) -> None:
        self._view.set_cumulative(cumulative)

    def _resolve_today(self):
        return self._view._resolve_today()

    def snapshot(self) -> Optional[StatsSnapshot]:
        return self._view.snapshot()

    def refresh(self) -> None:
        self._view.refresh()

    def _populate_grid(self) -> None:
        self._view._populate_grid()

    def _sample_speed(self) -> None:
        self._view._sample_speed()

    def start_speed_timer(self, interval_ms: int = 1000) -> None:
        self._view.start_speed_timer(interval_ms)

    def stop_speed_timer(self) -> None:
        self._view.stop_speed_timer()

    def _restore_size(self) -> None:
        state = self._db.get_ui_state(self.UI_STATE_KEY, None) if self._db else None
        if isinstance(state, dict):
            try:
                self.resize(int(state.get("width", 680)), int(state.get("height", 560)))
            except (TypeError, ValueError):
                self.resize(680, 560)
            if "cumulative" in state:
                self.set_cumulative(bool(state.get("cumulative")))
            if "chart_kind" in state:
                self.set_chart_kind(str(state.get("chart_kind")))
            return
        self.resize(680, 560)

    def _save_size(self) -> None:
        if not self._db:
            return
        try:
            self._db.set_ui_state(
                self.UI_STATE_KEY,
                {
                    "width": self.width(),
                    "height": self.height(),
                    "cumulative": self._cumulative,
                    "chart_kind": self.chart_kind(),
                },
            )
        except Exception:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        self.start_speed_timer()

    def closeEvent(self, event):
        self.stop_speed_timer()
        self._save_size()
        super().closeEvent(event)

    def reject(self) -> None:
        self.stop_speed_timer()
        self._save_size()
        super().reject()

    def __getattr__(self, name):
        if hasattr(self, "_view"):
            return getattr(self._view, name)
        raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

