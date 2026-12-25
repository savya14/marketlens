/** Hands a text that was made in the browser to the visitor as a file. */
export function saveFile(name: string, type: string, text: string): void {
  const file = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  Object.assign(document.createElement("a"), { href: file, download: name }).click();
  // Not at once: Safari reads the file a moment after the click.
  setTimeout(() => URL.revokeObjectURL(file), 10_000);
}
