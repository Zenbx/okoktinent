export function detailOf(err: unknown): string {
  if (err && typeof err === 'object') {
    const e = err as { detail?: string; message?: string; error?: { detail?: string; title?: string } };
    return e.error?.detail || e.error?.title || e.detail || e.message || 'Une erreur est survenue.';
  }
  return 'Une erreur est survenue.';
}
