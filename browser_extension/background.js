// My-IDM Browser Integration Extension - Background Script (Manifest V3)
// Compatible with Google Chrome, Microsoft Edge, Brave, Opera, and Mozilla Firefox (Gecko).

const DEFAULT_CONFIG = {
  enabled: true,
  serverPort: 19582,
  interceptDownloads: true,
  interceptTorrentFiles: true,
  interceptMagnetLinks: true,
  minFileSizeKb: 0,
  // Applies only while minFileSizeKb > 0. True: a download whose size is unknown at
  // interception time is left to the browser, because a minimum the user configured is a
  // statement about what they want in My-IDM. False: hand it to My-IDM anyway and let it
  // check the real size against the minimum once it has probed the response.
  skipUnknownSizeDownloads: true,
  bypassExtensions: [".crx"]
};

// Server-controlled config keys (synced from My-IDM /config endpoint)
const SERVER_CONFIG_KEYS = [
  "enabled",
  "interceptDownloads",
  "interceptTorrentFiles",
  "interceptMagnetLinks",
  "minFileSizeKb",
  "skipUnknownSizeDownloads",
  "bypassExtensions"
];

async function fetchServerConfig(port) {
  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 2000);
    const resp = await fetch(`http://127.0.0.1:${port}/config`, { signal: controller.signal });
    clearTimeout(timeout);
    if (resp.ok) {
      return await resp.json();
    }
  } catch (e) {
    console.debug("[My-IDM] Could not fetch server config:", e);
  }
  return null;
}

async function syncConfigWithServer() {
  const local = await new Promise(resolve => chrome.storage.local.get(DEFAULT_CONFIG, resolve));
  const port = local.serverPort || 19582;
  const serverConfig = await fetchServerConfig(port);
  
  if (serverConfig) {
    const merged = { ...local };
    if (serverConfig.enabled !== undefined) {
      merged.enabled = !!serverConfig.enabled;
    }
    if (serverConfig.port !== undefined) {
      merged.serverPort = serverConfig.port;
    }
    const interceptAll = serverConfig.intercept_all !== undefined ? serverConfig.intercept_all : serverConfig.interceptDownloads;
    if (interceptAll !== undefined) {
      merged.interceptDownloads = !!interceptAll;
    }
    const interceptTorrents = serverConfig.intercept_torrent_files !== undefined ? serverConfig.intercept_torrent_files : serverConfig.interceptTorrentFiles;
    if (interceptTorrents !== undefined) {
      merged.interceptTorrentFiles = !!interceptTorrents;
    }
    const interceptMagnets = serverConfig.intercept_magnet_links !== undefined ? serverConfig.intercept_magnet_links : serverConfig.interceptMagnetLinks;
    if (interceptMagnets !== undefined) {
      merged.interceptMagnetLinks = !!interceptMagnets;
    }
    const minSize = serverConfig.min_file_size_kb !== undefined ? serverConfig.min_file_size_kb : serverConfig.minFileSizeKb;
    if (minSize !== undefined) {
      merged.minFileSizeKb = parseInt(minSize, 10) || 0;
    }
    const skipUnknown = serverConfig.skip_unknown_size_downloads !== undefined
      ? serverConfig.skip_unknown_size_downloads
      : serverConfig.skipUnknownSizeDownloads;
    if (skipUnknown !== undefined) {
      merged.skipUnknownSizeDownloads = !!skipUnknown;
    }
    const bypassExts = serverConfig.bypassed_extensions !== undefined ? serverConfig.bypassed_extensions : serverConfig.bypassExtensions;
    if (bypassExts !== undefined) {
      merged.bypassExtensions = Array.isArray(bypassExts) ? bypassExts : [];
    }

    await new Promise(resolve => chrome.storage.local.set(merged, resolve));
    console.log("[My-IDM] Synced config with server:", merged);
    return merged;
  }
  return local;
}

