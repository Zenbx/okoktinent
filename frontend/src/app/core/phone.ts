/** Retire espaces, points, tirets et parenthèses saisis dans un numéro. */
export function cleanPhone(raw: string): string {
  return raw.replace(/[\s.\-()]/g, '');
}

/** Format international camerounais : 6XXXXXXXX et 2376XXXXXXXX deviennent +2376XXXXXXXX. */
export function normalizePhone(raw: string): string {
  const tel = cleanPhone(raw);
  if (/^6\d{8}$/.test(tel)) return `+237${tel}`;
  if (/^2376\d{8}$/.test(tel)) return `+${tel}`;
  if (/^00237\d{9}$/.test(tel)) return `+${tel.slice(2)}`;
  return tel;
}
