"""Unit tests for DownloadTableModel: column indexing, data formatting, sorting, and progress bar delegates."""

import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import datetime
import unittest
from unittest.mock import patch
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication, QTableView

from my_idm.database import Database, DownloadEntry
from my_idm.download_model import DownloadTableModel, Col
from my_idm.delegates import ProgressBarDelegate
from my_idm.manager import DownloadManager
from my_idm.main_window import MainWindow
from tests.conftest import rows_by_section

app = QApplication.instance() or QApplication([])

IS_HEADLESS_WIN_CI = sys.platform == "win32" and os.environ.get("CI") == "true"


def _make_entry(id: str, name: str, size: int = 1000, progress: float = 0.0,
                status: str = "queued", speed: float = 0.0, eta: float = 0.0,
                download_type: str = "http", added_at: str = "2026-01-01T00:00:00Z",
                completed_at: str = "", queue_order: int = 0,
                queue_id: str = "") -> DownloadEntry:
    return DownloadEntry(
        id=id,
        url=f"https://example.com/{name}",
        save_path=f"C:/Downloads/{name}",
        filename=name,
        total_size=size,
        downloaded_size=int(size * (progress / 100.0)),
        status=status,
        download_type=download_type,
        added_at=added_at,
        completed_at=completed_at,
        speed=speed,
        eta_seconds=eta,
        queue_order=queue_order,
        queue_id=queue_id,
    )


