const FIELD_LABELS: Record<string, string> = {
  telephone: 'Téléphone',
  motDePasse: 'Mot de passe',
  nouveauMotDePasse: 'Nouveau mot de passe',
  ancienMotDePasse: 'Ancien mot de passe',
  confirmationMotDePasse: 'Confirmation',
  email: 'E-mail',
  nom: 'Nom',
  prenom: 'Prénom',
  adresse: 'Adresse',
  codeOtp: 'Code',
};

interface FieldError {
  field?: string;
  message?: string;
}

export function detailOf(err: unknown): string {
  if (err && typeof err === 'object') {
    const e = err as {
      status?: number;
      detail?: string;
      message?: string;
      error?: { detail?: string; title?: string; errors?: FieldError[] } | string;
    };
    if (e.error && typeof e.error === 'object') {
      const first = e.error.errors?.find((f) => f.message);
      if (first) {
        const label = first.field && first.field !== 'non_field' ? FIELD_LABELS[first.field] || first.field : '';
        return label ? `${label} : ${first.message}` : first.message!;
      }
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
