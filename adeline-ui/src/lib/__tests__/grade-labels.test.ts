import { describe, expect, it } from 'vitest';
import { gradeLabels, sameGradeLanes } from '../grade-labels';

describe('explicit grade lanes', () => {
  it.each([
    ['1, 6, 11', ['1', '6', '11']],
    ['1st, 6th, 11th', ['1', '6', '11']],
    ['Family grades K, 6 and 11', ['K', '6', '11']],
    ['grades 6, 6', ['6']],
    ['Age 11, grade 5', ['5']],
    ['Family ages 11–16', []],
    ['ages 11, 12', []],
    ['grade 6, age 11', []],
    ['1, 16', []],
    ['PK, K', ['PK', 'K']],
  ])('parses %s without treating ages as grades', (label, expected) => {
    expect(gradeLabels(label as string)).toEqual(expected);
  });
  it('detects changes without regenerating for reordered grades', () => {
    expect(sameGradeLanes([{grade:'1'}, {grade:'6'}], ['6','1'])).toBe(true);
    expect(sameGradeLanes([{grade:'1'}, {grade:'6'}], ['1','7'])).toBe(false);
  });
});
