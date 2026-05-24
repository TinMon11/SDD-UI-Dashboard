/**
 * Format a raw token count into a human-readable string.
 * Examples: 450 → "450", 1200 → "1.2k", 45300 → "45.3k", 1200000 → "1.2M"
 */
export function formatTokens(n: number): string {
  if (n >= 1_000_000) {
    return `${(n / 1_000_000).toFixed(1)}M`
  }
  if (n >= 1_000) {
    return `${(n / 1_000).toFixed(1)}k`
  }
  return String(n)
}

/**
 * Format elapsed seconds into mm:ss display.
 * Examples: 4 → "0:04", 83 → "1:23", 765 → "12:45"
 */
export function formatElapsed(seconds: number): string {
  const s = Math.floor(seconds)
  const mins = Math.floor(s / 60)
  const secs = s % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}
