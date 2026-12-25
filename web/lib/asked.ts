/** The company that an address such as /marketlens/companies/UBER/ asks for, if it asks for one. */
export function askedCompany(path: string): string | undefined {
  const parts = path.split("/").filter(Boolean);
  const at = parts.indexOf("companies");
  const asked = at < 0 ? undefined : parts[at + 1];
  if (asked === undefined) return undefined;
  try {
    return decodeURIComponent(asked);
  } catch {
    return asked; // not a text that an address can have
  }
}