// Initialize settings and context menus on install
chrome.runtime.onInstalled.addListener(async () => {
  chrome.storage.local.get(DEFAULT_CONFIG, (items) => {
    chrome.storage.local.set(items);
  });
  scheduleConfigSyncAlarm();
  await syncConfigWithServer();

  if (chrome.contextMenus && chrome.contextMenus.removeAll) {
    chrome.contextMenus.removeAll(() => {
      try {
        chrome.contextMenus.create({
          id: "myidm-download-context",
          title: "Download with My-IDM",
          contexts: ["link", "image", "video", "audio"]
        });
      } catch (e) {
        console.debug("[My-IDM] Context menu creation error:", e);
      }
      try {
        chrome.contextMenus.create({
          id: "myidm-download-magnet",
          title: "Download magnet link with My-IDM",
          contexts: ["link"],
          targetUrlPatterns: ["magnet:*"]
        });
      } catch (e) {
        // Firefox and some browsers reject non-standard schemes in targetUrlPatterns
        console.debug("[My-IDM] Magnet context menu targetUrlPatterns not supported:", e);
      }
    });
  }
});

// Also sync on startup
if (chrome.runtime.onStartup) {
  chrome.runtime.onStartup.addListener(async () => {
    scheduleConfigSyncAlarm();
    await syncConfigWithServer();
  });
}

// Periodic sync every 30 seconds.
//
// A Manifest V3 service worker is killed after ~30s of idleness, so a top-level
// `setInterval` here does not survive: the worker is suspended and the interval
// is gone with it. `chrome.alarms` is the MV3-supported way to run work
// periodically - the browser wakes the worker when the alarm fires. Firefox
// clamps the period to 1 minute; Chrome's MV3 minimum is 30 seconds (0.5 min).
// The alarm must be (re)created from `onInstalled`/`onStartup`, registered
// above, and the `onAlarm` listener must be registered synchronously
// at top level so a woken worker never misses the event that woke it.
const CONFIG_SYNC_ALARM = "myidm-config-sync";

function scheduleConfigSyncAlarm() {
  if (!chrome.alarms || !chrome.alarms.create) return false;
  try {
    chrome.alarms.create(CONFIG_SYNC_ALARM, { periodInMinutes: 0.5 });
    return true;
  } catch (e) {
    // Firefox enforces a 1-minute minimum period where Chrome MV3 allows 30s.
    try {
      chrome.alarms.create(CONFIG_SYNC_ALARM, { periodInMinutes: 1 });
      return true;
    } catch (e2) {
      console.debug("[My-IDM] Could not schedule config sync alarm:", e2);
      return false;
    }
  }
}

if (chrome.alarms && chrome.alarms.onAlarm) {
  chrome.alarms.onAlarm.addListener(async (alarm) => {
    if (alarm && alarm.name === CONFIG_SYNC_ALARM) {
      await syncConfigWithServer();
    }
  });
}

// Fallback for an environment without the alarms API (no MV3 alarms permission):
// keep the old timer behaviour rather than losing periodic sync entirely.
if (!chrome.alarms) {
  setInterval(async () => {
    await syncConfigWithServer();
  }, 30000);
}

async function getConfig() {
  return new Promise((resolve) => {
    chrome.storage.local.get(DEFAULT_CONFIG, (items) => {
      resolve(items);
    });
  });
}

// URL schemes an external downloader can actually fetch. `blob:` and `data:` are
// browser-internal: a blob is an opaque handle to an in-memory object, a data URL is an
// inline payload, and neither has an HTTP representation that My-IDM could request.
const CAPTURABLE_SCHEMES = ["http:", "https:", "magnet:"];

function isCapturableUrl(url) {
  if (!url || typeof url !== "string") return false;
  const lower = url.trim().toLowerCase();
  return CAPTURABLE_SCHEMES.some((scheme) => lower.startsWith(scheme));
}

