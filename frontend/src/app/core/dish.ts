export function dishKind(idOrName: string): string {
  const value = idOrName.toLowerCase();
  if (value.includes('feuille')) return 'feuilles';
  if (value.includes('brun')) return 'brun';
  if (value.includes('plantain')) return 'plantain';
  if (value.includes('naturel')) return 'naturel';
  return 'blanc';
}

export function dishPhoto(idOrName: string): string {
  switch (dishKind(idOrName)) {
    case 'feuilles':
      return '/photos/okok-feuilles.jpg';
    case 'brun':
      return '/photos/kongo-ikok.jpg';
    case 'plantain':
      return '/photos/plantain.jpg';
    case 'naturel':
      return '/photos/okok-naturel.jpg';
    default:
      return '/photos/okok-manioc.jpg';
  }
}
