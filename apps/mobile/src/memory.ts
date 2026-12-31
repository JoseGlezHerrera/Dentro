/** What this browser remembers. Private windows may refuse to, and the app has to work without it. */
export function recall(name: string): string | null {
  try {
    return localStorage.getItem(`dentro.${name}`);
  } catch {
    return null;
  }
}

export function keep(name: string, value: string): void {
  try {
    localStorage.setItem(`dentro.${name}`, value);
  } catch {
    // Nothing to do: the address of the page still works.
  }
}