// Service-Worker-backed in-browser stream URLs (e.g. WebRTC P2P transfers like
// Altersend `/_stream/<uuid>` or StreamSaver) only exist inside the browser's
// Service Worker: an external HTTP client hits the origin server and gets a
// tiny HTML shell or 403/404 instead of the streamed file.
function isBrowserStreamUrl(url) {
  if (!url || typeof url !== "string") return false;
  try {
    const parsed = new URL(url.trim());
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return false;
    return /\/_stream\/[^/?#]+/i.test(parsed.pathname || "");
  } catch (e) {
    return false;
  }
}

// Record a declined capture so the popup can explain it.
//
// A skip is otherwise completely invisible: Chrome downloads the file itself, so the only
// symptom is a file that never shows up in My-IDM, with no reason recorded anywhere the
// user is looking. The service-worker console has the detail but is effectively invisible
// to anyone who does not know to open it.
function recordSkip(reason, url) {
  console.log(`[My-IDM] Not capturing '${String(url).slice(0, 80)}': ${reason}`);
  chrome.storage.local.get(["skipCount"], (stored) => {
    const next = (stored.skipCount || 0) + 1;
    chrome.storage.local.set({
      lastSkip: { reason: reason, url: String(url).slice(0, 300), at: Date.now() },
      skipCount: next
    });
    setBadge(next);
  });
}

// Explain an uncapturable URL in terms of the site that produced it.
//
// A `blob:` URL embeds its own origin - `blob:https://github.com/<uuid>` - so the site is
// read out of the URL rather than assumed. Naming the site the user is actually looking at
// is what makes the advice actionable; a hardcoded example would be wrong advice for
// every other site, and blob URLs come from any page that builds a file in JS.
function describeUncapturable(url) {
  const raw = String(url || "");
  if (isBrowserStreamUrl(raw)) {
    let origin = "";
    try {
      origin = new URL(raw).origin;
    } catch (e) {}
    return (
      `${origin ? origin + " started" : "This page started"} an in-browser Service Worker stream ` +
      "(such as a peer-to-peer WebRTC transfer). The file only exists inside the browser tab, " +
      "so Chrome/Firefox must download it natively."
    );
  }
  const scheme = (raw.split(":")[0] || "").toLowerCase();

  // blob:https://host/path -> https://host
  let site = "";
  if (scheme === "blob") {
    const inner = raw.slice("blob:".length);
    const match = inner.match(/^([a-z][a-z0-9+.-]*:\/\/[^/?#]+)/i);
    if (match) site = match[1];
  }

  const what = scheme === "data"
    ? "an inline data: URL (the whole file is embedded in the page)"
    : `a ${scheme || "non-HTTP"}: URL, which is a reference to something inside the browser`;

  const lines = [
    `${site ? site + " handed" : "This page handed"} the browser ${what}.`,
    "That has no address an external downloader can request, so only the browser can fetch it," +
      " and Chrome downloads it instead.",
  ];

  if (scheme === "blob" || scheme === "data") {
    lines.push(
      "To capture it, right-click the link and copy the link address: if that is also a " +
      "blob:/data: URL it cannot be captured, but the ordinary https:// link for the same " +
      "file usually can."
    );
  }
  return lines.join(" ");
}

function setBadge(count) {
  try {
    if (!chrome.action || !chrome.action.setBadgeText) return;
    chrome.action.setBadgeText({ text: count > 0 ? String(count) : "" });
    chrome.action.setBadgeBackgroundColor({ color: "#e8a33d" });
  } catch (err) {
    // A missing badge API must never break interception.
  }
}

// Note: clearing a skip is owned by the popup (popup.js), which clears both the stored
// keys and the badge text itself. It is not a service-worker concern, and an earlier
// `clearSkips()` here had no caller at all - dead code that read as though the badge
// could be dismissed when in fact it only ever climbed.

async function getCookiesForUrl(url) {
  if (!chrome.cookies || !chrome.cookies.getAll) return "";
  try {
    const cookies = await chrome.cookies.getAll({ url: url });
    if (!cookies || cookies.length === 0) return "";
    return cookies.map(c => `${c.name}=${c.value}`).join("; ");
  } catch (err) {
    console.warn("[My-IDM] Failed to extract cookies for URL:", url, err);
    return "";
  }
}

async function sendDownloadToMyIdm(payload, port) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 6000);

  try {
    const resp = await fetch(`http://127.0.0.1:${port}/add`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload),
      signal: controller.signal
    });
    clearTimeout(timeoutId);

    if (!resp.ok) {
      console.warn("[My-IDM] Server responded with error status:", resp.status);
      return false;
    }
    const data = await resp.json();
    if (data.status === "ok") return true;

    // `ignored` is a decision, not a failure: the URL was understood and deliberately not
    // captured - an uncapturable scheme, a size below the configured minimum, a minimum that
    // cannot be applied because the size is unknown. Record the reason so the popup can say so.
    // Without this the only symptom is a file the user can see the browser downloading and
    // cannot see anywhere in My-IDM.
    if (data.status === "ignored") {
      recordSkip(data.reason || "ignored", payload.url);
      console.log("[My-IDM] Not capturing:", data.reason, "-", data.message || "");
    }
    return false;
  } catch (err) {
    clearTimeout(timeoutId);
    console.warn("[My-IDM] Connection to local server failed:", err);
    return false;
  }
}

