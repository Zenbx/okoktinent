export function detailOf(err: unknown): string {
  if (err && typeof err === 'object') {
    const e = err as {
      status?: number;
      detail?: string;
      message?: string;
      error?: { detail?: string; title?: string } | string;
    };
    if (e.error && typeof e.error === 'object') {
      if (e.error.detail) return e.error.detail;
      if (e.error.title) return e.error.title;
    }
    if (e.detail) return e.detail;
    if (e.status === 0) return 'Impossible de joindre le serveur.';
    if (e.status === 401) return 'Accès refusé. Vérifiez vos identifiants.';
    if (e.status === 500) return 'Le serveur a rencontré une erreur. Réessayez dans un instant.';
    if (e.message && !e.message.startsWith('Http failure')) return e.message;
  }
  return 'Une erreur est survenue.';
}
