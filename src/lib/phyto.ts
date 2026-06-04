// Shared helpers for the /phyto section.

export const eppoUrl = (code: string): string => `https://gd.eppo.int/taxon/${code}`;

export type Kingdom = 'virus' | 'bacterium' | 'phytoplasma' | 'other';

// Derive a pathogen kingdom from its name (the data has no kingdom field).
//   'Candidatus Liberibacter …'                  -> bacterium
//   '… phytoplasma' / '… yellowing …'            -> phytoplasma
//   genus ending in '…virus' (ICTV viral genera) -> virus
//   everything else (viroids, fungi, nematodes…) -> other
export function kingdomOf(name: string | null | undefined): Kingdom {
  const n = (name ?? '').toLowerCase();
  if (n.includes('liberibacter')) return 'bacterium';
  if (n.includes('phytoplasma') || n.includes('yellowing')) return 'phytoplasma';
  if ((name ?? '').trim().split(' ')[0].toLowerCase().endsWith('virus')) return 'virus';
  return 'other';
}
