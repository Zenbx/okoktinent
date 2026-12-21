export function fcfa(value: string | number | null | undefined): string {
  const n = Number(value ?? 0);
  return `${new Intl.NumberFormat('fr-FR').format(Number.isFinite(n) ? n : 0)} FCFA`;
}

export function uid(prefix = 'id'): string {
  return `${prefix}-${crypto.randomUUID()}`;
}