// Handle right-click context menu "Download with My-IDM"
if (chrome.contextMenus && chrome.contextMenus.onClicked) {
  chrome.contextMenus.onClicked.addListener(async (info, tab) => {
    const targetUrl = info.linkUrl || info.srcUrl || info.pageUrl;
    if (!targetUrl) return;

    if (info.menuItemId === "myidm-download-magnet" || targetUrl.startsWith("magnet:")) {
      // Magnet link handler
      const cfg = await getConfig();
      const payload = {
        url: targetUrl,
        referrer: info.pageUrl || (tab && tab.url) || "",
        cookies: "",
        user_agent: navigator.userAgent
      };

      const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
      if (!success) {
        console.warn("[My-IDM] Failed to send magnet link to My-IDM via context menu.");
      }
      return;
    }

    // Regular download context menu
    const cfg = await getConfig();
    const cookies = await getCookiesForUrl(targetUrl);

    const payload = {
      url: targetUrl,
      referrer: info.pageUrl || (tab && tab.url) || "",
      cookies: cookies,
      user_agent: navigator.userAgent
    };

    const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
    if (!success) {
      console.warn("[My-IDM] Failed to send download to My-IDM via context menu.");
    }
  });
}

// Intercept messages from content scripts (e.g. magnet link clicks)
if (chrome.runtime.onMessage) {
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message && message.type === "MAGNET_LINK_CLICKED" && message.url) {
      (async () => {
        const cfg = await getConfig();
        if (!cfg.enabled || !cfg.interceptDownloads || !cfg.interceptMagnetLinks) return;

        const payload = {
          url: message.url,
          referrer: (sender && sender.tab && sender.tab.url) || "",
          cookies: "",
          user_agent: navigator.userAgent
        };

        const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
        if (success) {
          console.log("[My-IDM] Successfully forwarded magnet link from content script:", message.url);
        }
      })();
    }
  });
}

// ---------------------------------------------------------------------------
// Download Interception Engine (Chromium vs Firefox)
// ---------------------------------------------------------------------------

