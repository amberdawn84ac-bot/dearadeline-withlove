import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ActivityLab from '../ActivityLab';
import type { ClassroomScene } from '@/lib/classroom-client';

const scene: ClassroomScene = {
  id: 'heat', title: 'Where does the energy go?', type: 'interactive', content: 'Explore the water model.',
  key_points: [], actions: [{ role_id: 'adeline', text: 'Predict what will change.' }],
  learner_task: 'Explain what happened.', success_criteria: ['Use recorded results.'],
  family_roles: { elementary: 'Describe ice and water.', middle: 'Explain energy changes.', high_school: 'Evaluate model assumptions.' },
  question: null, simulation: null, materials: [], steps: [],
  interaction: { kind: 'water_heating', prediction_prompt: 'What happens as energy enters the ice?', observation_prompt: 'Compare your prediction with the results.', nodes: [], edges: [], formula: 'H2O' },
};
const prediction = 'Temperature rises until the ice melts.';

describe('Investigation activities', () => {
  it('keeps results hidden until the prediction is successfully saved', async () => {
    const save = vi.fn().mockRejectedValueOnce(new Error('Connection lost')).mockResolvedValue(undefined);
    const dirty = vi.fn();
    render(<ActivityLab scene={scene} saving={false} onSave={save} onDirty={dirty} />);
    expect(screen.queryByLabelText('Energy added')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Your prediction'), { target: { value: prediction } });
    fireEvent.click(screen.getByText('Save prediction and explore'));
    await screen.findByText('Connection lost');
    expect(screen.queryByLabelText('Energy added')).not.toBeInTheDocument();
    fireEvent.click(screen.getByText('Save prediction and explore'));
    await screen.findByLabelText('Energy added');
    expect(save).toHaveBeenLastCalledWith(prediction, { stage: 'prediction', prediction, inputs: {}, trials: [] });
    expect(dirty).toHaveBeenLastCalledWith(false);
  });
  it('records observations and selected trials together, keeping the original prediction', async () => {
    const save = vi.fn().mockResolvedValue(undefined), dirty = vi.fn();
    render(<ActivityLab scene={scene} saved={{ text: prediction, activity: { stage: 'prediction', prediction, inputs: {}, trials: [] } }} saving={false} onSave={save} onDirty={dirty} />);
    fireEvent.change(screen.getByLabelText('Energy added'), { target: { value: '20.9' } });
    expect(screen.getByText('Temperature').parentElement).toHaveTextContent('0°C');
    fireEvent.click(screen.getByText('Record this result'));
    expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('20.9 kJ → 0°C');
    fireEvent.change(screen.getByLabelText('Your observations'), { target: { value: 'Melting used energy without warming the water.' } });
    fireEvent.click(screen.getByText('Save observations and results'));
    await waitFor(() => expect(save).toHaveBeenCalledWith('Melting used energy without warming the water.', { stage: 'observation', prediction, inputs: { energy_kj: 20.9 }, trials: [{ energy_kj: 20.9 }] }));
    expect(screen.queryByLabelText('Your prediction')).not.toBeInTheDocument();
  });
  it('restores saved controls, predictions, trials and observations', () => {
    render(<ActivityLab scene={scene} saved={{ text: 'Half the ice melted.', activity: { stage: 'observation', prediction, inputs: { energy_kj: 20.9 }, trials: [{ energy_kj: 20.9 }] } }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
    expect(screen.getByLabelText('Energy added')).toHaveValue('20.9');
    expect(screen.getByLabelText('Your observations')).toHaveValue('Half the ice melted.');
    expect(screen.getByText(prediction)).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('50%');
  });
  it('accounts for gas that escapes instead of destroying matter', () => {
    const massScene: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'mass_balance' } };
    render(<ActivityLab scene={massScene} saved={{ text: prediction, activity: { stage: 'prediction', prediction, inputs: {}, trials: [] } }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
    fireEvent.click(screen.getByText('Run to completion'));
    expect(screen.getByText('Scale + escaped gas').parentElement).toHaveTextContent('205 g');
    expect(screen.getByText('Scale reading').parentElement).not.toHaveTextContent('50.85');
    fireEvent.click(screen.getByLabelText('Closed: flexible gas collector'));
    expect(screen.getByText('Scale reading').parentElement).toHaveTextContent('205 g');
  });
  it('supports keyboard-accessible diagram inspection and actual relationships', () => {
    const diagram: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'diagram', nodes: [{ id: 'a', label: 'Evidence', detail: 'An observation we can inspect.' }, { id: 'b', label: 'Claim', detail: 'An explanation that can be tested.' }], edges: [{ source: 'a', target: 'b', label: 'supports or challenges' }] } };
    render(<ActivityLab scene={diagram} saved={{ text: prediction, activity: { stage: 'prediction', prediction, inputs: {}, trials: [] } }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Claim' }));
    expect(screen.getByText('An explanation that can be tested.')).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Connections' })).toHaveTextContent('supports or challenges');
    fireEvent.click(screen.getByText('Record this result'));
    expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('Inspected: Claim');
  });
  it('rejects extra carbon as a correct water composition', () => {
    const molecule: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'molecule_builder' } };
    render(<ActivityLab scene={molecule} saved={{ text: prediction, activity: { stage: 'prediction', prediction, inputs: {}, trials: [] } }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
    fireEvent.change(screen.getByLabelText('H atoms'), { target: { value: '2' } });
    fireEvent.change(screen.getByLabelText('O atoms'), { target: { value: '1' } });
    expect(screen.getByText(/These counts match/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('C atoms'), { target: { value: '1' } });
    expect(screen.queryByText(/These counts match/)).not.toBeInTheDocument();
    expect(screen.getByText(/Extra atoms remain extra/)).toBeInTheDocument();
  });
});


it('records and restores an energy ramp trial with the original prediction', async () => {
  const lab: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'energy_ramp' } };
  const saved = { text: prediction, activity: { stage: 'prediction' as const, prediction, inputs: {}, trials: [] } };
  const save = vi.fn().mockResolvedValue(undefined);
  const { unmount } = render(<ActivityLab scene={lab} saved={saved} saving={false} onSave={save} onDirty={vi.fn()} />);
  fireEvent.change(screen.getByLabelText('Descent'), { target: { value: '100' } });
  fireEvent.change(screen.getByLabelText('Released energy transferred to thermal'), { target: { value: '50' } });
  fireEvent.click(screen.getByText('Record this result'));
  expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('kinetic 19.6 J; thermal 19.6 J; total 39.2 J');
  fireEvent.change(screen.getByLabelText('Your observations'), { target: { value: 'The two stores share the energy.' } });
  fireEvent.click(screen.getByText('Save observations and results'));
  const inputs = { mass_kg: 2, height_m: 2, descent_pct: 100, thermal_pct: 50 };
  const activity = { stage: 'observation' as const, prediction, inputs, trials: [inputs] };
  await waitFor(() => expect(save).toHaveBeenCalledWith('The two stores share the energy.', activity));
  unmount();
  render(<ActivityLab scene={lab} saved={{ text: 'The two stores share the energy.', activity }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
  expect(screen.getByLabelText('Descent')).toHaveValue('100');
  expect(screen.getByLabelText('Released energy transferred to thermal')).toHaveValue('50');
  expect(screen.getByLabelText('Your observations')).toHaveValue('The two stores share the energy.');
});


it('explores circuit topology, records results, and restores the switch state', async () => {
  const lab: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'dc_circuit' } };
  const saved = { text: prediction, activity: { stage: 'prediction' as const, prediction, inputs: {}, trials: [] } };
  const save = vi.fn().mockResolvedValue(undefined);
  const { unmount } = render(<ActivityLab scene={lab} saved={saved} saving={false} onSave={save} onDirty={vi.fn()} />);
  fireEvent.click(screen.getByLabelText('Parallel'));
  fireEvent.click(screen.getByText('Record this result'));
  expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('source 400 mA, A 200 mA, B 200 mA');
  fireEvent.click(screen.getByLabelText('Open switch'));
  fireEvent.click(screen.getByText('Record this result'));
  expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('source 0 mA');
  fireEvent.change(screen.getByLabelText('Your observations'), { target: { value: 'Open switch stops the current.' } });
  fireEvent.click(screen.getByText('Save observations and results'));
  const inputs = { voltage_v: 6, resistance_a: 30, resistance_b: 30, topology: 'parallel', switch_state: 'open' };
  const activity = { stage: 'observation' as const, prediction, inputs, trials: [{ ...inputs, switch_state: 'closed' }, inputs] };
  await waitFor(() => expect(save).toHaveBeenCalledWith('Open switch stops the current.', activity));
  unmount();
  render(<ActivityLab scene={lab} saved={{ text: 'Open switch stops the current.', activity }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
  expect(screen.getByLabelText('Parallel')).toBeChecked();
  expect(screen.getByLabelText('Open switch')).toBeChecked();
  expect(screen.getByLabelText('Your observations')).toHaveValue('Open switch stops the current.');
});

it('adjusts fraction partitions atomically, compares exact amounts and restores trials', async () => {
  const lab: ClassroomScene = { ...scene, interaction: { ...scene.interaction!, kind: 'fraction_compare' } };
  const saved = { text: prediction, activity: { stage: 'prediction' as const, prediction, inputs: {}, trials: [] } };
  const save = vi.fn().mockResolvedValue(undefined);
  const { unmount } = render(<ActivityLab scene={lab} saved={saved} saving={false} onSave={save} onDirty={vi.fn()} />);
  expect(screen.getByLabelText('Fraction A is equal to fraction B')).toHaveTextContent('1/2 = 2/4');
  fireEvent.change(screen.getByLabelText('Shaded parts in B'), { target: { value: '4' } });
  fireEvent.change(screen.getByLabelText('Equal parts in B'), { target: { value: '3' } });
  expect(screen.getByLabelText('Shaded parts in B')).toHaveValue('3');
  expect(screen.getByLabelText('Fraction A is less than fraction B')).toHaveTextContent('1/2 < 3/3');
  fireEvent.click(screen.getByText('Record this result'));
  expect(screen.getByRole('list', { name: 'Recorded trials' })).toHaveTextContent('equivalent numerators 3 and 6 over 6');
  fireEvent.change(screen.getByLabelText('Your observations'), { target: { value: 'B is now a whole.' } });
  fireEvent.click(screen.getByText('Save observations and results'));
  const inputs = { numerator_a: 1, denominator_a: 2, numerator_b: 3, denominator_b: 3 };
  const activity = { stage: 'observation' as const, prediction, inputs, trials: [inputs] };
  await waitFor(() => expect(save).toHaveBeenCalledWith('B is now a whole.', activity));
  unmount();
  render(<ActivityLab scene={lab} saved={{ text: 'B is now a whole.', activity }} saving={false} onSave={vi.fn()} onDirty={vi.fn()} />);
  expect(screen.getByLabelText('Equal parts in B')).toHaveValue('3');
  expect(screen.getByLabelText('Shaded parts in B')).toHaveValue('3');
  expect(screen.getByLabelText('Your observations')).toHaveValue('B is now a whole.');
});

it('illustrates air compression only after prediction, retaining the same particle count', () => {
  const lab: ClassroomScene = {...scene, interaction:{...scene.interaction!,kind:'air_volume'}};
  const saved = {text:prediction, activity:{stage:'prediction' as const,prediction,inputs:{},trials:[]}};
  const {container} = render(<ActivityLab scene={lab} saved={saved} saving={false} onSave={vi.fn()} onDirty={vi.fn()}/>);
  expect(container.querySelectorAll('[data-air-particle]')).toHaveLength(24);
  fireEvent.change(screen.getByLabelText('Volume'),{target:{value:'20'}});
  expect(screen.getByRole('img',{name:/same number of particles in 20 mL/})).toBeVisible();
  expect(container.querySelectorAll('[data-air-particle]')).toHaveLength(24);
  expect(screen.getByText('Pressure').parentElement).toHaveTextContent('253.31 kPa');
});
