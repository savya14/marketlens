/** Changes some of what is asked for and keeps the rest; undefined takes a part away. */
export function queryWith(query: string, changes: Record<string, string | undefined>): string {
  const params = new URLSearchParams(query);
  for (const [name, value] of Object.entries(changes)) {
    if (value === undefined) params.delete(name);
    else params.set(name, value);
  }
  // Commas between tickers can be read; URLSearchParams would write %2C.
  const text = params.toString().replaceAll("%2C", ",");
  return text === "" ? "" : `?${text}`;
}