if (chrome.downloads && chrome.downloads.onDeterminingFilename) {
  // --- Chromium Engine (Chrome, Edge, Brave, Opera, Vivaldi) ---
  chrome.downloads.onDeterminingFilename.addListener((item, suggest) => {
    (async () => {
      const cfg = await getConfig();

      // If integration or interception is disabled, let browser handle natively
      if (!cfg.enabled || !cfg.interceptDownloads) {
        suggest({ filename: item.filename });
        return;
      }

      const downloadUrl = item.finalUrl || item.url || "";

      // Reject schemes with no HTTP transport. `blob:` is what a browser reports for a
      // JS-generated download, and it is an in-memory object reference that no external
      // downloader can fetch - handing one to My-IDM only produces a download that fails
      // the full retry ladder (5s, 10s, 20s, 40s, 60s) before erroring. The Firefox engine
      // below already had this guard; Chrome did not, so the same page was captured on one
      // browser and skipped on the other.
      if (!isCapturableUrl(downloadUrl) || isBrowserStreamUrl(downloadUrl)) {
        recordSkip(describeUncapturable(downloadUrl), downloadUrl);
        suggest({ filename: item.filename });
        return;
      }

      // Ignore local loopback requests to avoid loops
      if (downloadUrl.includes("127.0.0.1:19582") || downloadUrl.includes("localhost:19582")) {
        suggest({ filename: item.filename });
        return;
      }

      // Check bypassed extensions
      const filename = (item.filename || "").toLowerCase();
      const isTorrentFile = filename.endsWith(".torrent") || downloadUrl.toLowerCase().split("?")[0].endsWith(".torrent");
      const isBypassed = (cfg.bypassExtensions || []).some(ext =>
        filename.endsWith(ext.toLowerCase())
      );
      // Allow torrent files if interceptTorrentFiles is enabled
      if (isBypassed && !(isTorrentFile && cfg.interceptTorrentFiles)) {
        suggest({ filename: item.filename });
        return;
      }

      // Check minimum file size (in KB, 0 = no minimum)
      // Only skip if file size is definitively known (> 0) and strictly less than minSizeKb
      const minSizeKb = parseInt(cfg.minFileSizeKb, 10) || 0;
      const totalBytes = (item.totalBytes !== undefined && item.totalBytes > 0)
        ? item.totalBytes
        : (item.fileSize !== undefined && item.fileSize > 0 ? item.fileSize : 0);

      if (minSizeKb > 0 && totalBytes > 0) {
        const sizeKb = totalBytes / 1024;
        if (sizeKb < minSizeKb) {
          recordSkip(`below the ${minSizeKb} KB minimum (${sizeKb.toFixed(1)} KB)`, downloadUrl);
          suggest({ filename: item.filename });
          return;
        }
      }

      // The size is unknown and a minimum is configured. `onDeterminingFilename` fires as the
      // download starts, which is too early for a Content-Length to be there in most cases, so
      // this is the common branch rather than the exception - and it is the one that used to end
      // with My-IDM capturing the file and then dropping it after its own probe, leaving the
      // user with a cancelled browser download and no row. Let the browser have it instead.
      if (minSizeKb > 0 && totalBytes <= 0 && cfg.skipUnknownSizeDownloads !== false) {
        recordSkip(`size unknown and a ${minSizeKb} KB minimum is set`, downloadUrl);
        suggest({ filename: item.filename });
        return;
      }

      // Extract cookies for authenticated downloads
      const cookies = await getCookiesForUrl(downloadUrl);

      const payload = {
        url: downloadUrl,
        filename: item.filename || "",
        total_bytes: totalBytes,
        file_size: totalBytes,
        referrer: item.referrer || "",
        cookies: cookies,
        user_agent: navigator.userAgent
      };

      const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
      if (success) {
        // My-IDM accepted download -> cancel and erase from browser downloads tray
        chrome.downloads.cancel(item.id, () => {
          chrome.downloads.erase({ id: item.id });
        });
        suggest();
      } else {
        // Server offline, rejected, or below size threshold -> fallback to native browser download
        suggest({ filename: item.filename });
      }
    })();

    return true; // Keep suggest callback valid asynchronously
  });
} else if (chrome.downloads && chrome.downloads.onCreated) {
  // --- Mozilla Firefox WebExtension Engine ---
  // Firefox does not support chrome.downloads.onDeterminingFilename;
  // instead, we intercept onCreated, cancel the download, and pass to My-IDM.
  chrome.downloads.onCreated.addListener(async (item) => {
    try {
      const cfg = await getConfig();
      if (!cfg.enabled || !cfg.interceptDownloads) return;

      const downloadUrl = item.finalUrl || item.url || "";
      if (!downloadUrl || !isCapturableUrl(downloadUrl)) return;
      if (isBrowserStreamUrl(downloadUrl)) {
        recordSkip(describeUncapturable(downloadUrl), downloadUrl);
        return;
      }
      if (downloadUrl.includes("127.0.0.1:19582") || downloadUrl.includes("localhost:19582")) return;

      // Extract filename from item or download URL
      let filename = (item.filename || "").toLowerCase();
      if (!filename) {
        try {
          const parsed = new URL(downloadUrl);
          filename = decodeURIComponent(parsed.pathname.split("/").pop() || "").toLowerCase();
        } catch (e) {}
      }

      const isTorrentFile = filename.endsWith(".torrent") || downloadUrl.toLowerCase().split("?")[0].endsWith(".torrent");
      const isBypassed = (cfg.bypassExtensions || []).some(ext =>
        filename.endsWith(ext.toLowerCase())
      );
      if (isBypassed && !(isTorrentFile && cfg.interceptTorrentFiles)) return;

      // Check minimum file size
      const minSizeKb = parseInt(cfg.minFileSizeKb, 10) || 0;
      const totalBytes = item.totalBytes !== undefined && item.totalBytes > 0
        ? item.totalBytes
        : (item.fileSize !== undefined && item.fileSize > 0 ? item.fileSize : 0);
      if (minSizeKb > 0 && totalBytes > 0 && (totalBytes / 1024) < minSizeKb) {
        recordSkip(`below the ${minSizeKb} KB minimum (${(totalBytes / 1024).toFixed(1)} KB)`, downloadUrl);
        return;
      }
      // Unknown size with a minimum configured: leave it to the browser. See the Chromium
      // engine above for why this is the common branch and why capturing is the wrong answer.
      if (minSizeKb > 0 && totalBytes <= 0 && cfg.skipUnknownSizeDownloads !== false) {
        recordSkip(`size unknown and a ${minSizeKb} KB minimum is set`, downloadUrl);
        return;
      }

      // Extract cookies
      const cookies = await getCookiesForUrl(downloadUrl);

      const cleanFilename = item.filename ? item.filename.split(/[\\/]/).pop() : (filename || "");
      const payload = {
        url: downloadUrl,
        filename: cleanFilename,
        total_bytes: totalBytes,
        file_size: totalBytes,
        referrer: item.referrer || "",
        cookies: cookies,
        user_agent: navigator.userAgent
      };

      const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
      if (success) {
        // Cancel and remove from Firefox download manager history
        try {
          chrome.downloads.cancel(item.id, () => {
            try {
              chrome.downloads.erase({ id: item.id });
            } catch (err) {}
          });
        } catch (err) {}
      }
    } catch (err) {
      console.debug("[My-IDM Firefox Engine] Download interception error:", err);
    }
  });
}

// Intercept magnet link navigations when webNavigation scheme filter is supported
if (chrome.webNavigation && chrome.webNavigation.onBeforeNavigate) {
  try {
    chrome.webNavigation.onBeforeNavigate.addListener(async (details) => {
      if (details.frameId !== 0 || !details.url || !details.url.startsWith("magnet:")) return;

      const cfg = await getConfig();
      if (!cfg.enabled || !cfg.interceptDownloads || !cfg.interceptMagnetLinks) return;

      const payload = {
        url: details.url,
        referrer: "",
        cookies: "",
        user_agent: navigator.userAgent
      };

      const success = await sendDownloadToMyIdm(payload, cfg.serverPort || 19582);
      if (success && chrome.tabs && chrome.tabs.remove) {
        try {
          chrome.tabs.remove(details.tabId);
        } catch (e) {}
      }
    }, { url: [{ schemes: ["magnet"] }] });
  } catch (err) {
    console.debug("[My-IDM] webNavigation magnet scheme filter not supported:", err);
  }
}
