# User Guide

Welcome to **My-IDM** — a full-featured download manager with a dark-themed GUI.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Adding Downloads](#adding-downloads)
  - [.torrent Drag-and-Drop, File Association & Watched Folder](#torrent-drag-and-drop-file-association--watched-folder)
  - [YouTube & Video-Site Downloads](#youtube--video-site-downloads)
- [Managing Downloads](#managing-downloads)
  - [Named Queues & Concurrency Budgets](#named-queues--concurrency-budgets)
- [Bottom Details Panel](#bottom-details-panel)
- [Statistics](#statistics)
- [Preferences & Settings](#preferences--settings)
- [Browser Integration (Chrome / Brave / Edge / Firefox)](#browser-integration-chrome--brave--edge--firefox)
- [Dedicated Feature Guides](#dedicated-feature-guides)
- [VPN & Network Settings](#vpn--network-settings)
- [Antivirus & Malware Scanning](#antivirus--malware-scanning)
- [Backlog Files](#backlog-files)
- [Keyboard Shortcuts](#keyboard-shortcuts)
- [Command-Line Options](#command-line-options)
- [Data & File Locations](#data--file-locations)
- [Troubleshooting](#troubleshooting)

---

## Getting Started

### Prerequisites

- Python 3.11 or later
- `pip` package manager
- `ffmpeg` on your `PATH` (or configured in Preferences) — only needed to merge YouTube
  video + audio streams. Not required for audio-only or regular downloads.

### Installation

```bash
# Install dependencies from requirements.txt
pip install -r requirements.txt
```

> **Note:** `libtorrent` is optional. If it cannot be installed on your system, the app will still work for HTTP downloads — torrent support will be disabled.

### Launch

```bash
python -m my_idm.main
```

The main window opens with an empty download list. The status bar at the bottom shows "Ready" and "0 download(s)".

---

## Adding Downloads

### Add a Download (URL, Magnet Link, or .torrent File)

1. Click **➕ Add Download** in the toolbar (or press **Ctrl+N**).
2. The dialog **automatically detects and prefills** any valid URL, magnet link, or `.torrent` file path found in your clipboard (with the text pre-selected for quick replacement). Copied URLs are verified via a safe probe before capture, ensuring HTML web pages are never captured as files by accident.
3. For `.torrent` files, you can paste the file path directly, click **Browse .torrent …** (or use File → **Add Torrent File…** / **Ctrl+T**), or drag and drop files directly onto the window.
4. Choose a save directory (prefilled with your configured default or last used directory). Check **"Set as default download folder"** to permanently save this folder as your new default.
5. Optionally assign the download to a specific [Named Queue](#named-queues--concurrency-budgets).
6. Set the number of segments for parallel downloading (1–32, default 8 for HTTP).
7. Click **Download** (or press Enter).

### .torrent Drag-and-Drop, File Association & Watched Folder

In addition to the Add Download dialog, My-IDM supports three fast ingress paths for `.torrent` files:
- **Drag-and-Drop**: Drag one or more `.torrent` files directly from File Explorer into the main My-IDM window or download table to immediately open the Add Download dialog with the payload pre-selected.
- **OS File Association**: Under **Preferences → BitTorrent**, enable **"Open .torrent files with My-IDM"**. This registers My-IDM with your operating system (Windows, Linux, macOS) so double-clicking `.torrent` files opens them in My-IDM. Dedicated **Repair Registration** and **Open Default Apps Settings** buttons assist with OS file associations.
- **Watched Folder**: Enable folder watching in **Preferences → BitTorrent** to automatically scan a designated folder (e.g. `Downloads/torrents/`). When a `.torrent` file is saved there, My-IDM picks it up within seconds, adds it to the active queue, and optionally moves the source `.torrent` to Trash to keep the watched directory clean. Files older than the configured age limit (default 3 days) are ignored to prevent re-importing old history.

### Supported Input Types

| Input | Example | Type |
|-------|---------|------|
| HTTP/HTTPS URL | `https://example.com/file.zip` | HTTP segmented download |
| Magnet link | `magnet:?xt=urn:btih:HASH&dn=name` | Torrent via libtorrent |
| `.torrent` file path | `D:\Torrents\file.torrent` | Torrent via libtorrent |
| YouTube / video-site URL | `https://www.youtube.com/watch?v=…` | Routed to the YouTube downloader (see below) |

### YouTube & Video-Site Downloads

My-IDM does not implement YouTube's protocols itself — it delegates all extraction to
[`yt-dlp`](https://github.com/yt-dlp/yt-dlp), and plays the result through one of two engines.

#### Opening the dialog

1. **Paste** — open **Add Download** (<kbd>Ctrl</kbd>+<kbd>N</kbd>) and paste a YouTube link. A banner
   appears: click **Open YouTube Downloader**.
2. **Menu** — **Tools → Download YouTube Video…** (<kbd>Ctrl</kbd>+<kbd>Y</kbd>).
3. **System tray** — right-click the tray icon → **➕ Add Download…**, or **ℹ️ About My-IDM**.

Supported link shapes include `youtube.com/watch?v=…`, `youtu.be/…`, `/shorts/…`, `/embed/…`,
`/live/…`, and `/playlist?list=…`.

#### Analyzing

Click **Analyze ▶**. The video's title, uploader, duration, upload date, and thumbnail are
fetched along with the list of available formats. For a playlist or channel you get a
checkbox list instead; **Select all** / **Clear** toggle it.

#### Choosing quality

| Preset | Selector | Notes |
|--------|----------|-------|
| Best available | `bestvideo*+bestaudio/best` | Default |
| Best 1080p / 720p / 480p / 360p | `bestvideo[height<=N]+bestaudio/best` | Caps the vertical resolution |
| Audio only (M4A / Opus) | `bestaudio[ext=…]/bestaudio` | No ffmpeg needed |

The format table labels each row with the engine that will handle it:

| Label | Meaning |
|-------|---------|
| `A (audio)` | Audio-only stream — downloaded by My-IDM's own engine, with segments, resume, throttle, and VPN/Tor support |
| `A (fast)` | A combined video+audio file (rare on YouTube) — also My-IDM's engine |
| `B (merge)` | Video-only stream — downloaded by yt-dlp and merged with ffmpeg |

> [!IMPORTANT]
> YouTube serves video and audio as **separate** streams and no longer offers combined files, so
> **video downloads always use yt-dlp + ffmpeg**. Only audio-only formats use My-IDM's engine.
> ffmpeg is auto-detected on your `PATH`; if it is missing, the dialog warns that merging is
> unavailable. Its location can be set in **Preferences → External Tools → YouTube**.

For playlists, the quality preset applies to **every** selected video — the per-format table is
hidden because only the first video's formats are resolved (listing a playlist costs at most two
requests regardless of how many videos it holds).

#### Options

- **Embed thumbnail** — writes the thumbnail into the file (needs ffmpeg).
- **Download and embed subtitles** — with a comma-separated language list, e.g. `en, ja`.
- **Save to** — defaults to the last used directory.

#### Deleting a video download

Deleting a YouTube download mid-transfer also removes yt-dlp's scratch files (`.part`, `.ytdl`,
and per-format `.fNNN` fragments) after waiting for the worker to release them. If a stray
`.part` file is ever left behind, close the app first — Windows locks files held by the worker.

#### Private, age-restricted, and geo-restricted videos

These need a cookie source. Set one under **Preferences → External Tools → YouTube → Cookie
source**, and route geo-restricted videos through **VPN** or **Tor** in
**Preferences → Network & Privacy**.

> [!WARNING]
> Reading browser cookies exposes your account credentials to `yt-dlp`. Use a throwaway account.

#### Updating yt-dlp

**Preferences → External Tools → YouTube → Update yt-dlp** runs `pip install -U yt-dlp`, or
`yt-dlp -U` when only the standalone binary is available. The same panel shows the detected
version and a live ✓/✗ for both `yt-dlp` and `ffmpeg`.

### Duplicate Detection

My-IDM automatically detects duplicates:

- **HTTP downloads** are matched by URL
- **Torrents** are matched by info-hash

If you add a URL that already exists:
- If **completed** → the add is silently ignored
- If **paused / errored / queued** → the existing download is automatically resumed
- If **already downloading** → no duplicate is created

---

## Managing Downloads

### Pause & Resume

- Select one or more downloads in the list
- Click **⏸** (Pause icon on toolbar) or press **Space** to pause
- Click **▶** (Play/Resume icon on toolbar) or press **Ctrl+R** to resume
- The Edit menu and right-click context menu also provide full text **Resume** and **Pause** actions.

Paused downloads save their progress to disk:
- **HTTP**: Per-segment byte offsets are saved to the database. On resume, only the remaining bytes are fetched.
- **Torrents**: Fast-resume data is saved to `~/.my-idm/fastresume/`. On resume, libtorrent picks up from where it left off.

### Delete

1. Select one or more downloads
2. Click **🗑 Delete** or press **Delete**
3. A confirmation dialog appears with the option **"Also delete downloaded files from disk"**
4. Click **Delete** to confirm

### Move

1. Select one or more downloads
2. Click **📂 Move** in the toolbar
3. Choose a new save directory
4. Click **Move**

Moving works without breaking active downloads:
- **HTTP**: The download is paused → file is physically moved → database is updated → download resumes
- **Torrents**: `libtorrent` handles `move_storage()` natively — no interruption needed

### Recheck

1. Select one or more downloads
2. Click **🔄 Recheck** in the toolbar

Rechecking verifies existing files:
- **Torrents**: Runs `force_recheck()` — libtorrent verifies every piece against its hash
- **HTTP**: Compares file size on disk vs. the expected total size. A single-file download that
  already has a recorded SHA-256 checksum is hashed again and compared, so on-disk corruption is
  caught even when the size is right (a mismatch marks the download `Error ⚠` and it must be
  resumed by hand — My-IDM will not silently re-download over a file it cannot trust).

**Automatic Verification of Completed Files**: My-IDM verifies all completed downloads on disk both at application startup and periodically in the background (every 60 seconds). If a file was moved, renamed, or deleted outside of My-IDM, its status automatically transitions to `File not found ⚠`. It is also verified whenever you attempt to open the file.

**Recheck is the way back from "File not found".** Unlike the other file actions (Open File, Open Folder, Move, Rename, Delete File, Malware Scan), which are greyed out for a `File not found` row because there is no file to act on, **Recheck stays enabled** — it is the one action that looks *at* the disk. Restore or move the file back and click Recheck: if it is complete the row returns to `Completed`, if it is partial it goes to `Paused` with the real byte count, and if it really is still gone the row goes to `Paused` with a "File not found" reason. A recheck never starts downloading on its own — it inspects. You can also click **Resume** to redownload missing files from their source.

**Delete File** removes the file from disk but keeps the row, then performs a recheck: the
download is stopped, the file is sent to the Trash, partial segments are cleared, and the row
settles at 0% **paused** — ready to be resumed whenever you want it again.

### Open File / Open Folder

- **📄 Open File** (Enter) — Opens the downloaded file with the default application
- **📁 Open Folder** (Ctrl+O) — Opens the containing folder in Explorer with the file selected

### Export Selected as CSV

1. Select one or more downloads in the table.
2. Select **Tools → 📄 Export Selected as CSV…** or choose **Export Selected as CSV…** from the right-click context menu.
3. Choose a destination file. The CSV file is generated with two columns:
   - `Name`: Resolved/original download name.
   - `URL/Magnet`: Source direct URL or magnet URI.

### Grouped View & Collapsible Sections

1. Toggle **View → 🗂️ Grouped View → On** from the menu bar to enable or disable sectioned partitioning.
2. Select the grouping strategy directly under **View → 🗂️ Grouped View**. The four strategy
   entries are greyed out while grouping is **Off**, in both this menu and
   **Preferences → 👁️ Views & Columns**, because a flat table has nothing to group by. Turn
   grouping on first to choose one. Your choice is remembered while it is off and restored when
   you switch it back on:
   - **Status Grouping**: Groups downloads into 3 collapsible sections:
     - **Active**: Items in `fetching metadata`, `queued`, `downloading`, `paused`, `stalled`, or `error` states.
     - **Seeding**: Items actively seeding in the BitTorrent swarm.
     - **Inactive**: Items in `completed`, `stopped`, `file_not_found`, or `suspended` states.
   - **Date Grouping**: Groups downloads based on the latest of their `added_at`, `completed_at`, and `last_tried_at` timestamps into 5 collapsible sections:
     - **Today**: Active or completed today.
     - **Yesterday**: Active or completed yesterday.
     - **Last 7 Days**: Active or completed within the last 7 days.
     - **Last 30 Days**: Active or completed within the last 30 days.
     - **Older**: Older downloads or downloads without timestamps.
  - **File Type Grouping**: Groups by what the file is rather than when it was added, into 7 collapsible
    sections:
    - **Video**, **Audio**, **Archives**, **Documents**, **Photos**, **Executables**, and
      **General** for anything else.
    - **Executables** holds programs and installers (`.exe`, `.msi`, `.apk`, `.deb`, `.rpm`,
      `.appimage`, `.dmg`, `.pkg`, and friends) — kept out of Archives because an archive is inert
      until unpacked while these are the files worth a look before they run.
    - A download whose name carries no extension is filed by the files it actually contains when
      they are overwhelmingly one kind: an installer folder full of `.exe` files lands in
      **Executables**, a season folder in **Video**. A genuinely mixed folder stays in **General**.
  - **Name Grouping**: Groups by the show or series a download belongs to, so a season folder and
    a straggler episode share one section. Titles come from the AnimePahe `anime_title` when
    present, otherwise from the longest common name in the group with release junk (`1080p`,
    `WEB-DL`, `SUBSPLEASE`, …) stripped. One-off files with no series title land together in
    **Uncategorized** rather than each getting its own section, and name sections start collapsed
    on the first grouped view so you are not met by forty expanded rows.
3. Click or double-click any section header row in the table to collapse or expand it (`▼` / `▶`).
4. The **View Control Strip** — the row of grouping controls just under the toolbar — can be shown or
   hidden with **View → View Control Strip**, and the choice is remembered for the next launch. It
   stays visible even when grouping is off, with **None** checked, so a flat table is a choice on
   the same switch rather than the absence of one.
5. Right-click any section header to expand/collapse all sections, or switch between any of the four
   grouping modes. This menu appears only once sections exist.
6. The active grouping mode (`status`, `date`, `type` or `name`), enabled state, and individual
   collapsed section states are persisted in SQLite and restored automatically on next launch.
7. Date Grouping follows the calendar day, so if you leave My-IDM running past midnight the sections regroup themselves within a second — the rows move from `Today` to `Yesterday`, `Yesterday` to `Last 7 Days`, and so on, without restarting. Your selection and any collapsed sections are kept.

### Context Menu

Right-click any download to access all actions (Pause, Resume, Recheck, Move, Rename, Move to Queue, Export Selected as CSV, Open File, Open Folder, Delete).

### Named Queues & Concurrency Budgets

My-IDM allows organizing downloads into distinct named queues, each with its own local concurrency ceiling and bandwidth limits:

- **Queue Switcher**: Use the queue dropdown in the toolbar to scope the table view to **All Queues**, **Default**, **AnimePahe**, **YouTube**, or any custom queue you create. Each queue displays its current download count and colored swatch.
- **Source Queues**: Two built-in queues exist out of the box:
  - **AnimePahe**: Automatically receives downloads initiated by the AnimePahe scraper.
  - **YouTube**: Automatically receives video downloads from `yt-dlp` or YouTube links.
- **Managing Queues**: Select **Tools → Manage Queues…** (or right-click the queue dropdown) to open the Queue Manager:
  - **Create & Rename**: Add new queues with custom display names and color swatches.
  - **Concurrency Ceilings**: Set the maximum concurrent downloads for each queue. Setting `0` means unlimited within that queue (the global `max_concurrent_downloads` limit still governs total active downloads).
  - **Bandwidth Ceilings**: Set separate **Download Limit** and **Upload Limit** in KB/s for the queue. Setting `0` follows global bandwidth limits. When both are configured, the strictest ceiling applies.
  - **Reordering**: Move queues up and down to change their switcher ordering (the Default queue stays pinned first).
  - **Safe Deletion**: Deleting a custom queue automatically re-homes all its active and completed downloads back into the **Default** queue without deleting files or losing progress. The Default queue cannot be deleted.
- **Moving Downloads Between Queues**: Right-click any selected download(s) in the table and choose **Move to Queue → [Queue Name]** to immediately reassign them.
- **Backlog Directives**: Backlog files can assign queues using `# queue: QueueName` on a header line, or per-line using `queue=QueueName`.

---

## Bottom Details Panel

My-IDM includes a rich, collapsible bottom details panel separated from the main download table by an interactively resizable vertical divider (`QSplitter`).

### Opening and Toggling the Panel

- Press **F4** to toggle the panel on or off.
- Click the **details-panel icon** at the left edge of the status bar (it is highlighted while the
  panel is open and muted while it is closed).
- Select **View → 📋 Details Panel** from the menu.
- Click **✕** in the top-right corner of the panel to close it.
- Your splitter sizes and open/closed visibility state are automatically remembered between app sessions.

### Tab Breakdown

The panel's left edge selects one of four modes; the per-download tabs below live in **Details** mode:

- **📋 Details** — the tabs for the selected download.
- **🗂️ Queues** — the aggregate queues table, described below.
- **📄 Console** — live stdout/stderr of the AnimePahe scraper, with a **🎬 Open GUI** button.
- **📊 Stats** — [bandwidth statistics](#statistics) with **Volumes**, **Current Speed** and **Totals** subtabs.

1. **📋 Overview**:
   - **Status & Progress**: Color-coded download state with error details and completion percentage.
   - **Size Metrics**: Exact downloaded bytes vs. total size formatted with human-readable binary units (KiB, MiB, GiB).
   - **Total Seeded / Uploaded**: Cumulative uploaded bytes and upload/download ratio for torrent transfers.
   - **Live Speeds**: Real-time download speed and upload speed indicators.
   - **ETA & Time Elapsed**: Precise remaining time calculation.
   - **Swarm & Transfer Breakdown**: Number of connected seeds and swarm peers (for torrents) or active parallel segments (for HTTP).
   - **Directory & Hash**: File path with an **Open Folder** shortcut, the SHA-256 checksum (single-file downloads, computed when the download completes), or the torrent info-hash. Long fields carry an inline **📋 Copy** button.
   - **Malware & Security Status**: Results of pre-download safety inspection or post-download antivirus scan.

2. **📁 Files**:
   - Inspect individual files included within multi-file BitTorrent transfers (or the target file for HTTP).
   - Columns: `#`, `File Name`, `Size`, `Progress Bar`, `Priority`, `Status`.
   - **Interactive Priority Control**: Change torrent file priorities on the fly via the dropdown:
     - **High** (priority 7) — Downloads first
     - **Normal** (priority 4) — Standard download priority
     - **Low** (priority 1) — Lower transfer priority
     - **Don't Download** (priority 0) — Skips downloading this file entirely
   - Unticking a file's checkbox is the same operation, and covers every affected file in one prompt.
     A file that has already been downloaded is moved to the Trash behind that prompt, and its
     progress bar is greyed out rather than sitting at a stalled 0%.
   - Right-click a file row to copy its SHA-256 checksum.

3. **👥 Peers & Swarm**:
   - Live peer list for BitTorrent transfers.
   - Columns: `IP Address : Port`, `Client Software` (e.g. qBittorrent, Transmission, libtorrent), `Peer Progress %`, `Download Speed`, `Upload Speed`, and swarm `Flags`.

4. **📡 Trackers**:
   - Complete list of announced BitTorrent trackers.
   - Columns: `Tier`, `Tracker URL`, `Status` (Working, Updating, Error), and `Send Stats`.

5. **🧩 Segments**:
   - HTTP parallel segment breakdown.
   - Columns: `Segment #`, `Byte Range` (start byte to end byte), `Downloaded Bytes`, `Progress Bar`, and `Status` (downloading, completed, pending).

6. **🗂️ Queues**:
   - Live overview of all configured named queues with color indicators.
   - Columns: `Queue`, `Status`, `Downloads` (active / total breakdown), `Speed` (combined download & upload rates), `Max at Once`, `Download Limit` (KB/s), `Upload Limit` (KB/s), and `Actions`.
   - **Editable Limits**: Concurrency ("Max at Once") and bandwidth limits are directly editable via embedded spinboxes in each row, updating SQLite and active limiters immediately.
   - **Separate Pause & Resume**: Individual `⏸ Pause` and `▶ Resume` buttons allow pausing and resuming each queue independently without affecting others.
   - **Scope Filter**: Double-clicking any queue row filters the main downloads list to that queue.

---

## Statistics

Open the panel's **📊 Stats** tab from **Tools → 📊 Statistics…**, or by clicking the **📊 Stats**
side tab of the bottom panel. The panel is revealed automatically if it was hidden.

Three subtabs:

1. **Volumes** — a bar or line chart of transferred volume per interval. Two independent pickers
   drive it: **Range** (Today, this/last week, last 7 days, this/last month, last 30 days,
   this/last quarter, last 90 days, this/last year, last 12 months, all time) and **Group by**
   (per 5 minutes / per hour / per day / per month), so "the last 7 days, per hour" is as
   available as "today, per 5 minutes". **📈 Cumulative** redraws the same series as running
   totals, and the **bars ⇄ line** toggle switches the chart between stacked bars and two lines
   without changing the data. Both choices are remembered between launches.
2. **Current Speed** — a live sparkline of the aggregate speed, sampled once a second while the
   tab is visible, with the peak labelled. Nothing is recorded; closing the tab discards it.
3. **Totals** — the fixed headline figures (today, this week, this month, this year, all time)
   plus the completed-file count, split into downloaded and uploaded bytes.

Volumes are counted from the bytes that actually moved in each interval, so a download that
spanned several days has its volume split across them; the completed-files count is the figure
that answers "what was added when".

---

## System Tray & Background Execution

My-IDM integrates natively with the **Windows System Tray** (notification area) so your downloads and BitTorrent seeding can continue uninterrupted in the background.

### Tray Icon & Quick Controls
- **Left-click or Double-click**: Toggles the main window between hidden and restored.
- **Right-click Context Menu**:
  - **🪟 Show My-IDM / Hide My-IDM**: Toggle window visibility.
  - **⏸️ Pause All Downloads**: Instantly pause all ongoing, queued, and stalled transfers.
  - **▶️ Resume All Downloads**: Resume all paused and stopped transfers.
   - **🎯 Download Capture** / **📋 Clipboard Capture**: The two capture switches, each showing
     its bound key beside the label — so you never have to open Preferences to find out
     which key controls which capture. A key marked `⚠` is configured but could not be claimed
     (another application is holding it), and it will not respond until it is changed.
     Flipping either row also moves that key's light, so the light always states the capture,
     and a Windows notification confirms which capture moved.
  - **⚙️ Preferences…**: Quick shortcut directly to Settings.
  - **ℹ️ About My-IDM**: Version, feature summary, and AI co-author credits.
  - **🔄 Restart My-IDM**: Restarts the application in place.
  - **🚪 Exit My-IDM**: Completely terminate My-IDM and stop all background services.

### Window Minimize & Close Behavior
1. **Minimize to Tray**: When enabled under Preferences, clicking the window minimize button hides My-IDM to the system tray instead of cluttering your taskbar.
2. **Close to Tray**: When enabled, clicking the window close (`X`) button keeps the application active in the tray with ongoing transfers and browser integration active. A one-time notification bubble confirms background execution.
3. **Completely Quitting**: To fully exit when close-to-tray is enabled, choose **File → Exit** (or right-click the tray icon and select **🚪 Exit My-IDM**).

---

## Preferences & Settings

Open the comprehensive preferences dialog anytime via:
- Toolbar: **⚙️ Preferences** button
- Menu: **Tools → ⚙️ Preferences…**
- Shortcut: **Ctrl+,**

Inside the dialog, the search box above the page list (<kbd>Ctrl</kbd>+<kbd>F</kbd>,
<kbd>Esc</kbd> to clear) filters the pages to those containing what you type and highlights the
matching controls, so a setting can be found without knowing which page it lives on.

The settings dialog is organized into fourteen dedicated tabs:

### 1. General & Downloads Tab

- **Default Download Location**:
  - Sets your permanent default download directory.
  - Click **Browse …** to choose any folder on your computer.
  - Click **📁 Open Folder** to open the current download directory directly in File Explorer.
  - **Remember last used folder when adding downloads**: When enabled, choosing a different folder in Add Download updates subsequent default choices.
- **Download Performance & Engine Defaults**:
  - **Default parallel connections (segments)**: Configure the default number of HTTP segments (1–32, default 8).
  - **Delay between starting each segment**: Spacing between segment connections, 0–2000 ms (default 0 = every segment starts at once). Staggers connection bursts to avoid rate-limiting on sensitive hosts.
  - **Maximum concurrent active downloads**: Global limit on simultaneous active transfers (1–20, default 3) across all queues.
  - **Maximum automatic retries**: Reconnection attempts before marking a download as errored (1–20, default 5).
  - **Exponential backoff**: Toggle between exponential multiplier backoff and constant linear retry delay.
  - **Initial retry delay (s)**: Initial wait duration before retrying (0.1–120.0s, default 2.0s).
  - **Backoff multiplier**: Factor multiplied after each retry attempt (1.0–10.0x, default 2.0x).
  - **Maximum delay cap (s)**: Upper ceiling for exponential backoff wait times (1–3600s, default 60s).
- **Backlog Files Auto-Processing**:
  - Automatically discover backlog files on startup and optionally clear processed URLs.

### 2. App & Behavior Tab

- **Launch at Login (Autostart)**:
  - **Start My-IDM automatically when you log in**: Cross-platform registration for Windows (`Run` key), Linux (`.config/autostart`), and macOS (`LaunchAgents`).
  - **Live Status Indicator**: Shows whether the startup entry is active, stale, or unsupported.
  - **Repair Startup Entry**: Rewrites the autostart registration if the application or Python environment path changed.
- **System Tray & Window Execution**:
  - **Enable system tray icon**: Displays the tray icon in the system notification area.
  - **Minimize window to system tray instead of taskbar**: Minimizing hides the window directly to the tray.
  - **Close window to system tray**: Closing (`X`) keeps My-IDM running in the background.
  - **Start My-IDM minimized to system tray**: Silently launches directly into the background on startup.
- **Application Startup & Notifications**:
  - **Automatically resume incomplete downloads when application starts**: Resumes interrupted transfers on launch.
  - **Show desktop / status notification when a download completes**: System toast notification on transfer completion.

### 3. Clipboard Capture Tab

- **Clipboard Monitoring**: Automatically inspect the system clipboard for URLs, magnet links, or `.torrent` file paths.
- **Global hotkey controls clipboard capture**: Bind one of the two lock keys — **Scroll Lock** or
  **Num Lock** — to clipboard capture, so it can be changed from any application with the keyboard.
  The key's own light is the switch: **Scroll Lock on means capture on, off means off**. Turning the
  capture on or off from the tray or Preferences moves the key's light with it, so the light never
  lies about the state. Each switch raises a Windows notification naming the capture and the key —
  which is the only feedback there is when the key is pressed with the window closed.
- **Maximum URLs per copy / Minimum file size to capture**: Ceiling on one copy event, and the smallest file worth adding (`0` = capture everything).
- **File extensions to ignore**: Never capture links to these, matched against both the link and the filename the server reports.
- **Resolve-Before-Capture Probe**: Automatically performs a lightweight probe on copied links to verify they point to real downloadable files rather than capturing HTML web pages.

### 4. Table Views & Appearance Tab

- **Theme Selection**: Choose from curated high-contrast dark themes: **Dark (Default)**, **Dracula**, **Nord**, **GitHub Dark**, **Slate**, **Monokai**, and **Solarized Dark**.
- **Column Visibility & Ordering**: Toggle column visibility and reorder table columns with an interactive list manager.
- **Grouped View Mode**: Configure default section grouping (**Status**, **Date**, **File Type**, or **Name**) and persistence. The mode choices are greyed out while grouped view itself is off — turn it on first to pick one.

### 5. BitTorrent Tab

- **Seeding & Bandwidth Limits**:
  - **Seed torrents after downloading finishes**: Transition completed torrents into the `seeding` state.
  - **Resume seeding torrents on startup**: Automatically resumes seeding for previously active torrents.
  - **Maximum seeding duration**: Auto-stop seeding after a set time limit (minutes, 0 = indefinite).
  - **Maximum share ratio limit**: Auto-stop seeding when upload/download ratio is reached (0.0x = unlimited).
  - **Maximum upload / seeding speed**: Cap upload speed in KB/s (0 = unlimited).
  - **Download to seeding speed ratio**: Derives upload limit as a ratio of global download speed.
- **Metadata Fetching & Timeouts**:
  - **Auto-suspend BitTorrent after stuck in metadata fetch**: Automatically suspends dead magnet links after a configured duration (days, default 1) to free concurrency slots.
  - **Check free disk space before downloading**: Verifies available disk capacity before starting transfers, with configurable **Safety margin to keep free** (MB).
- **.torrent Files from the System**:
  - **Open .torrent files with My-IDM**: Registers My-IDM as the OS default handler for `.torrent` files, with **Repair Registration** and **Open Default Apps Settings** shortcuts.
  - **Watched Folder**: Automatically scans a designated folder for `.torrent` files, imports them into the queue, applies max-age filters, and optionally moves processed `.torrent` files to the Trash.

### 6. Browser Integration Tab

- **Local Integration Server**: Toggle the loopback REST server (`127.0.0.1:19582`) on or off.
- **Chromium Browsers Group (Chrome / Brave / Edge / Opera)**:
  - Copy-on-click links and directory shortcut to load the unpacked Manifest V3 extension.
- **Mozilla Firefox Group**:
  - Links and instructions for temporary loading via `about:debugging` and permanent unsigned installations via `about:config`.
  - **📦 Package Firefox Add-on (.xpi)**: Generates `my-idm-firefox.xpi`.
  - **🦊 Permanent Firefox Guide**: Interactive modal guide for developer and signed Firefox editions.
- **Interception Filters**:
  - **Take downloads from the browser**: the master switch — when off, My-IDM declines every capture, automatic and right-click alike.
  - **Global hotkey controls download capture**: One key that switches **Take downloads from the
    browser** on and off from any application — the same switch as the tray's **🎯 Download Capture**
    row. Only **Scroll Lock** and **Num Lock** can be chosen, and the key's light is the switch:
    the key on means capture on. Each capture has its own key, and the tray shows both, so a single
    key can drive both captures if that is what you want.
  - **Intercept .torrent files and magnet links**.
  - **Minimum file size to intercept (KB)** (0 = no limit; smaller files stay in browser).
  - **Bypassed File Extensions**: Comma-separated list of extensions to ignore (e.g. `.crx, .pdf`).

### 7. VPN & Kill Switch Tab

- **Network Adapter Binding**: Bind downloads exclusively to a selected network interface (WireGuard, OpenVPN, TAP).
- **Instant Kill Switch**: Automatically freezes and pauses active downloads if the bound VPN adapter drops, preventing IP exposure.
- **Proxy Server Configuration**: Configure HTTP or SOCKS5 proxies with optional authentication.

### 8. Tor Network Tab

- **🧅 Tor Network Routing (SOCKS5)**: Routes download traffic through local Tor SOCKS5 proxy.
- **Activate Tor automatically on startup**: Starts Tor proxy routing on launch.
- **Traffic Routing**: Route HTTP downloads, BitTorrent swarms/trackers, or both.
- **Port Presets**: Quick-switch between Tor Service (`9050`) and Tor Browser (`9150`).
- **Tor Executable (Optional)**: Specify or auto-discover `tor.exe` for silent background daemon launching.

### 9. Antivirus & Security Tab

- **Pre-Download Safety Inspection**: Warn on high-risk executable formats (`.exe`, `.msi`, `.bat`, `.cmd`, `.scr`, `.vbs`) or double-extension disguises (e.g. `document.pdf.exe`).
- **Post-Download Antivirus Scanner**: Automatically scans completed downloads with Windows Defender (`MpCmdRun.exe`) or a custom CLI scanner command before marking them clean.
- **Malware Isolation**: Automatically quarantines or deletes files flagged by the scanner.

### 10. External Tools Tab

- **AnimePahe Auto-Downloader / Scraper**: Repository path, launch-on-startup, periodic execution interval, and embedded console/debug log viewers.
  - **Periodic run** runs a library scan every N hours, and the schedule is measured from the
    **last actual run** (scheduled, startup, or the one you started by hand) - not from when the
    app was opened. So starting a scan yourself pushes the next automatic one out by N hours.
  - Because the last run time is remembered, a session you missed is caught up rather than lost:
    if My-IDM was closed for longer than N hours, one scan runs when you next start it, and the
    schedule then continues normally. Being offline for three days costs you one scan, not three.
- **🎬 YouTube Downloader (yt-dlp)**:
  - Tool path detection and live status indicators for `yt-dlp` and `ffmpeg`.
  - Version checker and inline **Update yt-dlp** button.
  - Default quality selector, thumbnail embedding, subtitle language selection, and browser cookie source.

---

## Browser Integration (Chrome / Brave / Edge / Firefox)

My-IDM includes an unpacked Manifest V3 browser extension that automatically intercepts downloads from Google Chrome, Brave, Microsoft Edge, and Mozilla Firefox (Gecko), routing them into My-IDM for accelerated, multi-segment downloading.

### 1. How It Works
- The extension runs locally in your browser.
- When you click a download link or start a download:
  1. **Chromium (Chrome/Edge/Brave/Opera)**: The extension listens on `chrome.downloads.onDeterminingFilename` to cancel the browser's download before writing to disk.
  2. **Mozilla Firefox**: The extension intercepts `downloads.onCreated`, cancels the native download job, and purges the browser history entry.
  3. It extracts the full session cookies for the domain using `chrome.cookies.getAll()` to preserve authenticated sessions.
  4. It sends an HTTP POST request to My-IDM's local REST server at `http://127.0.0.1:19582/add`.
  5. My-IDM starts downloading the file immediately with full multi-connection segmentation and authenticated cookies.

### 2. Loading the Unpacked Extension (No Store Required)

#### For Google Chrome / Brave / Edge / Opera:
1. In My-IDM, navigate to **Tools → Preferences → Browser Integration** (or locate the `browser_extension/` directory in the repository).
2. Click **Open Extension Folder** to locate the directory.
3. Open your browser and navigate to `chrome://extensions/` (or `edge://extensions/`).
4. Toggle **Developer mode** ON (top right switch).
5. Click **Load unpacked** (top left).
6. Select the `browser_extension/` directory inside your My-IDM installation.
7. Done! The My-IDM extension icon will appear in your browser toolbar.

#### For Mozilla Firefox:
- **Temporary Session (Quick Testing)**:
  1. Open Firefox and navigate to `about:debugging#/runtime/this-firefox` (or click **"🦊 Copy about:debugging"** in My-IDM Preferences).
  2. In My-IDM Preferences ➔ Browser Integration, click **"📦 Package Firefox Add-on (.xpi)"** to generate `my-idm-firefox.xpi` (it carries the Firefox manifest; do not load the Chromium `manifest.json` directly into Firefox).
  3. Click **Load Temporary Add-on...** and select the generated `my-idm-firefox.xpi`.
  3. *Note: Mozilla Firefox purges temporary add-ons on browser restart by design.*
- **Permanent Installation (Retained Across Restarts)**:
  1. In My-IDM Preferences ➔ Browser Integration, click **"📦 Package Firefox Add-on (.xpi)"** to generate `my-idm-firefox.xpi`.
  2. Click **"🦊 Permanent Setup Guide"** to view instructions:
     - **Firefox Developer Edition / ESR / Floorp / LibreWolf**: In `about:config`, toggle `xpinstall.signatures.required` to `false`. Then in `about:addons`, click ⚙️ ➔ **Install Add-on From File...** and choose `my-idm-firefox.xpi`. It stays permanently across restarts!
     - **Standard Firefox Release**: Upload `my-idm-firefox.xpi` to [AMO Developer Hub](https://addons.mozilla.org/developers/addon/submit/distribution) (or view your builds at [AMO Version 6515778](https://addons.mozilla.org/en-US/developers/addon/84510108e17d4c599bce/versions/6515778)) for free automated unlisted signing (takes 1–2 minutes), then install the signed `.xpi`.

### 3. Usage & Features
- **Automatic Interception**: File downloads started in your browser are seamlessly sent to My-IDM.
- **Magnet Link Interception**: Clicking magnet links on any web page automatically forwards them directly to My-IDM without opening external browser prompt dialogs.
- **Context Menu Download**: Right-click any link, video, audio, or image and select **"Download with My-IDM"**.
- **Instant Bypass**: Hold down the <kbd>Alt</kbd> key when clicking a download link to bypass My-IDM and let your browser handle the download natively.
- **Cookie Jar Forwarding**: Session cookies from private logins, premium file hosts, and trackers are preserved seamlessly.

---

## Dedicated Feature Guides

For deep-dive documentation on specific features, refer to the dedicated feature guides:

- [**VPN Interface Binding & Kill Switch Guide**](vpn.md) — Hardware-level interface binding, leak prevention, kill switch monitoring, and proxy routing.
- [**Tor Network Privacy Guide**](tor.md) — One-click Tor activation, automatic background `tor.exe` lifecycle management, SOCKS5 traffic routing, and diagnostic alerting.
- [**Antivirus & Malware Protection Guide**](antivirus.md) — Pre-download URL safety heuristics, VirusTotal API, post-download Windows Defender & custom CLI scanner integration, and threat remediation.
- [**BitTorrent Swarm Engine Guide**](torrent.md) — Magnet & `.torrent` handling, multi-peer pipelining, fastresume caching, interactive file prioritization, and swarm inspection.

---

## VPN & Network Settings

My-IDM includes native support for binding downloads to specific VPN network interfaces (e.g. WireGuard, OpenVPN, NordLynx, Tailscale) with an automatic **Kill Switch**, as well as optional **SOCKS5/HTTP proxy** routing for both usual HTTP downloads and BitTorrent.

### Accessing Network Settings

- Click the network badge in the status bar (e.g., `🌐 Net: Default` or `🛡️ VPN: [Adapter]`), or
- Select **Tools → 🌐 VPN & Network Settings…** from the menu bar.

### Network Adapter / VPN Binding

1. **Adapter Selection**: Choose from automatically detected local adapters (VPNs are automatically badged with `🛡️ VPN`).
2. **Kill Switch Protection**: When enabled, My-IDM ensures that downloads will never leak over your default physical connection if the VPN disconnects. Downloads will halt with status `"VPN / Bound interface disconnected (Kill switch active)"` and wait for the VPN to reconnect.
3. **HTTP & Torrent Enforcement**:
   - **HTTP Downloads**: Bound via OS TCP connector directly to the selected adapter's local IP address.
   - **Torrents**: Libtorrent's `listen_interfaces` and `outgoing_interfaces` are locked strictly to the adapter's address.

### Proxy Support

- Supports **HTTP** and **SOCKS5** proxies (including optional user/password authentication).
- Routes both segmented HTTP streams and BitTorrent peer/tracker communication through the proxy.
- Built-in **🧪 Test Connection** button verifies proxy and adapter reachability before saving.

---

## Antivirus & Malware Scanning

My-IDM provides two-layer threat protection: **pre-download URL inspection** to protect against malicious sources before bytes are transferred, and **post-download antivirus scanning** to verify file integrity with your local antivirus engine.

Open the settings at **Tools → 🛡️ Antivirus & Security Settings…**.

### 1. Pre-Download Safety Inspection

Before initiating an HTTP download or torrent metadata fetch, My-IDM evaluates the target for known attack patterns and deceptive file naming:

- **Executable & Script Warning**: Alerts you when downloading `.exe`, `.msi`, `.bat`, `.vbs`, `.scr`, `.iso`, `.cmd`, `.ps1`, or other high-risk payload types.
- **Deceptive Double Extension Detection**: Automatically flags or blocks social-engineering tricks such as `invoice.pdf.exe` or `photo.jpg.scr`.
- **VirusTotal Online Reputation (Optional)**: If you enter your free VirusTotal API key, My-IDM can query 70+ online security engines for threat verdicts prior to downloading.

### 2. Post-Download Antivirus Scanning

Once a download finishes (for both HTTP segmented transfers and BitTorrent downloads):

- **Automatic Scan**: The download immediately transitions to **Scanning 🛡️** in the background without blocking the UI.
- **Windows Defender Integration**: On Windows systems, My-IDM automatically discovers and invokes `MpCmdRun.exe` (no extra configuration required).
- **Custom Antivirus Scanner Support**: Configure any third-party command-line antivirus scanner (e.g. ClamAV `clamscan.exe`, Malwarebytes, ESET) with custom argument templates using the `%file%` placeholder.
- **Action on Threat Detection**:
  - **Alert user (keep file)**: Flags status as **Threat Detected ⚠** and displays a security alert dialog with scanner diagnostics.
  - **Alert user and quarantine/delete**: Automatically isolates the malicious file (renames with `.quarantine_malware` extension or deletes) to prevent accidental execution.
- **Manual On-Demand Scan**: Right-click any completed download in the table and select **🛡️ Scan with Antivirus** to rescan at any time.

---

## The Download List

The main table shows 16 columns of information for each download:

| Column | Description |
|--------|-------------|
| **#** | Queue position for active downloads |
| **Name** | Filename (auto-updates when resolved from headers or metadata; hover for full path) |
| **Source Domain** | Hostname extracted from the source URL, magnet webseed, or tracker |
| **Size** | Total file size (human-readable, e.g. "1.5 GiB") |
| **Progress** | Color-coded progress bar with percentage |
| **Status** | Current state (see below) |
| **Speed** | Download speed (or upload speed when seeding) |
| **ETA** | Estimated time remaining |
| **Seeds / Peers** | For torrents: `S:5 P:12`. For HTTP: `8 seg` |
| **Added** | When the download was first added |
| **Last Tried** | When the last download attempt started |
| **Completed** | When the download finished |
| **Save Path** | Directory where the file is saved |
| **File / Folder Name** | Resolved on-disk name (torrents fill this in once metadata is fetched) |
| **Last Seeded** | When the torrent last completed a seed. `—` for non-torrent downloads |
| **Source** | Where it came from: `Chrome`, `Firefox`, `Edge`, `AnimePahe`, or `YouTube`. Blank for manually added downloads |

> **Source** is derived automatically: browser downloads are identified from the User-Agent the
> extension sends, AnimePahe items from the marker it writes into the backlog file, and YouTube
> items from the yt-dlp download path. Downloads added by hand — and anything added before this
> column existed — simply show blank, which means "added manually".

> [!TIP]
> **Last Seeded** and **Source** are appended at the end of the table, after **Save Path**,
> **Source Domain**, and **File / Folder Name**. If you had a custom column layout saved from an
> earlier version, they are pinned to the end on first launch and your existing ordering is kept.
> **View → Reset View** restores the full default layout.

### Status Values

| Status | Color | Meaning |
|--------|-------|---------|
| Queued | Gray | Waiting to start or queued for retry |
| Downloading | Blue | Actively downloading |
| Paused | Orange | Paused by the user |
| Scanning 🛡️ | Cyan | Antivirus scan actively running on completed file |
| Completed | Green | Successfully finished and verified clean |
| Threat Detected ⚠ | Red | Antivirus detected malware or threat in file |
| Seeding | Purple | Torrent is seeding (uploading to others) |
| Error ⚠ | Red | Failed (hover for error details) |
| Checking | Orange | Rechecking file integrity |

### Progress Bar Colors

The progress bar changes color based on status:
- 🔵 **Blue** — Downloading
- 🔵 **Cyan** — Scanning with antivirus
- 🟢 **Green** — Completed (clean)
- 🟠 **Orange** — Paused
- 🔴 **Red** — Error or Threat Detected
- 🟣 **Purple** — Seeding

### Sorting the List

The download list supports full column sorting:

- **Default Sort**: By **Added** date, **Descending (DESC)** — newest downloads always appear at the top.
- **Click Column Headers**: Click any column header to sort by that column. Click again to toggle between Ascending (▲) and Descending (▼) order.
- **View Menu**: Use **View → Sort By** to select a sort column (Date Added, Name, Source Domain, Size, Progress, Status, Speed, ETA, Date Completed) and choose Ascending or Descending order.
- **Selection Preserved**: Sorting keeps your selected rows highlighted even when their row positions change.
- **Smart Sorting**: 
  - Downloads with active ETAs appear before inactive ones.
  - Completed downloads sort above uncompleted downloads when sorting by Completed date.
  - New downloads automatically insert into their proper sorted position without resetting the view.

### Resizing Columns & Leaf-Node Path Shortening

All table columns are interactively resizable:
- Hover your mouse over the vertical divider line between any two column headers.
- Click and drag to adjust column widths to your preference.
- Your customized column widths are automatically saved and restored on subsequent application launches.
- **Smart Path Shortening**: In the **Save Path** column, when resized to narrower widths, paths automatically shorten while prioritizing leaf folders (e.g. `D:/.../TargetFolder` instead of cutting off the folder name).

### Resetting the View

If you ever wish to restore the default layout:
- Select **View → 🔄 Reset View** from the menu bar.
- This immediately resets all column widths to defaults, unhides any hidden columns, clears all status/type filters, and returns sorting to Date Added descending.


## Backlog Files

A backlog file is a text file containing download URLs, magnet links, or `.torrent` file paths. My-IDM automatically discovers, processes, and manages backlog queues.

### Automatic Auto-Discovery & Periodic Polling

My-IDM continuously monitors and processes backlog files:
- **At Application Startup**: Backlog files are automatically scanned and queued on boot.
- **Periodic Background Polling**: By default, My-IDM periodically scans all configured locations every **60 seconds (1 minute)** for newly added URLs. This allows external scripts or downloads added to `backlog.txt` while the app is running to be queued automatically.
- **Configurable Interval**: You can adjust the polling frequency (5s to 3600s) or toggle it off under **Preferences → General → Backlog Files Auto-Processing**.

**Discovered Locations**:
1. **Project Directory / Working Directory**: `./backlog.txt`
2. **User Application Data Directory**: `~/.my-idm/backlog.txt`
3. **User Home Directory**: `~/backlog.txt`
4. **Custom Configured Places**: Any additional folders or specific files added under **Preferences → General**.

### Manual Loading

1. Click **File → Load Backlog** (or press **Ctrl+L**)
2. Select a `.txt` file
3. The status bar shows how many downloads were added

### Custom Download Locations

You can specify a custom destination folder for any download in a backlog file:

- **Per-Line Pipe Delimiter**: `https://example.com/file.zip | D:\Downloads\ISO`
- **Per-Line Arrow Delimiter**: `https://example.com/file.zip -> D:\Downloads\ISO`
- **Aria2 Style Inline Option**: `https://example.com/file.zip dir="D:\Downloads\ISO"`
- **Section / Directive Headers**: Set the default directory for all subsequent lines:
  ```txt
  # dir: D:\Torrents
  magnet:?xt=urn:btih:EXAMPLE_HASH&dn=example_file

  [D:\Media\Music]
  https://example.com/song.mp3
  ```

### Automatic Entry Clearing

By default, once entries from a backlog file are successfully queued or resumed, My-IDM automatically removes them from the file:
- If all downloads in the file are processed successfully, the backlog file is emptied (truncated to 0 bytes) so it won't be reprocessed on the next startup.
- If any downloads fail (e.g. invalid URL or connectivity error), failed lines are preserved in the file so you can inspect and fix them.
- This behavior can be toggled via the **"Clear entries from backlog file after processing successfully"** option in **Preferences → General**.

### Backlog File Format Example

```
# Lines starting with # are comments
# Empty lines are ignored

# 1. Standard HTTP downloads (uses default download folder)
https://example.com/file1.zip
https://releases.ubuntu.com/24.04/ubuntu-24.04-desktop-amd64.iso

# 2. Custom destination folder per download
https://example.com/driver.zip | D:\Drivers
https://example.com/dataset.tar.gz -> D:\Datasets

# 3. Section directive for subsequent items
# dir: D:\Torrents
magnet:?xt=urn:btih:EXAMPLE_HASH&dn=example_file
D:\Torrents\example.torrent
```

Duplicate URLs are automatically skipped or resumed. See [backlog.txt.example](../backlog.txt.example) for reference and the [Backlog Processing Architecture Guide](architecture/backlog.md) for full technical specifications.

---

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| **Ctrl+N** | Add Download (URL, Magnet link, or .torrent) |
| **Ctrl+Y** | Download YouTube Video… |
| **Ctrl+T** | Add .torrent file directly |
| **Ctrl+R** | Resume selected downloads (Play) |
| **Space** | Pause selected downloads |
| **Ctrl+C** | Copy URL(s) / Magnet link(s) of selected download(s) |
| **F2** | Rename root file or folder (Torrent/HTTP) |
| **Delete** | Delete selected downloads |
| **Enter** | Open downloaded file |
| **Ctrl+O** | Open containing folder |
| **Ctrl+L** | Load backlog file |
| **Ctrl+,** | Open Preferences / Settings |
| **Ctrl+F** | Search inside Preferences (Esc clears the search) |
| **Ctrl+A** | Select all downloads |
| **Ctrl+Q** | Quit the application |

---

## Command-Line Options

```
usage: python -m my_idm.main [-h] [--backlog BACKLOG] [--verbose] [--no-splash] [--autostart] [urls ...]

My-IDM — A full-featured download manager

positional arguments:
  urls                  Optional download URL(s), magnet link(s), or .torrent file(s)

options:
  -h, --help            show this help message and exit
  --backlog BACKLOG, -b BACKLOG
                        Path to a backlog file with URLs (one per line)
  --verbose, -v         Enable verbose (debug) logging
  --no-splash           Disable the startup splash screen
  --autostart           Start minimized to the tray (used by launch-at-login)
```

### Examples

```bash
# Launch normally
python -m my_idm.main

# Launch and immediately queue one or more URLs or torrents
python -m my_idm.main "https://example.com/file.zip" "magnet:?xt=urn:btih:..."

# Launch with a specific backlog file
python -m my_idm.main --backlog urls.txt

# Launch silently in background without splash screen
python -m my_idm.main --no-splash --autostart

# Launch with debug logging
python -m my_idm.main -v

# Both
python -m my_idm.main -b urls.txt -v
```

---

## Data & File Locations

| Item | Path |
|------|------|
| Application data | `~/.my-idm/` |
| Download database | `~/.my-idm/downloads.db` |
| Log file | `~/.my-idm/logs/my-idm.log` |
| Torrent fast-resume | `~/.my-idm/fastresume/` |
| Default backlog | `~/.my-idm/backlog.txt` |
| Default save directory | `~/Downloads/` |

> On Windows, `~` expands to `C:\Users\<username>`.

---

## How Downloads Work

### HTTP Downloads

1. A `HEAD` request is sent to discover the file size and check for `Accept-Ranges: bytes` support
2. **If range requests are supported**: the file is split into segments (default 8) and downloaded in parallel
3. **If range requests are NOT supported**: the file is downloaded in a single stream
4. If a segmented download fails (e.g. server returns 416 or 403 on a range request), the engine automatically falls back to a single-stream download
5. Each segment retries up to 5 times with exponential backoff (1s, 2s, 4s, 8s, 16s)
6. The file is pre-allocated to its full size on disk so segments can write to their respective offsets
7. By default all segments open their connections at once. If **Delay between starting each segment** is raised in Preferences → General, segment *n* waits *n* × that delay before its first request, so a host that rate-limits connection bursts is not hit with every connection at once

### Torrent Downloads

1. The magnet link or .torrent file is added to the libtorrent session
2. For magnets, metadata is first resolved from the DHT/peers
3. The download proceeds using the BitTorrent protocol
4. After completion, the torrent remains in a seeding state until manually paused
5. Fast-resume data is saved on pause and shutdown for instant restart

### Automatic Retries

- HTTP segments and downloads retry according to configured retry settings (default 5 attempts).
- Exponential backoff calculates wait times dynamically (`delay = min(initial_delay * factor^(attempt), max_delay)`).
- When a download fails, its next retry timestamp is scheduled and the status shows a countdown message (e.g. `Retrying in 4s (attempt 2/5): Connection timed out`).
- A 1-second background queue monitor checks for queued downloads whose retry windows have elapsed.
- Downloads that exhaust all configured retries are marked as "Error".

### Resume on Restart

When the app starts, any downloads that were in "downloading" or "queued" state are automatically resumed.

---

## Troubleshooting

### "libtorrent not installed — torrent support disabled"

This means the `libtorrent` Python package could not be imported. Install it with:

```bash
pip install libtorrent
```

If pip cannot find a compatible wheel for your Python version, try installing Python 3.12 and using its pip:

```bash
py -3.12 -m pip install libtorrent
```

The app will still work for HTTP downloads without libtorrent.

### Download stuck at 0%

- Check that the URL is accessible (try opening it in a browser)
- Check `~/.my-idm/my-idm.log` for error details
- Some servers block range requests — the download should automatically fall back to single-stream

### Progress bar shows wrong percentage

Select the download and click **🔄 Recheck** to re-verify the file against its expected size.

### App won't start

Ensure all dependencies are installed:

```bash
pip install PySide6 aiohttp aiosqlite humanize
```

Run with verbose mode to see detailed logs:

```bash
python -m my_idm.main -v
```
