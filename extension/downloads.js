// Shared download-folder helpers for background, options and the report page.
// Chrome downloads only accept paths relative to the user's Downloads folder.
(function (root) {
  const DEFAULT_DIR = "chess";
  const INVALID_DIR_CHARS = /[<>:"|?*\u0000-\u001f]/;

  // Returns a clean relative directory ("" = Downloads root) or null when the
  // value is not a safe relative path (absolute, drive letter, "..", bad chars).
  function cleanDir(value) {
    const raw = String(value ?? "").trim().replace(/\\/g, "/");
    if (!raw) return "";
    if (raw.startsWith("/") || /^[A-Za-z]:/.test(raw)) return null;
    const parts = raw.split("/").map((part) => part.trim()).filter(Boolean);
    if (!parts.length) return "";
    if (parts.some((part) => part === "." || part === ".." || INVALID_DIR_CHARS.test(part))) {
      return null;
    }
    return parts.join("/");
  }

  function normalizeDir(value, fallback = DEFAULT_DIR) {
    const cleaned = cleanDir(value);
    return cleaned === null || cleaned === "" ? fallback : cleaned;
  }

  function joinPath(dir, filename) {
    const folder = normalizeDir(dir);
    return `${folder}/${filename}`;
  }

  const api = { DEFAULT_DIR, cleanDir, normalizeDir, joinPath };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.LcbDownloads = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
