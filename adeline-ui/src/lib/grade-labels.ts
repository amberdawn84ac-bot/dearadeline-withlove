import type { LearnerContext } from './classroom-client';
// Mirror the classroom's explicit-grade adapter. Never infer grades from ages.
export function gradeLabels(level: string): string[] {
  let text = level.trim().toLowerCase().replace(/^family\b\s*/, '');
  const ageGrade = text.match(/^ages?\s+\d{1,2}\s*,\s*((?:grade|year)\s+.+)$/);
  if (ageGrade) text = ageGrade[1];
  text = text.replace(/^grades?\s+/, '');
  const parts = text.split(/\s*(?:,|&|\band\b)\s*/);
  const grades: string[] = [];
  for (const part of parts) {
    const match = part.match(/^(?:(?:grade|year)\s+)?(kindergarten|k|pk|pre-k|[1-9]|1[0-2])(?:st|nd|rd|th)?(?:\s+grade)?$/);
    if (!match) return [];
    const grade = /^(?:k|kindergarten)$/.test(match[1]) ? 'K' : /^(?:pk|pre-k)$/.test(match[1]) ? 'PK' : match[1];
    if (!grades.includes(grade)) grades.push(grade);
  }
  return grades.length <= 10 ? grades : [];
}
export function sameGradeLanes(lanes: { grade: string }[], grades: string[]): boolean {
  return JSON.stringify(lanes.map(lane => lane.grade).sort()) === JSON.stringify([...grades].sort());
}

// Structured context is authoritative; an individual working level takes
// precedence over the declared school grade without changing the latter.
export function guideGradeLabels(level: string, context?: LearnerContext | null): string[] {
  const labels = context
    ? context.mode === 'individual' && context.working_grade ? [context.working_grade] : context.declared_grades
    : gradeLabels(level);
  return labels.length ? labels : ['Unspecified level'];
}
