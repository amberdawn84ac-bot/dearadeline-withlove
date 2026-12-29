import { describe, expect, it } from 'vitest';
import { airVolume, dcCircuit, energyRamp, fractionCompare, massBalance, waterHeating } from '../classroom-models';

describe('Classroom model invariants', () => {
  it('has ice warming, melting, liquid warming, boiling and vapor warming', () => {
    expect(waterHeating(0)).toEqual({ temperature: -20, solid: 1, liquid: 0, gas: 0 });
    expect(waterHeating(20.9).temperature).toBe(0);
    expect(waterHeating(20.9).solid).toBeCloseTo(.5);
    expect(waterHeating(192.24).temperature).toBe(100);
    expect(waterHeating(192.24).gas).toBeCloseTo(.5);
    expect(waterHeating(330).temperature).toBeGreaterThan(100);
  });
  it('preserves particle fractions throughout every supported energy step', () => {
    let previous = -20;
    for (let tenth = 0; tenth <= 3300; tenth++) {
      const m = waterHeating(tenth / 10);
      expect(m.solid + m.liquid + m.gas).toBeCloseTo(1);
      expect(m.temperature).toBeGreaterThanOrEqual(previous - 1e-10);
      previous = m.temperature;
    }
  });
  it('accounts for escaped gas and never reports a mass below the assembly', () => {
    for (const soda_g of [0, .1, 5, 50]) for (const vinegar_g of [0, 10, 50, 200]) for (const progress of [0, .5, 1]) for (const system of ['open', 'closed']) {
      const m = massBalance({ soda_g, vinegar_g, progress, system });
      expect(m.scale + m.escaped).toBeCloseTo(m.initial);
      expect(m.scale).toBeGreaterThanOrEqual(150);
      if (system === 'closed') expect(m.scale).toBe(m.initial);
    }
  });
  it('uses the limiting reactant to calculate carbon dioxide', () => {
    expect(massBalance({ soda_g: .840066, vinegar_g: 120.104, progress: 1, system: 'open' }).gas).toBeCloseTo(.440095);
    expect(massBalance({ soda_g: 50, vinegar_g: 10, progress: 1, system: 'open' }).gas).toBeCloseTo(.5 / 60.052 * 44.0095);
  });
  it('keeps sealed-air pressure times volume constant', () => {
    for (const volume of [20, 50, 75, 100]) expect(airVolume(volume).product).toBeCloseTo(5066.25);
    expect(airVolume(50).pressure).toBeCloseTo(101.325);
    expect(airVolume(25).pressure).toBeCloseTo(202.65);
  });
});


describe('Energy ramp', () => {
  it('accounts for potential, kinetic, and thermal energy across the supported model', () => {
    for (const mass_kg of [0.5, 2, 10]) for (const height_m of [0.5, 2, 5]) for (const descent_pct of [0, 25, 50, 100]) for (const thermal_pct of [0, 20, 80]) {
      const m = energyRamp({ mass_kg, height_m, descent_pct, thermal_pct });
      expect(m.potential + m.kinetic + m.thermal).toBeCloseTo(m.initial);
      expect(m.potential).toBeCloseTo(m.initial * (1 - descent_pct / 100));
      expect(m.thermal).toBeCloseTo(m.initial * descent_pct / 100 * thermal_pct / 100);
      expect(m.kinetic).toBeCloseTo(mass_kg * m.speed ** 2 / 2);
    }
    expect(energyRamp({ mass_kg: 2, height_m: 2, descent_pct: 100, thermal_pct: 50 }).kinetic).toBeCloseTo(19.6);
  });
});


describe('Native electricity and fraction models', () => {
  it('preserves current relationships and power balance', () => {
    for (const voltage_v of [1, 6, 12]) for (const resistance_a of [10, 30, 100]) for (const resistance_b of [10, 60, 100]) for (const topology of ['series', 'parallel']) for (const switch_state of ['open', 'closed']) {
      const m = dcCircuit({ voltage_v, resistance_a, resistance_b, topology, switch_state });
      expect(m.powerA + m.powerB).toBeCloseTo(m.sourcePower);
      if (switch_state === 'open') expect(m.sourceCurrent + m.currentA + m.currentB).toBe(0);
      else if (topology === 'series') {
        expect(m.currentA).toBe(m.currentB);
        expect(m.voltageA + m.voltageB).toBeCloseTo(voltage_v);
      } else {
        expect(m.currentA + m.currentB).toBeCloseTo(m.sourceCurrent);
        expect(m.voltageA).toBeCloseTo(voltage_v);
        expect(m.voltageB).toBeCloseTo(voltage_v);
      }
    }
  });
  it('compares every supported fraction pair using integer equivalents', () => {
    for (let da = 1; da <= 12; da++) for (let na = 0; na <= da; na++)
      for (let db = 1; db <= 12; db++) for (let nb = 0; nb <= db; nb++) {
        const m = fractionCompare({ numerator_a: na, denominator_a: da, numerator_b: nb, denominator_b: db });
        const difference = na * db - nb * da;
        expect(m.relation).toBe(difference < 0 ? 'less' : difference > 0 ? 'greater' : 'equal');
        expect(m.left * da).toBe(na * m.common);
        expect(m.right * db).toBe(nb * m.common);
      }
  });
});
