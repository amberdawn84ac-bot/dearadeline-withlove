import type { ClassroomTrack } from './classroom-client';

export const ESTUARY_ITEM = 'reference-estuary-salinity';
export const ESTUARY_TITLE = 'When the River Meets the Sea';
export const ENERGY_ITEM = 'reference-energy-ramp';
export const ENERGY_TITLE = 'Energy lab: where does the energy go?';
export const FRACTION_ITEM = 'reference-visual-fractions';
export const FRACTION_TITLE = 'Fractions: compare parts of the same whole';
export const CIRCUIT_ITEM = 'reference-electric-circuit';
export const CIRCUIT_TITLE = 'Electric circuits: one path or two?';
export const EQUIVALENCE_ITEM = 'reference-fraction-equivalence';
export const EQUIVALENCE_TITLE = 'Fraction lab: different names, same amount';
export const REFERENCE_LESSONS: Record<string, { title: string; track: ClassroomTrack; level: string; description: string; family: boolean; library: boolean; linkLabel: string }> = {
  [ESTUARY_ITEM]: { title: ESTUARY_TITLE, track: 'CREATION_SCIENCE', level: 'family', family: true, library: false, linkLabel: 'Try the estuary lab', description: 'Investigate why water can settle into layers, then use what you find to plan an estuary field measurement.' },
  [FRACTION_ITEM]: { title: FRACTION_TITLE, track: 'APPLIED_MATHEMATICS', level: '3', family: false, library: true, linkLabel: 'Try a visual fractions lesson', description: 'Explore equal parts using shaded fraction areas and a number line. This ready-to-open lesson does not require AI generation.' },
  [ENERGY_ITEM]: { title: ENERGY_TITLE, track: 'CREATION_SCIENCE', level: 'family', family: true, library: true, linkLabel: 'Try the energy investigation', description: 'Investigate a sled’s potential, kinetic and thermal energy using a working model. This ready-to-open family lab does not require AI generation.' },
  [CIRCUIT_ITEM]: { title: CIRCUIT_TITLE, track: 'CREATION_SCIENCE', level: 'family', family: true, library: true, linkLabel: 'Explore electric circuits', description: 'Compare series and parallel arrangements with a virtual circuit, then test your reasoning. No physical wiring or AI lesson generation required.' },
  [EQUIVALENCE_ITEM]: { title: EQUIVALENCE_TITLE, track: 'APPLIED_MATHEMATICS', level: 'family', family: true, library: true, linkLabel: 'Build equivalent fractions', description: 'Divide two equal-sized wholes, compare shaded portions and investigate equivalent fractions. Open this family lab without AI lesson generation.' },
};
