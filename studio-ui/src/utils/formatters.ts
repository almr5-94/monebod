/**
 * Centralized locale-aware formatting utilities.
 *
 * Strictly pins Arabic rendering to `ar-KW-u-nu-latn` and English to `en-US`,
 * normalizing any Eastern/Western Arabic-Indic numerals so 100% of rendered
 * digits are ASCII `0-9` (never `٠-٩`).
 */

export type StudioLocale = "en" | "ar";

export const LOCALE_TAGS: Record<StudioLocale, string> = {
  en: "en-US",
  ar: "ar-KW-u-nu-latn",
};

const ARABIC_INDIC_MAP: Record<string, string> = {
  "\u0660": "0",
  "\u0661": "1",
  "\u0662": "2",
  "\u0663": "3",
  "\u0664": "4",
  "\u0665": "5",
  "\u0666": "6",
  "\u0667": "7",
  "\u0668": "8",
  "\u0669": "9",
  "\u06F0": "0",
  "\u06F1": "1",
  "\u06F2": "2",
  "\u06F3": "3",
  "\u06F4": "4",
  "\u06F5": "5",
  "\u06F6": "6",
  "\u06F7": "7",
  "\u06F8": "8",
  "\u06F9": "9",
};

/** Guarantee every digit in a formatted string is ASCII `0-9`. */
export function toAsciiDigits(value: string): string {
  return value.replace(/[\u0660-\u0669\u06F0-\u06F9]/g, (ch) => ARABIC_INDIC_MAP[ch] ?? ch);
}

function resolveTag(locale: StudioLocale): string {
  return locale === "ar" ? LOCALE_TAGS.ar : LOCALE_TAGS.en;
}

function asciiPad2(n: number): string {
  const clamped = Math.max(0, Math.floor(n));
  return clamped < 10 ? `0${clamped}` : String(clamped);
}

/**
 * Format a numeric value using `ar-KW-u-nu-latn` or `en-US` with ASCII `0-9` digits.
 */
export function formatNumber(
  value: number | string | null | undefined,
  locale: StudioLocale = "en",
  options?: Intl.NumberFormatOptions
): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return "—";
  const formatted = new Intl.NumberFormat(resolveTag(locale), {
    numberingSystem: "latn",
    ...options,
  }).format(num);
  return toAsciiDigits(formatted);
}

/**
 * Format currency (default USD) with Latin digits `0-9`.
 */
export function formatCurrency(
  value: number | null | undefined,
  locale: StudioLocale = "en",
  currency = "USD"
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return formatNumber(value, locale, {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/**
 * Format a Date, ISO string, or epoch timestamp (seconds or ms) pinned to
 * `ar-KW-u-nu-latn` or `en-US` with ASCII `0-9` digits.
 */
export function formatDate(
  value: Date | number | string | null | undefined,
  locale: StudioLocale = "en",
  options: Intl.DateTimeFormatOptions = {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }
): string {
  if (value === null || value === undefined || value === "") return "—";
  let date: Date;
  if (value instanceof Date) {
    date = value;
  } else if (typeof value === "number") {
    if (!Number.isFinite(value) || value <= 0) return "—";
    // Support Unix epoch in seconds (10 digits) or milliseconds (13 digits).
    const ms = value < 1e12 ? value * 1000 : value;
    date = new Date(ms);
  } else {
    date = new Date(value);
  }
  if (Number.isNaN(date.getTime())) return "—";
  const formatted = new Intl.DateTimeFormat(resolveTag(locale), {
    numberingSystem: "latn",
    ...options,
  }).format(date);
  return toAsciiDigits(formatted);
}

/**
 * Format seconds into SMPTE timecode `HH:MM:SS:FF` (or `MM:SS:FF` when `includeHours` is false).
 * Always uses ASCII `0-9` digits regardless of locale.
 */
export function formatTimecode(
  seconds: number | null | undefined,
  fps = 24,
  _locale: StudioLocale = "en",
  includeHours = true
): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return includeHours ? "00:00:00:00" : "00:00:00";
  }
  const safeFps = fps > 0 && Number.isFinite(fps) ? Math.round(fps) : 24;
  const totalFrames = Math.max(0, Math.round(seconds * safeFps));
  const ff = totalFrames % safeFps;
  const totalSeconds = Math.floor(totalFrames / safeFps);
  const ss = totalSeconds % 60;
  const totalMinutes = Math.floor(totalSeconds / 60);
  const mm = totalMinutes % 60;
  const hh = Math.floor(totalMinutes / 60);

  if (includeHours) {
    return toAsciiDigits(`${asciiPad2(hh)}:${asciiPad2(mm)}:${asciiPad2(ss)}:${asciiPad2(ff)}`);
  }
  return toAsciiDigits(`${asciiPad2(totalMinutes)}:${asciiPad2(ss)}:${asciiPad2(ff)}`);
}

/**
 * Format a compact duration `M:SS` using Latin digits `0-9`.
 */
export function formatDuration(
  seconds: number | null | undefined,
  locale: StudioLocale = "en"
): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return "0:00";
  }
  const s = Math.round(seconds);
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return toAsciiDigits(`${formatNumber(m, locale)}:${asciiPad2(rem)}`);
}

/**
 * Format relative elapsed time from a Unix epoch timestamp in seconds.
 */
export function formatRelativeTime(
  epochSeconds: number | null | undefined,
  locale: StudioLocale = "en"
): string {
  if (!epochSeconds || !Number.isFinite(epochSeconds) || epochSeconds <= 0) {
    return locale === "ar" ? "—" : "—";
  }
  const diff = Math.max(0, Date.now() / 1000 - epochSeconds);
  if (diff < 60) {
    return locale === "ar" ? "الآن" : "just now";
  }
  if (diff < 3600) {
    const mins = formatNumber(Math.round(diff / 60), locale);
    return locale === "ar" ? `منذ ${mins} د` : `${mins}m ago`;
  }
  if (diff < 86400) {
    const hrs = formatNumber(Math.round(diff / 3600), locale);
    return locale === "ar" ? `منذ ${hrs} س` : `${hrs}h ago`;
  }
  const days = formatNumber(Math.round(diff / 86400), locale);
  return locale === "ar" ? `منذ ${days} ي` : `${days}d ago`;
}

export function mediaURL(projectId: string, relPath: string): string {
  return `/media/${encodeURIComponent(projectId)}/${relPath
    .split("/")
    .map(encodeURIComponent)
    .join("/")}`;
}

export function thumbURL(projectId: string, relPath: string, w = 640): string {
  return `/thumb/${encodeURIComponent(projectId)}/${relPath
    .split("/")
    .map(encodeURIComponent)
    .join("/")}?w=${w}`;
}