class TestDownloadModel(unittest.TestCase):

    def setUp(self):
        self.model = DownloadTableModel()
        self.e1 = _make_entry("1", "bravo.zip", size=2000, progress=50.0,
                              status="downloading", speed=500.0, eta=30.0,
                              added_at="2026-03-01T10:00:00Z", completed_at="", queue_order=1)
        self.e2 = _make_entry("2", "alpha.iso", size=1000, progress=100.0,
                              status="completed", speed=0.0, eta=0.0,
                              added_at="2026-01-01T10:00:00Z", completed_at="2026-01-01T11:00:00Z", queue_order=2)
        self.e3 = _make_entry("3", "charlie.mp4", size=5000, progress=10.0,
                              status="downloading", speed=1500.0, eta=120.0,
                              added_at="2026-05-01T10:00:00Z", completed_at="", queue_order=3)

    def test_column_indices_and_headers(self):
        """Verify column 0 is QUEUE '#' and headers are properly mapped."""
        self.assertEqual(Col.QUEUE, 0)
        self.assertEqual(Col.HEADERS[Col.QUEUE], "#")
        self.assertEqual(Col.NAME, 1)
        self.assertEqual(Col.SOURCE_DOMAIN, 2)
        self.assertEqual(Col.HEADERS[Col.SOURCE_DOMAIN], "Source Domain")
        self.assertEqual(Col.SIZE, 3)
        self.assertEqual(Col.PROGRESS, 4)
        self.assertEqual(Col.STATUS, 5)
        self.assertEqual(Col.SAVE_PATH, 12)
        self.assertEqual(Col.HEADERS[Col.SAVE_PATH], "Save Path")
        self.assertEqual(Col.FILE_NAME, 13)
        self.assertEqual(Col.HEADERS[Col.FILE_NAME], "File / Folder Name")

    def test_file_folder_name_column(self):
        """File / Folder Name column displays actual target file or folder name, while Name column retains original title."""
        e = DownloadEntry(
            id="t_fn",
            url="magnet:?xt=urn:btih:123&dn=SomeTorrentTitle",
            filename="CustomRenamedFolder",
            file_path="D:/Downloads/CustomRenamedFolder",
            status="completed",
            download_type="torrent",
        )
        self.model.load_entries([e])
        idx_fn = self.model.index(0, Col.FILE_NAME)
        idx_name = self.model.index(0, Col.NAME)
        self.assertEqual(self.model.data(idx_fn, Qt.ItemDataRole.DisplayRole), "CustomRenamedFolder")
        self.assertEqual(self.model.data(idx_fn, Qt.ItemDataRole.ToolTipRole), "D:/Downloads/CustomRenamedFolder")
        self.assertEqual(self.model.data(idx_name, Qt.ItemDataRole.DisplayRole), "SomeTorrentTitle")

        # After model rename, Name remains original while File / Folder Name updates
        self.model.rename_entry("t_fn", "NewFolderOnDisk")
        self.assertEqual(self.model.data(idx_fn, Qt.ItemDataRole.DisplayRole), "NewFolderOnDisk")
        self.assertEqual(self.model.data(idx_name, Qt.ItemDataRole.DisplayRole), "SomeTorrentTitle")

    def test_queue_column_display_and_alignment(self):
        """Queue column displays 1-based order for active downloads and empty for completed."""
        self.model.load_entries([self.e1, self.e2])
        idx1 = self.model.index(0, Col.QUEUE)
        idx2 = self.model.index(1, Col.QUEUE)

        self.assertEqual(self.model.data(idx1, Qt.ItemDataRole.TextAlignmentRole), Qt.AlignmentFlag.AlignCenter)

        # One entry is downloading (shows queue order), the other is completed (empty)
        val1 = self.model.data(idx1, Qt.ItemDataRole.DisplayRole)
        val2 = self.model.data(idx2, Qt.ItemDataRole.DisplayRole)
        # e1 is downloading → shows number, e2 is completed → shows ""
        values = {val1, val2}
        self.assertIn("", values, "Completed download should show empty queue order")
        self.assertTrue(any(v.isdigit() for v in values), "Active download should show numeric queue order")

    def test_torrent_speed_shows_down_and_up(self):
        """Torrent speed column shows both down and up speed formatted."""
        entry = DownloadEntry(
            id="t1",
            filename="ubuntu.iso",
            url="magnet:?xt=urn:btih:abc",
            download_type="torrent",
            status="downloading",
            speed=1048576.0,       # 1 MB/s
            upload_speed=262144.0, # 256 KB/s
        )
        self.model.load_entries([entry])
        idx = self.model.index(0, Col.SPEED)
        display_val = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertIn("↓", display_val)
        self.assertIn("↑", display_val)
        self.assertIn("1.0 MiB/s", display_val)
        self.assertIn("256.0 KiB/s", display_val)

    def test_aggregate_speeds(self):
        """Model calculates total aggregate download and upload speeds."""
        e1 = DownloadEntry(id="1", status="downloading", speed=1000.0, upload_speed=100.0)
        e2 = DownloadEntry(id="2", status="downloading", speed=2000.0, upload_speed=200.0)
        e3 = DownloadEntry(id="3", status="seeding", speed=0.0, upload_speed=300.0)
        e4 = DownloadEntry(id="4", status="paused", speed=500.0, upload_speed=500.0)

        self.model.load_entries([e1, e2, e3, e4])
        down, up = self.model.get_aggregate_speeds()
        self.assertEqual(down, 3000.0)
        self.assertEqual(up, 600.0)

    def test_name_column_icon_decoration(self):
        """Name column returns the exact QIcon the extension/type rules select.

        Asserting only ``is not None`` would still pass if the torrent branch
        were deleted and both rows returned the same icon, so the cacheKey of
        each icon is compared against the icon production is contractually
        required to build (``_get_icon("🎬")`` for .mp4, ``_get_icon("🧲")`` for
        a torrent).
        """
        from my_idm.download_model import _get_icon

        entry_http = DownloadEntry(id="h1", filename="video.mp4", download_type="http", status="downloading")
        entry_torrent = DownloadEntry(id="t1", filename="linux.iso", download_type="torrent", status="downloading")
        self.model.load_entries([entry_http, entry_torrent])

        icon_http = self.model.data(self.model.index(0, Col.NAME), Qt.ItemDataRole.DecorationRole)
        icon_torrent = self.model.data(self.model.index(1, Col.NAME), Qt.ItemDataRole.DecorationRole)

        for label, icon in (("http", icon_http), ("torrent", icon_torrent)):
            self.assertIsInstance(icon, QIcon, f"{label} row must return a QIcon, got {type(icon)!r}")
            self.assertFalse(icon.isNull(), f"{label} row icon must actually have content")

        self.assertEqual(
            icon_http.cacheKey(), _get_icon("🎬").cacheKey(),
            ".mp4 over HTTP must use the 🎬 icon",
        )
        self.assertEqual(
            icon_torrent.cacheKey(), _get_icon("🧲").cacheKey(),
            "a torrent must use the 🧲 icon regardless of its filename extension",
        )
        self.assertNotEqual(
            icon_http.cacheKey(), icon_torrent.cacheKey(),
            "the two rows must not collapse onto the same icon",
        )
        # The torrent icon wins over the .iso extension icon.
        self.assertNotEqual(icon_torrent.cacheKey(), _get_icon("💿").cacheKey())

    def test_name_column_icon_follows_the_extension(self):
        """One case per icon branch, each pinned to its emoji."""
        from my_idm.download_model import _get_icon

        cases = {
            "a.zip": "📦",
            "a.mkv": "🎬",
            "a.mp3": "🎵",
            "a.iso": "💿",
            "a.exe": "⚙️",
            "a.pdf": "📄",
            "a.png": "🖼️",
            "a.unknown": "🌐",
        }
        for filename, emoji in cases.items():
            with self.subTest(filename=filename):
                model = DownloadTableModel()
                model.load_entries([
                    DownloadEntry(id="x", filename=filename, download_type="http", status="completed")
                ])
                icon = model.data(model.index(0, Col.NAME), Qt.ItemDataRole.DecorationRole)
                self.assertIsInstance(icon, QIcon)
                self.assertEqual(
                    icon.cacheKey(), _get_icon(emoji).cacheKey(),
                    f"{filename} must use the {emoji} icon",
                )

    def test_continuous_queue_numbers_without_gaps(self):
        """Inactive items (completed, error) show no order, downloading and queued items show continuous 1, 2, 3."""
        items = [
            DownloadEntry(id="1", filename="a.zip", status="downloading"),
            DownloadEntry(id="2", filename="b.zip", status="completed"),
            DownloadEntry(id="3", filename="c.zip", status="paused"),
            DownloadEntry(id="4", filename="d.zip", status="queued"),
            DownloadEntry(id="5", filename="e.zip", status="error"),
            DownloadEntry(id="6", filename="f.zip", status="downloading"),
        ]
        self.model.load_entries(items)
        # Row 0: downloading -> "1"
        self.assertEqual(self.model.data(self.model.index(0, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "1")
        # Row 1: completed -> ""
        self.assertEqual(self.model.data(self.model.index(1, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "")
        # Row 2: paused -> "2" (paused retains queue order position)
        self.assertEqual(self.model.data(self.model.index(2, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "2")
        # Row 3: queued -> "3" (shows position in queue)
        self.assertEqual(self.model.data(self.model.index(3, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "3")
        # Row 4: error -> ""
        self.assertEqual(self.model.data(self.model.index(4, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "")
        # Row 5: downloading -> "4" (continuous for downloading+queued+paused items)
        self.assertEqual(self.model.data(self.model.index(5, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "4")

    def test_grouped_view_order_starts_at_one(self):
        """In grouped views, section headers are not counted so order starts at 1."""
        now_str = datetime.now().astimezone().isoformat()
        items = [
            DownloadEntry(id="d1", filename="file1.mp4", status="paused", added_at=now_str),
            DownloadEntry(id="d2", filename="file2.mp4", status="paused", added_at=now_str),
            DownloadEntry(id="d3", filename="file3.mp4", status="completed", added_at=now_str),
        ]
        self.model.set_grouped_view(True, mode="date")
        self.model.load_entries(items)

        # Row 0 is the "TODAY (3)" section header
        idx_hdr = self.model.index(0, Col.QUEUE)
        self.assertTrue(self.model.is_section_header_row(0))
        hdr_text = self.model.data(idx_hdr, Qt.ItemDataRole.DisplayRole)
        self.assertIn("TODAY", hdr_text)

        # Row 1 is the first download under the header: order must start at 1, NOT 2!
        idx_first_dl = self.model.index(1, Col.QUEUE)
        self.assertEqual(self.model.data(idx_first_dl, Qt.ItemDataRole.DisplayRole), "1")

        # Row 2 is the second download: order must be 2
        idx_sec_dl = self.model.index(2, Col.QUEUE)
        self.assertEqual(self.model.data(idx_sec_dl, Qt.ItemDataRole.DisplayRole), "2")

    def test_grouped_view_order_across_all_modes(self):
        """Order column always starts at 1 across all grouped modes (status, date, type)."""
        now_str = datetime.now().astimezone().isoformat()
        items = [
            DownloadEntry(id="m1", filename="video.mp4", status="downloading", added_at=now_str),
            DownloadEntry(id="m2", filename="music.mp3", status="paused", added_at=now_str),
            DownloadEntry(id="m3", filename="archive.zip", status="queued", added_at=now_str),
            DownloadEntry(id="m4", filename="doc.pdf", status="completed", added_at=now_str),
        ]
        for mode in ("status", "date", "type"):
            with self.subTest(mode=mode):
                self.model.set_grouped_view(True, mode=mode)
                self.model.load_entries(items)

                # Ensure section header rows never have status in ACTIVE_QUEUE_STATUSES
                # and always display their section title in Col.QUEUE rather than an order number
                found_first_active = False
                for r in range(len(self.model.entries)):
                    idx = self.model.index(r, Col.QUEUE)
                    if self.model.is_section_header_row(r):
                        hdr_entry = self.model.get_section_header(r)
                        self.assertIsNotNone(hdr_entry)
                        self.assertEqual(hdr_entry.status, "section_header")
                        self.assertNotIn(hdr_entry.status, {"downloading", "queued", "paused"})
                        # Header text should contain section name, not pure number
                        hdr_val = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
                        self.assertTrue(any(c.isalpha() for c in hdr_val), f"Header display must be text: {hdr_val}")
                    else:
                        entry = self.model.get_entry(r)
                        self.assertIsNotNone(entry)
                        if entry.status in ("downloading", "paused", "queued") and not found_first_active:
                            val = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
                            self.assertEqual(val, "1", f"First active download in {mode} view must start at 1, got {val}")
                            found_first_active = True

    def test_grouped_view_multi_section_queue_numbering(self):
        """Active entries across multiple sections are numbered 1, 2, 3... and never skip or shift due to headers."""
        from datetime import timedelta
        now = datetime.now().astimezone()
        now_str = now.isoformat()
        yesterday_str = (now - timedelta(days=1)).isoformat()
        older_str = (now - timedelta(days=60)).isoformat()

        items = [
            DownloadEntry(id="t1", filename="today1.mp4", status="downloading", added_at=now_str),
            DownloadEntry(id="t2", filename="today2.mp4", status="paused", added_at=now_str),
            DownloadEntry(id="y1", filename="yest1.mp4", status="queued", added_at=yesterday_str),
            DownloadEntry(id="y2", filename="yest2.mp4", status="completed", added_at=yesterday_str),
            DownloadEntry(id="o1", filename="old1.mp4", status="paused", added_at=older_str),
        ]
        self.model.set_grouped_view(True, mode="date")
        self.model.load_entries(items)

        # Expected visible order of active items: 1, 2, 3, (skip completed), 4
        active_numbers = []
        for r in range(len(self.model.entries)):
            if not self.model.is_section_header_row(r):
                e = self.model.get_entry(r)
                val = self.model.data(self.model.index(r, Col.QUEUE), Qt.ItemDataRole.DisplayRole)
                if e.status in ("downloading", "paused", "queued"):
                    active_numbers.append(val)
                else:
                    self.assertEqual(val, "", f"Completed entry should have empty order: {e.id}")

        self.assertEqual(active_numbers, ["1", "2", "3", "4"], "Multi-section active downloads must be numbered sequentially 1..4 without gaps or offset")

    def test_in_place_status_updates_do_not_reset_model_or_corrupt_order(self):
        """In-place status updates (e.g. pause/resume) within the same section do not reset model or corrupt order."""
        now_str = datetime.now().astimezone().isoformat()
        items = [
            DownloadEntry(id="ip1", filename="file1.mp4", status="downloading", added_at=now_str),
            DownloadEntry(id="ip2", filename="file2.mp4", status="queued", added_at=now_str),
        ]
        self.model.set_grouped_view(True, mode="date")
        self.model.load_entries(items)

        # Pause ip1: stays in TODAY section
        was_reset = self.model.update_status("ip1", "paused")
        self.assertFalse(was_reset, "Pausing within same section must NOT reset the model")

        # First row still order 1, second still order 2
        self.assertEqual(self.model.data(self.model.index(1, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "1")
        self.assertEqual(self.model.data(self.model.index(2, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "2")

        # Resume ip1 to queued: stays in TODAY section
        was_reset = self.model.update_status("ip1", "queued")
        self.assertFalse(was_reset, "Resuming within same section must NOT reset the model")
        self.assertEqual(self.model.data(self.model.index(1, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "1")

    def test_save_path_normalized_forward_slashes(self):
        """Save path column and data entries are unified with forward slashes."""
        entry = DownloadEntry(id="p1", filename="test.zip", save_path="C:\\Users\\rakes\\Downloads")
        self.model.load_entries([entry])
        idx = self.model.index(0, Col.SAVE_PATH)
        display_path = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertNotIn("\\", display_path)
        self.assertIn("/", display_path)

    def test_delegate_progress_text_and_status_colors(self):
        """ProgressBarDelegate supports new lifecycle states and color definitions."""
        self.assertIn("fetching_metadata", ProgressBarDelegate._STATUS_COLORS)
        self.assertIn("file_not_found", ProgressBarDelegate._STATUS_COLORS)
        self.assertIn("stalled", ProgressBarDelegate._STATUS_COLORS)

    def test_default_sort_configuration(self):
        """Model defaults to Added column descending."""
        self.assertEqual(self.model.sort_column, Col.ADDED)
        self.assertEqual(self.model.sort_order, Qt.SortOrder.DescendingOrder)

    def test_load_entries_default_sorted_added_desc(self):
        """Loading entries automatically sorts them by Added DESC (newest first)."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        # e3 (May) -> e1 (March) -> e2 (Jan)
        self.assertEqual(self.model.rowCount(), 3)
        self.assertEqual(self.model.get_entry(0).id, "3")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "2")

    def test_sort_by_added_asc(self):
        """Sorting by Added ASC orders oldest first."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        self.model.sort(Col.ADDED, Qt.SortOrder.AscendingOrder)
        # e2 (Jan) -> e1 (March) -> e3 (May)
        self.assertEqual(self.model.get_entry(0).id, "2")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "3")

    def test_sort_by_name(self):
        """Sorting by Name ASC and DESC."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        self.model.sort(Col.NAME, Qt.SortOrder.AscendingOrder)
        # alpha -> bravo -> charlie
        self.assertEqual(self.model.get_entry(0).filename, "alpha.iso")
        self.assertEqual(self.model.get_entry(1).filename, "bravo.zip")
        self.assertEqual(self.model.get_entry(2).filename, "charlie.mp4")

        self.model.sort(Col.NAME, Qt.SortOrder.DescendingOrder)
        # charlie -> bravo -> alpha
        self.assertEqual(self.model.get_entry(0).filename, "charlie.mp4")
        self.assertEqual(self.model.get_entry(1).filename, "bravo.zip")
        self.assertEqual(self.model.get_entry(2).filename, "alpha.iso")

    def test_sort_by_size(self):
        """Sorting by Size ASC and DESC."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        self.model.sort(Col.SIZE, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.model.get_entry(0).total_size, 1000)
        self.assertEqual(self.model.get_entry(1).total_size, 2000)
        self.assertEqual(self.model.get_entry(2).total_size, 5000)

        self.model.sort(Col.SIZE, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self.model.get_entry(0).total_size, 5000)
        self.assertEqual(self.model.get_entry(1).total_size, 2000)
        self.assertEqual(self.model.get_entry(2).total_size, 1000)

    def test_sort_by_speed(self):
        """Sorting by Speed ASC and DESC."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        self.model.sort(Col.SPEED, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "2")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "3")

        self.model.sort(Col.SPEED, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "3")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "2")

    def test_sort_by_eta(self):
        """Active ETAs appear before inactive ones in both ASC and DESC."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        self.model.sort(Col.ETA, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "1")
        self.assertEqual(self.model.get_entry(1).id, "3")
        self.assertEqual(self.model.get_entry(2).id, "2")

        self.model.sort(Col.ETA, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "3")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "2")

    def test_sort_by_completed(self):
        """Completed downloads appear before uncompleted ones."""
        e4 = _make_entry("4", "delta.tar", completed_at="2026-02-01T10:00:00Z")
        self.model.load_entries([self.e1, self.e2, self.e3, e4])

        self.model.sort(Col.COMPLETED, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "2")
        self.assertEqual(self.model.get_entry(1).id, "4")

        self.model.sort(Col.COMPLETED, Qt.SortOrder.DescendingOrder)
        self.assertEqual(self.model.get_entry(0).id, "4")
        self.assertEqual(self.model.get_entry(1).id, "2")

    def test_add_entry_inserts_into_correct_sorted_row(self):
        """Adding an entry inserts it at the proper position under current sort."""
        self.model.load_entries([self.e1, self.e2])
        newest = _make_entry("new", "new.zip", added_at="2026-07-01T10:00:00Z")
        self.model.add_entry(newest)
        self.assertEqual(self.model.get_entry(0).id, "new")
        self.assertEqual(self.model.get_entry(1).id, "1")
        self.assertEqual(self.model.get_entry(2).id, "2")

    def test_selection_tracking_across_sort(self):
        """Persistent indexes and selection stay anchored to the item when sorted."""
        self.model.load_entries([self.e1, self.e2, self.e3])
        view = QTableView()
        view.setModel(self.model)
        view.setSortingEnabled(True)

        self.assertEqual(self.model.get_entry(0).id, "3")
        view.selectRow(0)

        selected_ids = self.model.get_selected_ids(view.selectionModel().selectedIndexes())
        self.assertEqual(selected_ids, ["3"])

        view.sortByColumn(Col.NAME, Qt.SortOrder.AscendingOrder)
        self.assertEqual(self.model.get_entry(2).id, "3")

        selected_ids_after = self.model.get_selected_ids(view.selectionModel().selectedIndexes())
        self.assertEqual(selected_ids_after, ["3"])

    def test_seeds_peers_column_display_formatting(self):
        """Seeds / Peers column formats torrent connected/swarm data and HTTP segments."""
        t_entry1 = DownloadEntry(
            id="t1",
            filename="ubuntu.iso",
            download_type="torrent",
            status="downloading",
            seeds=5,
            peers=12,
        )
        t_entry2 = DownloadEntry(
            id="t2",
            filename="fedora.iso",
            download_type="torrent",
            status="downloading",
            seeds=5,
            peers=12,
            total_seeds=20,
            total_peers=60,
        )
        h_entry = DownloadEntry(
            id="h1",
            filename="archive.zip",
            download_type="http",
            status="downloading",
            num_segments=4,
        )
        self.model.load_entries([t_entry1, t_entry2, h_entry])

        # Entry 1: S:5  P:12
        val1 = self.model.data(self.model.index(self.model._id_to_row["t1"], Col.SEEDS_PEERS), Qt.ItemDataRole.DisplayRole)
        self.assertEqual(val1, "S:5  P:12")

        # Entry 2 with swarm totals: S:5 (20)  P:12 (60)
        val2 = self.model.data(self.model.index(self.model._id_to_row["t2"], Col.SEEDS_PEERS), Qt.ItemDataRole.DisplayRole)
        self.assertEqual(val2, "S:5 (20)  P:12 (60)")

        # HTTP entry: 4 seg
        val3 = self.model.data(self.model.index(self.model._id_to_row["h1"], Col.SEEDS_PEERS), Qt.ItemDataRole.DisplayRole)
        self.assertEqual(val3, "4 seg")

    def test_added_and_last_tried_columns_display(self):
        """Added and Last Tried columns return formatted datetime strings."""
        entry = DownloadEntry(
            id="ts_test",
            filename="file.bin",
            added_at="2026-06-15T14:30:00+00:00",
            last_tried_at="2026-06-15T14:35:00+00:00",
        )
        self.model.load_entries([entry])
        row = self.model._id_to_row["ts_test"]

        added_val = self.model.data(self.model.index(row, Col.ADDED), Qt.ItemDataRole.DisplayRole)
        self.assertNotEqual(added_val, "—")
        self.assertIn("2026-06-15", added_val)

        tried_val = self.model.data(self.model.index(row, Col.LAST_TRIED), Qt.ItemDataRole.DisplayRole)
        self.assertNotEqual(tried_val, "—")
        self.assertIn("2026-06-15", tried_val)

    def test_load_entries_restores_seeds_peers_from_metadata(self):
        """Loading entries populates transient seeds/peers from metadata for completed/restored torrents."""
        entry = DownloadEntry(
            id="meta_torrent",
            filename="arch.iso",
            download_type="torrent",
            status="completed",
            metadata_json='{"seeds": 8, "peers": 19, "total_seeds": 40, "total_peers": 80}',
        )
        self.model.load_entries([entry])
        e = self.model.get_entry_by_id("meta_torrent")
        self.assertIsNotNone(e)
        self.assertEqual(e.seeds, 8)
        self.assertEqual(e.peers, 19)
        self.assertEqual(e.total_seeds, 40)
        self.assertEqual(e.total_peers, 80)

        display_val = self.model.data(self.model.index(0, Col.SEEDS_PEERS), Qt.ItemDataRole.DisplayRole)
        self.assertEqual(display_val, "S:8 (40)  P:19 (80)")

    def test_update_progress_updates_seeds_and_peers(self):
        """update_progress updates seeds, peers, and totals, emitting change for Col.SEEDS_PEERS."""
        entry = DownloadEntry(
            id="prog_torrent",
            filename="linux.iso",
            download_type="torrent",
            status="downloading",
            total_size=1000,
            downloaded_size=100,
        )
        self.model.load_entries([entry])

        self.model.update_progress("prog_torrent", 500, 1000, 50.0, 10.0, seeds=7, peers=14, upload_speed=20.0, total_seeds=35, total_peers=70)
        e = self.model.get_entry_by_id("prog_torrent")
        self.assertEqual(e.seeds, 7)
        self.assertEqual(e.peers, 14)
        self.assertEqual(e.total_seeds, 35)
        self.assertEqual(e.total_peers, 70)

        row = self.model._id_to_row["prog_torrent"]
        display_val = self.model.data(self.model.index(row, Col.SEEDS_PEERS), Qt.ItemDataRole.DisplayRole)
        self.assertEqual(display_val, "S:7 (35)  P:14 (70)")


@pytest.mark.ui
@unittest.skipIf(IS_HEADLESS_WIN_CI, "headless Windows CI cannot create real MainWindow")
class TestMainWindowSortingIntegration(unittest.TestCase):

    def setUp(self):
        self.db = Database(":memory:")
        self.db.open()
        self.addCleanup(self.db.close)
        # MainWindow starts a 4 s timer that probes Tor from a worker thread. Left real,
        # that thread opens a non-loopback socket, which the suite's hermeticity guard
        # blocks - and the resulting worker thread outlives the test, so it is still inside
        # the (by then restored) socket patch while _destroy_window runs closeEvent and
        # processEvents, which faults the interpreter. Mock the transport, as the guard
        # asks, and stop the timer up front rather than only at teardown.
        probe = patch("my_idm.manager.is_tor_reachable", return_value=False)
        probe.start()
        self.addCleanup(probe.stop)
        self.manager = DownloadManager(self.db)
        self.addCleanup(self.manager.stop)
        self.win = MainWindow(self.manager)
        tor_timer = getattr(self.win, "_tor_availability_timer", None)
        if tor_timer is not None:
            tor_timer.stop()
        self.addCleanup(self._destroy_window, self.win)

    @staticmethod
    def _destroy_window(win):
        """Actually close the window.

        ``MainWindow.closeEvent`` ignores the event and hides the window
        whenever ``close_to_tray`` / ``enable_system_tray`` are on (both default
        True), so a bare ``win.close()`` leaves the window, its 1 Hz
        ``_details_timer`` and its 4 s ``_tor_availability_timer`` alive for the
        rest of the session. ``_force_exit`` short-circuits that path; it also
        calls ``manager.stop()``, which is idempotent.
        """
        timer = getattr(win, "_tor_availability_timer", None)
        if timer is not None:
            timer.stop()
        details = getattr(win, "_details_timer", None)
        if details is not None:
            details.stop()
        panel = getattr(win, "_details_panel", None)
        if panel is not None:
            panel._log_timer.stop()
            panel._browser_monitor_timer.stop()
        win._force_exit = True
        win.close()
        win.deleteLater()
        QApplication.processEvents()

    def test_main_window_has_sorting_enabled(self):
        """MainWindow table has sorting enabled with Added DESC default."""
        self.assertTrue(self.win._table.isSortingEnabled())
        header = self.win._table.horizontalHeader()
        self.assertEqual(header.sortIndicatorSection(), Col.ADDED)
        self.assertEqual(header.sortIndicatorOrder(), Qt.SortOrder.DescendingOrder)

    def test_main_window_sort_helpers(self):
        """MainWindow sort helpers correctly update the table sort state."""
        self.win._sort_by_column(Col.NAME)
        header = self.win._table.horizontalHeader()
        self.assertEqual(header.sortIndicatorSection(), Col.NAME)

        self.win._set_sort_order(Qt.SortOrder.AscendingOrder)
        self.assertEqual(header.sortIndicatorOrder(), Qt.SortOrder.AscendingOrder)

        # Switching back to date columns defaults to Descending order
        for date_col in Col.DATE_COLUMNS:
            self.win._sort_by_column(Col.NAME)
            self.win._sort_by_column(date_col)
            self.assertEqual(header.sortIndicatorSection(), date_col, f"column={date_col}")
            self.assertEqual(
                header.sortIndicatorOrder(), Qt.SortOrder.DescendingOrder,
                f"column={date_col} must default to descending",
            )

            # Invoking sort_by_column again on the same date column toggles to Ascending
            self.win._sort_by_column(date_col)
            self.assertEqual(header.sortIndicatorSection(), date_col, f"column={date_col} (2nd)")
            self.assertEqual(
                header.sortIndicatorOrder(), Qt.SortOrder.AscendingOrder,
                f"column={date_col} must toggle to ascending on the 2nd click",
            )

    def test_main_window_header_section_clicked_date_columns_default_descending(self):
        """Clicking any date column header switches to it in descending order first, then toggles."""
        from PySide6.QtTest import QTest
        from PySide6.QtCore import QPoint

        self.win.show()
        header = self.win._table.horizontalHeader()

        for date_col in Col.DATE_COLUMNS:
            # Set to non-date column first
            name_x = header.sectionPosition(Col.NAME) + 20
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(name_x, 10))
            self.assertEqual(header.sortIndicatorSection(), Col.NAME)

            # Click date column -> must default to DescendingOrder first
            col_x = header.sectionPosition(date_col) + 20
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(col_x, 10))
            self.assertEqual(header.sortIndicatorSection(), date_col)
            self.assertEqual(header.sortIndicatorOrder(), Qt.SortOrder.DescendingOrder)

            # Clicking again on the same date column toggles to Ascending
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(col_x, 10))
            self.assertEqual(header.sortIndicatorSection(), date_col)
            self.assertEqual(header.sortIndicatorOrder(), Qt.SortOrder.AscendingOrder)

            # Clicking a third time toggles back to Descending
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(col_x, 10))
            self.assertEqual(header.sortIndicatorSection(), date_col)
            self.assertEqual(header.sortIndicatorOrder(), Qt.SortOrder.DescendingOrder)


class TestSourceDomainColumn(unittest.TestCase):
    def test_source_domain_is_separate_from_name(self):
        model = DownloadTableModel()
        entry = DownloadEntry(
            id="e1",
            url="https://releases.ubuntu.com/noble/ubuntu-24.04.iso",
            filename="ubuntu-24.04.iso",
        )
        model.load_entries([entry])

        name = model.data(model.index(0, Col.NAME), Qt.ItemDataRole.DisplayRole)
        domain = model.data(
            model.index(0, Col.SOURCE_DOMAIN), Qt.ItemDataRole.DisplayRole
        )

        self.assertEqual(name, "ubuntu-24.04.iso")
        self.assertEqual(domain, "releases.ubuntu.com")
        self.assertEqual(
            model.data(model.index(0, Col.SOURCE_DOMAIN), Qt.ItemDataRole.UserRole),
            "releases.ubuntu.com",
        )

    def test_source_domain_sorting(self):
        model = DownloadTableModel()
        model.load_entries([
            DownloadEntry(
                id="e1",
                url="https://beta.example.org/file.iso",
                filename="file.iso",
            ),
            DownloadEntry(
                id="e2",
                url="https://alpha.example.com/file.iso",
                filename="file.iso",
            ),
        ])

        model.sort(Col.SOURCE_DOMAIN, Qt.SortOrder.AscendingOrder)

        self.assertEqual(
            [model.data(model.index(row, Col.SOURCE_DOMAIN)) for row in range(2)],
            ["alpha.example.com", "beta.example.org"],
        )

    def test_source_domain_is_empty_for_local_paths(self):
        model = DownloadTableModel()
        model.load_entries([
            DownloadEntry(id="e1", url="C:/Downloads/file.iso", filename="file.iso")
        ])

        self.assertEqual(
            model.data(model.index(0, Col.SOURCE_DOMAIN)),
            "",
        )
        self.assertEqual(
            model.data(model.index(0, Col.SOURCE_DOMAIN), Qt.ItemDataRole.UserRole),
            "",
        )
        foreground = model.data(
            model.index(0, Col.SOURCE_DOMAIN), Qt.ItemDataRole.ForegroundRole
        )
        self.assertEqual(foreground.name(), "#39c5bb")


class TestStoppedStatusDisplay(unittest.TestCase):
    """Tests for 'stopped' status display in the download model."""

    def setUp(self):
        from my_idm.download_model import _STATUS_COLORS
        self._status_colors = _STATUS_COLORS
        self.model = DownloadTableModel()

    def test_stopped_status_display_text(self):
        """Stopped status should show 'Stopped'."""
        entry = _make_entry("d_stopped_1", "file.zip", status="stopped")
        self.model.load_entries([entry])
        idx = self.model.index(0, Col.STATUS)
        text = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertEqual(text, "Stopped")

    def test_stopped_status_no_queue_number(self):
        """Stopped downloads should not show a queue number."""
        entry = _make_entry("d_stopped_2", "file.zip", status="stopped", queue_order=5)
        self.model.load_entries([entry])
        idx = self.model.index(0, Col.QUEUE)
        text = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertEqual(text, "")

    def test_stopped_status_color(self):
        """Stopped status should have a defined color in _STATUS_COLORS."""
        self.assertIn("stopped", self._status_colors)

    def test_stopped_status_foreground_color(self):
        """The foreground color for stopped status must match the color map."""
        from my_idm.download_model import _STATUS_COLORS

        entry = _make_entry("d_stopped_3", "file.zip", status="stopped")
        self.model.load_entries([entry])
        idx = self.model.index(0, Col.STATUS)
        fg = self.model.data(idx, Qt.ItemDataRole.ForegroundRole)
        self.assertIsInstance(fg, QColor, f"expected a QColor, got {type(fg)!r}")
        expected = _STATUS_COLORS["stopped"]
        self.assertEqual(
            fg.name(), expected.name(),
            "the model must return the exact colour _STATUS_COLORS declares",
        )
        self.assertTrue(fg.isValid(), "the status colour must be a parseable colour")
        # A different status must not reuse the same colour, otherwise the check
        # above would be meaningless.
        other = _make_entry("d_stopped_4", "other.zip", status="completed")
        self.model.load_entries([other])
        other_fg = self.model.data(self.model.index(0, Col.STATUS), Qt.ItemDataRole.ForegroundRole)
        self.assertNotEqual(other_fg.name(), fg.name())
        self.assertEqual(
            other_fg.name(), _STATUS_COLORS["completed"].name(),
            "the lookup is per-status, not a single constant",
        )

    def test_every_status_colour_is_distinct_from_queued(self):
        """The status colour map is a real mapping, not a constant."""
        from my_idm.download_model import _STATUS_COLORS

        model = DownloadTableModel()
        names = {}
        for status in _STATUS_COLORS:
            model.load_entries([_make_entry(f"c-{status}", "f.zip", status=status)])
            fg = model.data(model.index(0, Col.STATUS), Qt.ItemDataRole.ForegroundRole)
            self.assertIsInstance(fg, QColor, status)
            names[status] = fg.name()
        # Everything the map declares must actually be reachable from the model.
        self.assertEqual(
            set(names), set(_STATUS_COLORS),
            "every mapped status must return a colour from the model",
        )
        self.assertGreaterEqual(
            len(set(names.values())), 4,
            f"the status colours are nearly all identical: {names}",
        )


class TestTorrentSeedsPeersNonInt(unittest.TestCase):
    """Tests that torrent seeds/peers with list/collection values from metadata do not trigger TypeErrors."""

    def test_display_data_with_list_peers_and_seeds(self):
        model = DownloadTableModel()
        entry = _make_entry("t_list_1", "ubuntu.iso", download_type="torrent")
        # Simulate metadata containing list of peer/seed objects
        entry.metadata = {
            "seeds": ["seed1", "seed2"],
            "peers": ["peer1", "peer2", "peer3"],
            "total_seeds": ["s1", "s2", "s3"],
            "total_peers": 10,
        }
        # Also directly set attribute as list to simulate worst-case legacy/external assignment
        entry.peers = ["peer1", "peer2", "peer3"]  # type: ignore
        entry.seeds = ["seed1", "seed2"]  # type: ignore
        entry.total_peers = 10
        entry.total_seeds = 5

        model.load_entries([entry])
        idx = model.index(0, Col.SEEDS_PEERS)
        text = model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertIsInstance(text, str)
        self.assertIn("S:", text)
        self.assertIn("P:", text)

    def test_sorting_with_non_int_seeds_peers(self):
        model = DownloadTableModel()
        e1 = _make_entry("t1", "a.iso", download_type="torrent")
        e1.peers = ["p1", "p2"]  # type: ignore
        e1.seeds = 2
        e2 = _make_entry("t2", "b.iso", download_type="torrent")
        e2.peers = 5
        e2.seeds = ["s1"]  # type: ignore

        model.load_entries([e1, e2])
        # Sorting should succeed without TypeError: '<' not supported between instances of 'int' and 'list'
        model.sort(Col.SEEDS_PEERS, Qt.SortOrder.AscendingOrder)
        model.sort(Col.SEEDS_PEERS, Qt.SortOrder.DescendingOrder)


class TestModelFiltering(unittest.TestCase):
    """Tests for status and type filtering in DownloadTableModel."""

    def setUp(self):
        self.model = DownloadTableModel()
        self.e_http_dl = _make_entry("1", "ubuntu.iso", download_type="http", status="downloading")
        self.e_http_done = _make_entry("2", "document.pdf", download_type="http", status="completed")
        self.e_tor_dl = _make_entry("3", "arch.iso", download_type="torrent", status="downloading")
        self.e_tor_paused = _make_entry("4", "debian.iso", download_type="torrent", status="paused")
        self.e_tor_stopped = _make_entry("5", "fedora.iso", download_type="torrent", status="stopped")
        self.model.load_entries([
            self.e_http_dl,
            self.e_http_done,
            self.e_tor_dl,
            self.e_tor_paused,
            self.e_tor_stopped,
        ])

    def test_status_filtering(self):
        self.assertEqual(self.model.rowCount(), 5)
        self.assertFalse(self.model.is_filtered())

        # Filter by downloading
        self.model.set_status_filter({"downloading"})
        self.assertTrue(self.model.is_filtered())
        self.assertTrue(self.model.is_status_filtered())
        self.assertEqual(self.model.rowCount(), 2)
        visible_ids = {self.model.get_entry(i).id for i in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"1", "3"})

        # Filter by multiple statuses: completed, stopped
        self.model.set_status_filter({"completed", "stopped"})
        self.assertEqual(self.model.rowCount(), 2)
        visible_ids = {self.model.get_entry(i).id for i in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"2", "5"})

        # Clear filter
        self.model.clear_filters()
        self.assertFalse(self.model.is_filtered())
        self.assertEqual(self.model.rowCount(), 5)

    def test_type_filtering(self):
        # Filter by HTTP only
        self.model.set_type_filter({"http"})
        self.assertTrue(self.model.is_type_filtered())
        self.assertEqual(self.model.rowCount(), 2)
        visible_ids = {self.model.get_entry(i).id for i in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"1", "2"})

        # Filter by Torrent only
        self.model.set_type_filter({"torrent"})
        self.assertEqual(self.model.rowCount(), 3)
        visible_ids = {self.model.get_entry(i).id for i in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"3", "4", "5"})

    def test_combined_status_and_type_filtering(self):
        # Torrent + downloading -> should only be #3
        self.model.set_type_filter({"torrent"})
        self.model.set_status_filter({"downloading"})
        self.assertTrue(self.model.is_filtered())
        self.assertEqual(self.model.rowCount(), 1)
        self.assertEqual(self.model.get_entry(0).id, "3")

    def test_dynamic_status_change_with_active_filter(self):
        # Filter for downloading
        self.model.set_status_filter({"downloading"})
        self.assertEqual(self.model.rowCount(), 2)

        # Download #1 finishes -> status becomes completed -> should be removed from visible rows
        self.model.update_status("1", "completed")
        self.assertEqual(self.model.rowCount(), 1)
        self.assertEqual(self.model.get_entry(0).id, "3")

        # Paused download #4 resumes -> status downloading -> should appear in visible rows
        self.model.update_status("4", "downloading")
        self.assertEqual(self.model.rowCount(), 2)
        visible_ids = {self.model.get_entry(i).id for i in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"3", "4"})

    def test_filter_counts(self):
        status_counts = self.model.get_status_counts()
        self.assertEqual(status_counts["downloading"], 2)
        self.assertEqual(status_counts["completed"], 1)
        self.assertEqual(status_counts["paused"], 1)
        self.assertEqual(status_counts["stopped"], 1)

        type_counts = self.model.get_type_counts()
        self.assertEqual(type_counts["http"], 2)
        self.assertEqual(type_counts["torrent"], 3)

    def test_completed_download_progress_in_table_model_and_delegate(self):
        """Completed downloads loaded into table model must return 100% progress for delegate."""
        comp_entry = DownloadEntry(
            id="comp_zero_bytes",
            url="https://example.com/movie.mkv",
            filename="movie.mkv",
            save_path="C:/Downloads",
            total_size=1048576,
            downloaded_size=0,
            status="completed",
        )
        self.model.load_entries([comp_entry])
        idx = self.model.index(0, Col.PROGRESS)
        data = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertIsInstance(data, dict)
        self.assertEqual(data["progress"], 100.0)
        self.assertEqual(data["status"], "completed")

        # Calling update_progress with 0 must not downgrade completed download
        self.model.update_progress("comp_zero_bytes", 0, 1048576, 0.0, 0.0)
        data_after = self.model.data(idx, Qt.ItemDataRole.DisplayRole)
        self.assertEqual(data_after["progress"], 100.0)

    def test_get_entry_latest_timestamp_and_date_categorization(self):
        """Latest timestamp resolves correctly across added, completed, and last tried timestamps."""
        from datetime import datetime, timezone, timedelta
        from my_idm.download_model import (
            get_entry_latest_timestamp,
            get_entry_date_category,
            SECTION_DATE_TODAY,
            SECTION_DATE_YESTERDAY,
            SECTION_DATE_LAST_7_DAYS,
            SECTION_DATE_LAST_30_DAYS,
            SECTION_DATE_THIS_WEEK,
            SECTION_DATE_THIS_MONTH,
            SECTION_DATE_OLDER,
        )

        now = datetime.now().astimezone()
        now_iso = now.isoformat()
        yesterday_iso = (now - timedelta(days=1)).isoformat()
        four_days_ago_iso = (now - timedelta(days=4)).isoformat()
        twenty_days_ago_iso = (now - timedelta(days=20)).isoformat()
        sixty_days_ago_iso = (now - timedelta(days=60)).isoformat()

        # Added 60 days ago, but last tried today -> Today
        e_today = DownloadEntry(
            id="t1",
            url="https://example.com/1",
            added_at=sixty_days_ago_iso,
            last_tried_at=now_iso,
        )
        self.assertEqual(get_entry_date_category(e_today, now_dt=now), SECTION_DATE_TODAY)

        # Added 60 days ago, completed yesterday -> Yesterday
        e_yest = DownloadEntry(
            id="t2",
            url="https://example.com/2",
            added_at=sixty_days_ago_iso,
            completed_at=yesterday_iso,
        )
        self.assertEqual(get_entry_date_category(e_yest, now_dt=now), SECTION_DATE_YESTERDAY)

        # 4 days ago -> Last 7 Days
        e_week = DownloadEntry(id="t3", url="https://example.com/3", added_at=four_days_ago_iso)
        self.assertEqual(get_entry_date_category(e_week, now_dt=now), SECTION_DATE_LAST_7_DAYS)

        # 20 days ago -> Last 30 Days
        e_month = DownloadEntry(id="t4", url="https://example.com/4", added_at=twenty_days_ago_iso)
        self.assertEqual(get_entry_date_category(e_month, now_dt=now), SECTION_DATE_LAST_30_DAYS)

        # 60 days ago -> Older
        e_older = DownloadEntry(id="t5", url="https://example.com/5", added_at=sixty_days_ago_iso)
        self.assertEqual(get_entry_date_category(e_older, now_dt=now), SECTION_DATE_OLDER)

        # No timestamps -> Older
        e_empty = DownloadEntry(id="t6", url="https://example.com/6")
        self.assertEqual(get_entry_date_category(e_empty, now_dt=now), SECTION_DATE_OLDER)

    def test_grouped_view_date_mode_and_collapsing(self):
        """Date-based grouped view groups entries into Today, Yesterday, Last 7 Days, Last 30 Days, Older."""
        from datetime import datetime, timedelta
        from my_idm.download_model import (
            SECTION_DATE_TODAY,
            SECTION_DATE_YESTERDAY,
            SECTION_DATE_LAST_7_DAYS,
            SECTION_DATE_LAST_30_DAYS,
            SECTION_DATE_OLDER,
        )

        now = datetime.now().astimezone()
        e_today = DownloadEntry(id="d-today", url="http://a", filename="a", added_at=now.isoformat())
        e_yesterday = DownloadEntry(id="d-yest", url="http://b", filename="b", added_at=(now - timedelta(days=1)).isoformat())
        e_week = DownloadEntry(id="d-week", url="http://c", filename="c", added_at=(now - timedelta(days=3)).isoformat())
        e_month = DownloadEntry(id="d-month", url="http://d", filename="d", added_at=(now - timedelta(days=15)).isoformat())
        e_older = DownloadEntry(id="d-older", url="http://e", filename="e", added_at=(now - timedelta(days=50)).isoformat())

        self.model.load_entries([e_today, e_yesterday, e_week, e_month, e_older])

        # Enable grouped view in date mode
        self.model.set_grouped_view(True, mode="date")
        self.assertTrue(self.model.is_grouped_view())
        self.assertEqual(self.model.grouped_mode(), "date")

        # 5 section headers + 5 items = 10 rows
        self.assertEqual(self.model.rowCount(), 10)
        hdrs = self.model.get_section_header_row_indices()
        self.assertEqual(len(hdrs), 5)

        # Check section header titles
        titles = [self.model._entries[i].section_title for i in hdrs]
        self.assertEqual(titles, ["Today", "Yesterday", "Last 7 Days", "Last 30 Days", "Older"])

        # Collapse "Older" section
        self.model.set_section_collapsed(SECTION_DATE_OLDER, True)
        self.assertTrue(self.model.is_section_collapsed(SECTION_DATE_OLDER))
        self.assertEqual(self.model.rowCount(), 9)

        # Collapse "Today" section
        self.model.set_section_collapsed(SECTION_DATE_TODAY, True)
        self.assertEqual(self.model.rowCount(), 8)

        # Uncollapse both
        self.model.set_section_collapsed(SECTION_DATE_OLDER, False)
        self.model.set_section_collapsed(SECTION_DATE_TODAY, False)
        self.assertEqual(self.model.rowCount(), 10)

        # Switch back to status mode
        self.model.set_grouped_mode("status")
        self.assertEqual(self.model.grouped_mode(), "status")
        # 3 status headers (Active, Seeding, Inactive) + 5 items = 8 rows
        self.assertEqual(self.model.rowCount(), 8)

    def test_date_grouping_rebuckets_after_local_midnight(self):
        """The date sections must follow the calendar day, not freeze at the last rebuild.

        Today/Yesterday/Last 7 Days are relative to the current day, but nothing scheduled a
        rebuild: _apply_sort only reads the clock when something else already triggered one
        (a status change, a filter, a sort). A quiet app left open across midnight therefore
        kept showing yesterday's grouping for the whole new day.
        """
        from datetime import datetime, timedelta

        now = datetime.now().astimezone()
        e_today = DownloadEntry(
            id="roll-today", url="http://a", filename="a", added_at=now.isoformat()
        )
        e_yesterday = DownloadEntry(
            id="roll-yest", url="http://b", filename="b",
            added_at=(now - timedelta(days=1)).isoformat(),
        )
        self.model.load_entries([e_today, e_yesterday])
        self.model.set_grouped_view(True, mode="date")

        sections = rows_by_section(self.model)
        self.assertEqual(sections["Today"], ["roll-today"])
        self.assertEqual(sections["Yesterday"], ["roll-yest"])

        # Still the same day: the once-a-second poll must cost nothing.
        self.assertFalse(self.model.date_grouping_is_stale(now_dt=now))
        self.assertFalse(self.model.refresh_date_grouping(now_dt=now))

        # Midnight passes. Neither row keeps its section: the one that was Today is now
        # Yesterday, and the one that was Yesterday is now two days old.
        tomorrow = now + timedelta(days=1)
        self.assertTrue(self.model.date_grouping_is_stale(now_dt=tomorrow))
        self.assertTrue(self.model.refresh_date_grouping(now_dt=tomorrow))

        sections = rows_by_section(self.model)
        self.assertEqual(sections["Today"], [])
        self.assertEqual(sections["Yesterday"], ["roll-today"])
        self.assertEqual(sections["Last 7 Days"], ["roll-yest"])

        # ...and it settles: polling again on the new day is a no-op.
        self.assertFalse(self.model.date_grouping_is_stale(now_dt=tomorrow))
        self.assertFalse(self.model.refresh_date_grouping(now_dt=tomorrow))
        # All five headers stay rendered even when empty, so the user sees "Today (0)"
        # rather than a missing section.
        self.assertEqual(self.model.rowCount(), 7)  # 5 headers + 2 entries

    def test_date_grouping_keeps_collapsed_sections_across_a_rollover(self):
        """A midnight rebuild must not expand the sections the user had folded away."""
        from datetime import datetime, timedelta

        from my_idm.download_model import SECTION_DATE_OLDER

        now = datetime.now().astimezone()
        entries = [
            DownloadEntry(
                id=f"roll-collapse-{i}", url=f"http://{i}", filename=str(i),
                added_at=(now - timedelta(days=60)).isoformat(),
            )
            for i in range(3)
        ]
        self.model.load_entries(entries)
        self.model.set_grouped_view(True, mode="date")
        self.model.set_section_collapsed(SECTION_DATE_OLDER, True)
        # Collapsed: the header survives, its rows do not.
        self.assertEqual(rows_by_section(self.model)["Older"], [])

        self.assertTrue(self.model.refresh_date_grouping(now_dt=now + timedelta(days=1)))
        self.assertTrue(self.model.is_section_collapsed(SECTION_DATE_OLDER))
        self.assertEqual(rows_by_section(self.model)["Older"], [])

    def test_date_grouping_never_goes_stale_for_modes_without_a_today(self):
        """Status and file-type sections have no notion of today, so the poll stays free.

        _details_timer ticks once a second for the life of the process, including while the
        window is hidden to the tray, so a false positive here is a permanent loop of full
        model resets.
        """
        from datetime import datetime, timedelta

        now = datetime.now().astimezone()
        self.model.load_entries([_make_entry("1", "bravo.zip", added_at=now.isoformat())])
        far_future = now + timedelta(days=400)

        # Grouping off entirely.
        self.model.set_grouped_view(False, mode="date")
        self.assertFalse(self.model.date_grouping_is_stale(now_dt=far_future))
        self.assertFalse(self.model.refresh_date_grouping(now_dt=far_future))

        for mode in ("status", "type"):
            with self.subTest(mode=mode):
                self.model.set_grouped_view(True, mode=mode)
                self.assertFalse(
                    self.model.date_grouping_is_stale(now_dt=far_future),
                    f"{mode} sections do not depend on the current day",
                )
                self.assertFalse(self.model.refresh_date_grouping(now_dt=far_future))

    def test_newly_added_active_downloads_placed_behind_older_active_downloads(self):
        """When new downloads get added (e.g. from backlog), they are placed behind older active downloads."""
        from datetime import datetime, timedelta
        now = datetime.now().astimezone()
        t1 = (now - timedelta(minutes=10)).isoformat()
        t2 = (now - timedelta(minutes=8)).isoformat()
        t3 = (now - timedelta(minutes=6)).isoformat()
        t_completed = (now - timedelta(minutes=15)).isoformat()

        # Existing active downloads (e.g. Gosick 10, 09, 08) and completed ones
        older_active1 = DownloadEntry(id="ep10", filename="ep10.mp4", status="downloading", added_at=t1, queue_order=1)
        older_active2 = DownloadEntry(id="ep09", filename="ep09.mp4", status="downloading", added_at=t2, queue_order=2)
        older_queued = DownloadEntry(id="ep08", filename="ep08.mp4", status="queued", added_at=t3, queue_order=3)
        completed_item = DownloadEntry(id="ep01", filename="ep01.mp4", status="completed", added_at=t_completed, queue_order=0)

        self.model.set_grouped_view(True, mode="date")
        self.model.load_entries([older_active1, older_active2, older_queued, completed_item])

        # Active downloads start at row 1 (row 0 is TODAY header)
        self.assertEqual(self.model.data(self.model.index(1, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "1")
        self.assertEqual(self.model.data(self.model.index(2, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "2")
        self.assertEqual(self.model.data(self.model.index(3, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "3")
        self.assertEqual(self.model.get_entry(1).id, "ep10")
        self.assertEqual(self.model.get_entry(2).id, "ep09")
        self.assertEqual(self.model.get_entry(3).id, "ep08")

        # Now more episodes get added from backlog with a newer timestamp (now) and higher queue_order
        t_new = now.isoformat()
        new_ep11 = DownloadEntry(id="ep11", filename="ep11.mp4", status="queued", added_at=t_new, queue_order=4)
        new_ep12 = DownloadEntry(id="ep12", filename="ep12.mp4", status="queued", added_at=t_new, queue_order=5)

        self.model.add_entry(new_ep11)
        self.model.add_entry(new_ep12)

        # The new episodes must be BEHIND the older active downloads (rows 4 and 5), NOT at row 1!
        self.assertEqual(self.model.get_entry(1).id, "ep10", "ep10 must remain order 1")
        self.assertEqual(self.model.get_entry(2).id, "ep09", "ep09 must remain order 2")
        self.assertEqual(self.model.get_entry(3).id, "ep08", "ep08 must remain order 3")
        self.assertEqual(self.model.get_entry(4).id, "ep11", "ep11 must be behind older active downloads")
        self.assertEqual(self.model.get_entry(5).id, "ep12", "ep12 must be behind older active downloads")

        # Check queue order numbers
        self.assertEqual(self.model.data(self.model.index(1, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "1")
        self.assertEqual(self.model.data(self.model.index(2, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "2")
        self.assertEqual(self.model.data(self.model.index(3, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "3")
        self.assertEqual(self.model.data(self.model.index(4, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "4")
        self.assertEqual(self.model.data(self.model.index(5, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "5")

        # Completed item must be after all active downloads
        self.assertEqual(self.model.get_entry(6).id, "ep01")
        self.assertEqual(self.model.data(self.model.index(6, Col.QUEUE), Qt.ItemDataRole.DisplayRole), "")

    def test_mark_deleting_dims_and_disables_rows(self):
        """Deleting rows are marked, disabled (NoItemFlags), dimmed in text, and display Deleting..."""
        from my_idm.styles import Colors
        e1 = _make_entry("1", "bravo.zip", size=2000, progress=50.0, status="downloading", speed=500.0, eta=30.0)
        e2 = _make_entry("2", "alpha.iso", size=1000, progress=100.0, status="completed")
        e3 = _make_entry("3", "charlie.mp4", size=5000, progress=10.0, status="downloading", speed=1500.0)
        self.model.load_entries([e1, e2, e3])
        self.assertFalse(self.model.is_deleting("1"))

        # Mark "1" and "2" as deleting
        self.model.mark_deleting(["1", "2"])
        self.assertTrue(self.model.is_deleting("1"))
        self.assertTrue(self.model.is_deleting("2"))
        self.assertFalse(self.model.is_deleting("3"))

        row1 = self.model.row_for_id("1")
        row3 = self.model.row_for_id("3")
        idx1_name = self.model.index(row1, Col.NAME)
        idx1_status = self.model.index(row1, Col.STATUS)
        idx1_progress = self.model.index(row1, Col.PROGRESS)
        idx1_speed = self.model.index(row1, Col.SPEED)
        idx3_name = self.model.index(row3, Col.NAME)

        # Flags: deleting row must have NoItemFlags (not enabled, not selectable)
        self.assertEqual(self.model.flags(idx1_name), Qt.ItemFlag.NoItemFlags)
        # Non-deleting row has standard flags
        self.assertTrue(bool(self.model.flags(idx3_name) & Qt.ItemFlag.ItemIsEnabled))
        self.assertTrue(bool(self.model.flags(idx3_name) & Qt.ItemFlag.ItemIsSelectable))

        # Visual dimming: ForegroundRole returns Colors.TEXT_DISABLED for deleting rows
        fg1 = self.model.data(idx1_name, Qt.ItemDataRole.ForegroundRole)
        self.assertEqual(fg1, QColor(Colors.TEXT_DISABLED))
        fg1_status = self.model.data(idx1_status, Qt.ItemDataRole.ForegroundRole)
        self.assertEqual(fg1_status, QColor(Colors.TEXT_DISABLED))

        # Status text says "Deleting..."
        self.assertEqual(self.model.data(idx1_status, Qt.ItemDataRole.DisplayRole), "Deleting...")
        # Progress dictionary status is "deleting"
        prog_data = self.model.data(idx1_progress, Qt.ItemDataRole.DisplayRole)
        self.assertEqual(prog_data.get("status"), "deleting")
        # Speed and ETA are blanked to "—"
        self.assertEqual(self.model.data(idx1_speed, Qt.ItemDataRole.DisplayRole), "—")

        # Selection query excludes deleting rows
        selected_ids = self.model.get_selected_ids([idx1_name, idx3_name])
        self.assertEqual(selected_ids, ["3"])

        # Unmark
        self.model.unmark_deleting("1")
        self.assertFalse(self.model.is_deleting("1"))
        self.assertTrue(bool(self.model.flags(idx1_name) & Qt.ItemFlag.ItemIsEnabled))

    def test_remove_entry_cleans_up_deleting_state(self):
        """Removing an entry cleans it up from the deleting IDs set."""
        e1 = _make_entry("1", "bravo.zip")
        e2 = _make_entry("2", "alpha.iso")
        self.model.load_entries([e1, e2])
        self.model.mark_deleting(["1", "2"])
        self.assertTrue(self.model.is_deleting("1"))
        self.model.remove_entry("1")
        self.assertFalse(self.model.is_deleting("1"))
        self.assertTrue(self.model.is_deleting("2"))

    def test_set_move_progress_updates_progress_and_status_columns(self):
        """set_move_progress updates Col.PROGRESS and Col.STATUS while marked moving."""
        e1 = _make_entry("1", "bravo.zip", size=2000, progress=100.0, status="completed")
        self.model.load_entries([e1])
        self.model.mark_moving(["1"])
        row = self.model.row_for_id("1")
        idx_prog = self.model.index(row, Col.PROGRESS)
        idx_status = self.model.index(row, Col.STATUS)

        self.assertEqual(self.model.data(idx_prog), {"progress": 0.0, "status": "moving"})
        self.assertEqual(self.model.data(idx_status), "Moving...")

        self.model.set_move_progress("1", 42.5)
        self.assertEqual(self.model.data(idx_prog), {"progress": 42.5, "status": "moving"})
        self.assertEqual(self.model.data(idx_status), "Moving... (42.5%)")

        self.model.unmark_moving("1")
        self.assertEqual(self.model.data(idx_prog), {"progress": 100.0, "status": "completed"})

    def test_deleting_ignores_status_and_progress_updates(self):
        """Progress and status updates do not overwrite deleting state."""
        e1 = _make_entry("1", "bravo.zip", size=2000, progress=50.0, status="downloading")
        self.model.load_entries([e1])
        self.model.mark_deleting(["1"])
        row = self.model.row_for_id("1")
        idx_status = self.model.index(row, Col.STATUS)

        # Attempt to update progress
        self.model.update_progress("1", 1500, 2000, speed=1000.0, eta=5.0)
        self.assertEqual(self.model.data(self.model.index(row, Col.SPEED), Qt.ItemDataRole.DisplayRole), "—")

        # Attempt to update status
        self.model.update_status("1", "paused")
        self.assertEqual(self.model.data(idx_status, Qt.ItemDataRole.DisplayRole), "Deleting...")

    def test_deleting_excludes_speeds_from_aggregates(self):
        """Speeds of downloads pending deletion are excluded from aggregate speeds."""
        e1 = _make_entry("1", "bravo.zip", speed=500.0, status="downloading")
        e3 = _make_entry("3", "charlie.mp4", speed=1500.0, status="downloading")
        self.model.load_entries([e1, e3])  # e1: 500 B/s, e3: 1500 B/s
        self.assertEqual(self.model.get_aggregate_speeds(), (2000.0, 0.0))
        self.model.mark_deleting(["1"])
        self.assertEqual(self.model.get_aggregate_speeds(), (1500.0, 0.0))

    def test_mark_moving_dims_disables_and_unmarks_cleanly(self):
        """Marking a download as moving disables its row and shows Moving..., and unmarking restores it."""
        e1 = _make_entry("1", "huge_archive.iso", status="completed")
        self.model.load_entries([e1])
        self.assertFalse(self.model.is_moving("1"))
        self.assertFalse(self.model.is_pending("1"))

        self.model.mark_moving(["1"])
        self.assertTrue(self.model.is_moving("1"))
        self.assertTrue(self.model.is_pending("1"))

        row = self.model.row_for_id("1")
        idx_status = self.model.index(row, Col.STATUS)
        idx_prog = self.model.index(row, Col.PROGRESS)
        self.assertEqual(self.model.flags(idx_status), Qt.ItemFlag.NoItemFlags)
        self.assertEqual(self.model.data(idx_status, Qt.ItemDataRole.DisplayRole), "Moving...")
        self.assertEqual(self.model.data(idx_prog, Qt.ItemDataRole.DisplayRole)["status"], "moving")

        self.model.unmark_moving("1")
        self.assertFalse(self.model.is_moving("1"))
        self.assertFalse(self.model.is_pending("1"))
        self.assertNotEqual(self.model.flags(idx_status), Qt.ItemFlag.NoItemFlags)
        self.assertEqual(self.model.data(idx_status, Qt.ItemDataRole.DisplayRole), "Completed")

    def test_grouped_header_seeding_count_updates_on_status_change(self):
        """In date/type/name grouped modes, stopping seeding updates section_seeding_count on the header."""
        from datetime import datetime
        now_iso = datetime.now().astimezone().isoformat()
        entries = [
            _make_entry(f"s{i}", f"torrent_{i}.iso", status="seeding", added_at=now_iso)
            for i in range(4)
        ]
        self.model.set_grouped_view(True, mode="date")
        self.model.load_entries(entries)

        hdr_rows = self.model.get_section_header_row_indices()
        self.assertTrue(hdr_rows)
        hdr = self.model.get_section_header(hdr_rows[0])
        self.assertEqual(hdr.section_seeding_count, 4)

        changed_rows = []
        self.model.dataChanged.connect(lambda tl, br, _r=None: changed_rows.append((tl.row(), br.row())))

        for i in range(4):
            self.model.update_status(f"s{i}", "completed")

        hdr = self.model.get_section_header(hdr_rows[0])
        self.assertEqual(hdr.section_seeding_count, 0)
        self.assertIn((hdr_rows[0], hdr_rows[0]), changed_rows)

        # Also verify refresh_entry updates section_seeding_count
        refreshed = _make_entry("s0", "torrent_0.iso", status="seeding", added_at=now_iso)
        self.model.refresh_entry("s0", refreshed)
        hdr = self.model.get_section_header(hdr_rows[0])
        self.assertEqual(hdr.section_seeding_count, 1)

    def test_multiselect_queue_filter_and_signals(self):
        """Model supports filtering multiple queues and emits queue_filter_changed signal."""
        e1 = _make_entry("1", "one.zip", queue_id="q1")
        e2 = _make_entry("2", "two.zip", queue_id="q2")
        e3 = _make_entry("3", "three.zip", queue_id="q3")
        self.model.set_queue_names({"q1": "Queue 1", "q2": "Queue 2", "q3": "Queue 3"})
        self.model.load_entries([e1, e2, e3])

        received = []
        self.model.queue_filter_changed.connect(lambda f: received.append(f))

        # 1. Filter to 2 queues (hide q3)
        self.model.set_queue_filter({"q1", "q2"})
        self.assertEqual(len(received), 1)
        self.assertEqual(received[-1], {"q1", "q2"})
        self.assertTrue(self.model.is_queue_filtered())
        self.assertEqual(self.model.rowCount(), 2)
        visible_ids = {self.model.get_entry(r).id for r in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"1", "2"})

        # 2. Filter to 1 queue (hide q2 as well)
        self.model.set_queue_filter({"q1"})
        self.assertEqual(len(received), 2)
        self.assertEqual(received[-1], {"q1"})
        self.assertEqual(self.model.rowCount(), 1)
        self.assertEqual(self.model.get_entry(0).id, "1")

        # 3. Unhide q3 -> {"q1", "q3"}
        self.model.set_queue_filter({"q1", "q3"})
        self.assertEqual(len(received), 3)
        self.assertEqual(received[-1], {"q1", "q3"})
        visible_ids = {self.model.get_entry(r).id for r in range(self.model.rowCount())}
        self.assertEqual(visible_ids, {"1", "3"})

        # 4. Clear filter via clear_filters
        self.model.clear_filters()
        self.assertEqual(len(received), 4)
        self.assertIsNone(received[-1])
        self.assertFalse(self.model.is_queue_filtered())
        self.assertEqual(self.model.rowCount(), 3)


class TestNameGroupedSorting(unittest.TestCase):
    def setUp(self):
        self.model = DownloadTableModel()

    def test_name_grouped_natural_sort_and_group_sorting(self):
        # Anime series with episode numbers that would fail standard lexicographic sort (10 before 2)
        e1 = _make_entry("1", "[Subs] My Anime - 01 [1080p].mkv", size=100)
        e2 = _make_entry("2", "[Subs] My Anime - 02 [1080p].mkv", size=200)
        e10 = _make_entry("10", "[Subs] My Anime - 10 [1080p].mkv", size=300)

        # Another series
        b1 = _make_entry("b1", "[Group] Another Series - 01.mkv", size=50)
        b2 = _make_entry("b2", "[Group] Another Series - 02.mkv", size=60)

        self.model.load_entries([e10, e1, b2, e2, b1])
        self.model.set_grouped_view(True, "name")
        
        # Expand sections for testing (name-based sections are collapsed by default)
        self.model.expand_all_sections()

        # Sort by Name ascending
        self.model.sort(Col.NAME, Qt.SortOrder.AscendingOrder)

        # Should have 2 groups: "Another Series" and "My Anime"
        header_rows = self.model.get_section_header_row_indices()
        self.assertEqual(len(header_rows), 2)
        h0 = self.model._entries[header_rows[0]]
        h1 = self.model._entries[header_rows[1]]
        self.assertEqual(h0.section_title, "Another Series")
        self.assertEqual(h1.section_title, "My Anime")

        # Check natural sorting of episodes within "My Anime" group: e1, e2, e10
        # header 1 is at header_rows[1]
        my_anime_items = [
            self.model._entries[r].id
            for r in range(header_rows[1] + 1, self.model.rowCount())
        ]
        self.assertEqual(my_anime_items, ["1", "2", "10"])

        # Sort by Name descending
        self.model.sort(Col.NAME, Qt.SortOrder.DescendingOrder)
        header_rows_desc = self.model.get_section_header_row_indices()
        h0_desc = self.model._entries[header_rows_desc[0]]
        h1_desc = self.model._entries[header_rows_desc[1]]
        self.assertEqual(h0_desc.section_title, "My Anime")
        self.assertEqual(h1_desc.section_title, "Another Series")

        # In descending order, episodes within My Anime: 10, 2, 1
        my_anime_desc_items = [
            self.model._entries[r].id
            for r in range(header_rows_desc[0] + 1, header_rows_desc[1])
        ]
        self.assertEqual(my_anime_desc_items, ["10", "2", "1"])

    def test_collapse_expand_preserves_downloading_status(self):
        """Collapsing and expanding a section must not revert downloading items to queued."""
        e1 = _make_entry("1", "Anime Show - 01.mkv", size=1000, status="queued")
        e2 = _make_entry("2", "Anime Show - 02.mkv", size=1000, status="queued")

        self.model.load_entries([e1, e2])
        self.model.set_grouped_view(True, "name")
        self.model.expand_all_sections()

        # Simulate download starting for e1
        self.model.update_status("1", "downloading")
        fresh1 = _make_entry("1", "Anime Show - 01.mkv", size=1000, status="downloading", speed=500000, progress=50.0)
        self.model.refresh_entry("1", fresh1)
        self.model.update_progress("1", 500, 1000, 500000, 10.0)

        # Verify initial downloading state
        row1 = self.model._id_to_row["1"]
        self.assertEqual(self.model.data(self.model.index(row1, Col.STATUS)), "Downloading")
        self.assertEqual(self.model.data(self.model.index(row1, Col.PROGRESS))["status"], "downloading")

        # Collapse the section
        sec_id = self.model._entry_section_id(fresh1)
        self.assertIsNotNone(sec_id)
        self.model.set_section_collapsed(sec_id, True)
        self.assertTrue(self.model.is_section_collapsed(sec_id))

        # Progress continues while collapsed
        self.model.update_progress("1", 600, 1000, 600000, 8.0)

        # Expand the section
        self.model.set_section_collapsed(sec_id, False)
        self.assertFalse(self.model.is_section_collapsed(sec_id))

        # Verify that row1 still shows Downloading (not Queued)
        row1_after = self.model._id_to_row["1"]
        self.assertEqual(self.model.data(self.model.index(row1_after, Col.STATUS)), "Downloading")
        prog1 = self.model.data(self.model.index(row1_after, Col.PROGRESS))
        self.assertEqual(prog1["status"], "downloading")
        self.assertEqual(prog1["progress"], 60.0)

        # Now test transitioning status while collapsed
        self.model.set_section_collapsed(sec_id, True)
        self.model.update_status("2", "downloading")
        fresh2 = _make_entry("2", "Anime Show - 02.mkv", size=1000, status="downloading", speed=400000, progress=20.0)
        self.model.refresh_entry("2", fresh2)
        self.model.update_progress("2", 200, 1000, 400000, 15.0)

        # Expand section and verify e2 shows Downloading
        self.model.set_section_collapsed(sec_id, False)
        row2 = self.model._id_to_row["2"]
        self.assertEqual(self.model.data(self.model.index(row2, Col.STATUS)), "Downloading")
        prog2 = self.model.data(self.model.index(row2, Col.PROGRESS))
        self.assertEqual(prog2["status"], "downloading")
        self.assertEqual(prog2["progress"], 20.0)

    def test_name_and_anime_title_groups_merged_without_duplicates(self):
        """Test that name-based and anime_title metadata-based entries merge into a single group."""
        from my_idm.download_model import _group_entries_by_name

        # Filename-based entries (no anime_title metadata)
        e1 = _make_entry("1", "AnimePahe_Link Click Season 3_-_08_720p_SubsPlease.mp4")
        e2 = _make_entry("2", "AnimePahe_Link Click Season 3_-_09_720p_SubsPlease.mp4")

        # Metadata-based entry (with anime_title)
        e3 = _make_entry("3", "AnimePahe_Link Click Season 3_-_10_720p_SubsPlease.mp4")
        e3.metadata = {"anime_title": "Link Click Season 3"}

        # Another series with both kinds of entries
        e4 = _make_entry("4", "AnimePahe_Re ZERO -Starting Life in Another World- Season 4_-_80_720p_EngDub.mp4")
        e5 = _make_entry("5", "AnimePahe_Re ZERO -Starting Life in Another World- Season 4_-_81_720p_EngDub.mp4")
        e6 = _make_entry("6", "AnimePahe_Re ZERO -Starting Life in Another World- Season 4_-_82_720p_EngDub.mp4")
        e6.metadata = {"anime_title": "Re ZERO -Starting Life in Another World- Season 4"}

        entries = [e1, e2, e3, e4, e5, e6]
        groups = _group_entries_by_name(entries)

        # There should be exactly 2 groups, not 4 (no duplicate "(2)" groups)
        self.assertEqual(len(groups), 2)
        group_keys = list(groups.keys())
        self.assertTrue(any("Link Click Season 3" in k for k in group_keys))
        self.assertFalse(any("(2)" in k for k in group_keys))

        # Check that e1, e2, e3 are all in the Link Click group
        link_click_group = next(v for k, v in groups.items() if "Link Click" in k)
        self.assertEqual(len(link_click_group), 3)
        self.assertEqual({e.id for e in link_click_group}, {"1", "2", "3"})

        # Check that e4, e5, e6 are all in the Re ZERO group
        re_zero_group = next(v for k, v in groups.items() if "Re ZERO" in k)
        self.assertEqual(len(re_zero_group), 3)
        self.assertEqual({e.id for e in re_zero_group}, {"4", "5", "6"})

        # Now test within the DownloadTableModel in grouped view
        self.model.load_entries([e1, e2, e3])
        self.model.set_grouped_view(True, "name")

        # By default sections are collapsed -> exactly 1 section header row
        self.assertEqual(self.model.rowCount(), 1)
        self.assertTrue(self.model.is_section_header_row(0))
        header_title = self.model._entries[0].section_title
        self.assertIn("Link Click Season 3", header_title)
        self.assertNotIn("(2)", header_title)

        # Expand the section -> 1 header + 3 entries = 4 rows
        self.model.expand_all_sections()
        self.assertEqual(self.model.rowCount(), 4)
        entry_ids = [self.model._entries[r].id for r in range(1, 4)]
        self.assertEqual(set(entry_ids), {"1", "2", "3"})

    def test_group_name_fixed_from_anime_title(self):
        """Group name is resolved to clean anime_title from metadata even if filenames have underscores."""
        from my_idm.download_model import _group_entries_by_name

        e1 = _make_entry("1", "AnimePahe_Detective_Conan_-_1214_720p_SubsPlease.mp4")
        e2 = _make_entry("2", "AnimePahe_Detective_Conan_-_1215_720p_SubsPlease.mp4")
        e3 = _make_entry("3", "AnimePahe_Detective_Conan_-_1216_720p_SubsPlease.mp4")
        e3.metadata = {"anime_title": "Detective Conan"}

        groups = _group_entries_by_name([e1, e2, e3])
        self.assertEqual(len(groups), 1)
        self.assertIn("Detective Conan", groups)
        self.assertEqual(len(groups["Detective Conan"]), 3)

    def test_single_entry_moves_out_of_uncategorized_when_second_episode_arrives(self):
        """A single item in Uncategorized moves into the named group when a 2nd episode arrives."""
        # Episode 25 alone with no anime_title metadata
        e25 = _make_entry("25", "AnimePahe_Ranma \u00bd (2024) Season 3_-_25_720p_EngDub.mp4")
        self.model.load_entries([e25])
        self.model.set_grouped_view(True, "name")

        # Because it's alone without show_title metadata, it starts in Uncategorized
        header_rows = self.model.get_section_header_row_indices()
        self.assertEqual(len(header_rows), 1)
        self.assertEqual(self.model._entries[header_rows[0]].section_title.upper(), "UNCATEGORIZED")

        # Now 2nd episode arrives (Episode 26 with anime_title metadata)
        e26 = _make_entry("26", "AnimePahe_Ranma \u00bd (2024) Season 3_-_26_720p_EngDub.mp4")
        e26.metadata = {"anime_title": "Ranma \u00bd (2024) Season 3"}
        self.model.add_entry(e26)

        # Both entries should now be grouped together under Ranma ½ (2024) Season 3
        # and NOT in Uncategorized
        header_rows = self.model.get_section_header_row_indices()
        self.assertEqual(len(header_rows), 1)
        h_title = self.model._entries[header_rows[0]].section_title
        self.assertIn("Ranma", h_title)
        self.assertIn("Season 3", h_title)

        self.model.expand_all_sections()
        self.assertEqual(self.model.rowCount(), 3)  # 1 header + 2 entries
        row_ids = [self.model._entries[r].id for r in range(1, 3)]
        self.assertEqual(set(row_ids), {"25", "26"})


class TestNameGroupingInternals(unittest.TestCase):
    """The pure helpers behind name grouping, and the invariants they carry."""

    def setUp(self):
        self.model = DownloadTableModel()

    def test_show_title_keys_win_in_a_fixed_order_and_generic_titles_do_not(self):
        """show_title > series_title > series_name > anime_title; title/name never group."""
        from my_idm.download_model import _group_entries_by_name

        e = _make_entry("1", "whatever-filename-01.mkv")
        e.metadata = {
            "name": "Generic Name",
            "title": "Generic Title",
            "anime_title": "Anime Title",
            "series_name": "Series Name",
            "series_title": "Series Title",
            "show_title": "Show Title",
        }
        # The chain is walked in order, so removing the highest key promotes the next.
        for expected, key in (("Show Title", "show_title"), ("Series Title", "series_title"),
                              ("Series Name", "series_name"), ("Anime Title", "anime_title")):
            self.assertEqual(list(_group_entries_by_name([e]).keys()), [expected])
            e.metadata.pop(key)

        # title and name are deliberately NOT group keys: a lone entry that only
        # has them is merged into Uncategorized rather than keeping its own section.
        groups = _group_entries_by_name([e])
        self.assertEqual([k.upper() for k in groups], ["UNCATEGORIZED"])
        self.assertNotIn("Generic Title", groups)
        self.assertNotIn("Generic Name", groups)

    def test_a_singleton_with_a_show_title_keeps_its_own_group(self):
        """A lone entry with an explicit title is a group, not an Uncategorized row."""
        from my_idm.download_model import _group_entries_by_name

        e = _make_entry("1", "one-off-file.mkv")
        e.metadata = {"anime_title": "Solo Show"}
        groups = _group_entries_by_name([e])
        self.assertEqual(list(groups.keys()), ["Solo Show"])

        # A singleton whose normalised key collides with an existing multi-entry
        # group merges into that group instead of forming its own.
        e2 = _make_entry("2", "Solo Show - 01.mkv")
        e3 = _make_entry("3", "Solo Show - 02.mkv")
        groups = _group_entries_by_name([e2, e3, e])
        self.assertEqual(list(groups.keys()), ["Solo Show"])
        self.assertEqual(len(groups["Solo Show"]), 3)

    def test_edit_distance_threshold_is_inclusive_at_ten_percent(self):
        """distance <= max_len * 0.1 is the rule, so exactly 10% still groups."""
        from my_idm.download_model import _levenshtein_distance, _names_are_similar

        self.assertEqual(_levenshtein_distance("abcd", "abce"), 1)
        self.assertEqual(_levenshtein_distance("", "abc"), 3)
        self.assertEqual(_levenshtein_distance("same", "same"), 0)

        # 1 substitution in 10 characters is exactly the threshold.
        self.assertTrue(_names_are_similar("abcdefghij", "abcdefghix"))
        # 3 substitutions in 17 characters is ~17.6% — over it.
        self.assertFalse(_names_are_similar("abcdefghijklmnopq", "xbcdxfghijklmnxpq"))
        self.assertFalse(_names_are_similar("", "abc"))
        self.assertFalse(_names_are_similar("abc", ""))

    def test_the_just_outside_case_stays_two_sections(self):
        """The boundary above is enforced at group level, not only in the helper."""
        from my_idm.download_model import _group_entries_by_name

        # One substitution in 17 characters is ~5.9% — inside the threshold.
        inside = [_make_entry("1", "abcdefghijklmnopq - 01.mkv"),
                  _make_entry("2", "abcdefghixklmnopq - 02.mkv")]
        inside_groups = _group_entries_by_name(inside)
        self.assertEqual(list(inside_groups), ["abcdefghijklmnopq"])

        # Three substitutions in 17 characters is ~17.6% — outside it, so the
        # pair does not form its own section and both singletons fall through to
        # Uncategorized while the similar pair keeps its named group.
        entries = inside + [_make_entry("3", "xbcdxfghijklmnxpq - 03.mkv")]
        groups = _group_entries_by_name(entries)
        self.assertEqual(list(groups), ["abcdefghijklmnopq", "Uncategorized"])
        self.assertEqual([e.id for e in groups["abcdefghijklmnopq"]], ["1", "2"])
        self.assertEqual([e.id for e in groups["Uncategorized"]], ["3"])

    def test_strip_keywords_falls_back_when_the_assets_file_is_unusable(self):
        """A missing/unreadable strip-keywords file degrades to the builtin list."""
        import my_idm.download_model as dm

        with patch.object(dm.Path, "exists", return_value=False):
            dm._COMPILED_STRIP_REGEX = None
            try:
                pattern = dm._get_strip_keywords_pattern()
                stripped = pattern.sub("", "My Show S01 1080p x264 WEB-DL ENG.mkv")
                self.assertNotIn("1080p", stripped)
                self.assertNotIn("x264", stripped)
                self.assertNotIn("WEB-DL", stripped.upper())
                self.assertIn("My Show", stripped)
            finally:
                dm._COMPILED_STRIP_REGEX = None

    def test_strip_keywords_skips_comments_and_blank_lines(self):
        """A '#keyword' line is a comment, not a keyword to strip."""
        import tempfile
        import my_idm.download_model as dm

        with tempfile.TemporaryDirectory() as tmp:
            assets = Path(tmp) / "assets" / "strip_keywords.txt"
            assets.parent.mkdir(parents=True)
            assets.write_text(
                "# 1080p is commented out\n\nzzuniquejunk\nweb-dl\n", encoding="utf-8"
            )
            # The loader resolves the assets path from its own module file, so
            # pointing __file__ at a temp package exercises the real file branch.
            dm._COMPILED_STRIP_REGEX = None
            with patch.object(dm, "__file__", str(Path(tmp) / "my_idm" / "download_model.py")):
                pattern = dm._get_strip_keywords_pattern()
                # "1080p" is commented out, so it is NOT a keyword here.
                self.assertIsNone(pattern.search("1080p"))
                self.assertIsNotNone(pattern.search("zzuniquejunk"))
                self.assertIsNotNone(pattern.search("WEB-DL"))
            dm._COMPILED_STRIP_REGEX = None

    def test_longer_keywords_win_over_their_own_prefixes(self):
        """'dts-hd' must strip as one token, leaving no '-HD' residue."""
        import my_idm.download_model as dm

        dm._COMPILED_STRIP_REGEX = None
        try:
            pattern = dm._get_strip_keywords_pattern()
            stripped = pattern.sub("", "My Show S01 DTS-HD MA 1080p.mkv")
            self.assertNotRegex(stripped, r"(?i)dts")
            self.assertNotRegex(stripped, r"(?i)\bhd\b")
            self.assertNotRegex(stripped, r"-+\s*$")
            self.assertIn("My Show", stripped)
        finally:
            dm._COMPILED_STRIP_REGEX = None

    def test_extract_show_name_fast_path_and_structural_patterns(self):
        from my_idm.download_model import _extract_show_name

        self.assertEqual(
            _extract_show_name("AnimePahe_Detective_Conan_-_1214_720p_SubsPlease.mp4"),
            "Detective Conan",
        )
        self.assertEqual(
            _extract_show_name("animepahe ranma 1 2 - 07 1080p.mkv"),
            "ranma 1 2",
        )
        # Structural fallback when the AnimePahe marker is absent
        name = _extract_show_name("Frieren S01E01 [1080p][Multiple Subtitle].mkv")
        self.assertIn("Frieren", name)
        self.assertNotIn("1080p", name)
        name = _extract_show_name("Some Show - Episode 12 - WEB-DL.mkv")
        self.assertIn("Some Show", name)
        self.assertNotIn("Episode", name)
        self.assertEqual(_extract_show_name(""), "")
        # A release-group tail is dropped, not kept as part of the title
        name = _extract_show_name("Some Show 01 1080p -GROUP.mkv")
        self.assertIn("Some Show", name)
        self.assertNotIn("GROUP", name)

    def test_renaming_a_file_regroups_the_name_section(self):
        """Filename resolution must move the row, not just relabel it.

        Name sections start collapsed, so the renamed row is normally *not* in
        _id_to_row: a regroup gated on the visible row never ran at all, and the
        table kept showing the pre-rename grouping until the next full reset.
        """
        e1 = _make_entry("1", "Alpha Show - 01.mkv", size=100)
        e2 = _make_entry("2", "Alpha Show - 02.mkv", size=100)
        e3 = _make_entry("3", "Beta Show - 01.mkv", size=100)
        e4 = _make_entry("4", "Beta Show - 02.mkv", size=100)
        self.model.load_entries([e1, e2, e3, e4])
        self.model.set_grouped_view(True, "name")

        def headers():
            return {self.model._entries[r].section_title: self.model._entries[r].section_count
                    for r in self.model.get_section_header_row_indices()}

        # Sections are collapsed by default, so the payload rows are not in the
        # index — this is the state the regression happened in.
        self.assertEqual(headers(), {"Alpha Show": 2, "Beta Show": 2})

        self.model.update_filename("3", "Alpha Show - 03.mkv")
        self.assertEqual(headers(), {"Alpha Show": 3, "Uncategorized": 1})
        row = self.model._id_to_row.get("3")
        self.assertIsNone(row, "the moved file is inside a collapsed section")
        for entry in (e1, e2, e3):
            self.assertEqual(
                self.model._entry_section_id(entry), "name_Alpha Show")

        # A user rename follows the same path, and a still-collapsed section
        # must regroup too: the renamed file joins Beta, leaving two pairs.
        self.model.rename_entry("1", "Beta Show - 03.mkv")
        self.assertEqual(headers(), {"Alpha Show": 2, "Beta Show": 2})

    def test_the_reverse_map_is_authoritative_over_a_recomputation(self):
        """A progress update must land on the header the row was actually filed under."""
        e1 = _make_entry("1", "abcdefghij - 01.mkv", size=100)
        e2 = _make_entry("2", "abcdefghix - 02.mkv", size=100)
        self.model.load_entries([e1, e2])
        self.model.set_grouped_view(True, "name")
        header_rows = self.model.get_section_header_row_indices()
        self.assertEqual(len(header_rows), 1, "the two files are one edit-distance group")
        section_id = self.model._entries[header_rows[0]].section_id

        for entry in (e1, e2):
            # A naive recomputation from the filename would key each file itself;
            # the reverse map must report the group the model actually assigned.
            self.assertEqual(self.model._entry_section_id(entry), section_id)


if __name__ == "__main__":
    unittest.main()




