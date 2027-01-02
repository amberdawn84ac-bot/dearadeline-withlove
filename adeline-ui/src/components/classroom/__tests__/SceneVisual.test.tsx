import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import SceneVisual, { position } from '../SceneVisual';
import type { VisualElement } from '@/lib/classroom-client';

afterEach(cleanup);
const renderVisual=(...elements:VisualElement[])=>render(<SceneVisual visual={{reading:'Inspect each representation.',elements}}/>);

describe('visual-first native lesson figures',()=>{
  it('places signed bars correctly, keeps zero zero and never truncates labels',()=>{
    const label='A label long enough that it must never be silently shortened';
    const {container}=renderVisual({id:'chart',type:'chart',text:'Change (kg)',labels:[label,'No change','Gain'],values:[-2,0,4]});
    expect(screen.getByText(label)).toBeTruthy();
    const bars=container.querySelectorAll<HTMLElement>('[data-chart-bar]');
    expect(bars[0].style.left).toBe('0%');
    expect(parseFloat(bars[0].style.width)).toBeCloseTo(100/3);
    expect(bars[1].style.width).toBe('0%');
    expect(parseFloat(bars[2].style.left)).toBeCloseTo(100/3);
    expect(parseFloat(bars[2].style.width)).toBeCloseTo(200/3);
    expect(within(screen.getByRole('list',{name:'Chart values'})).getByText('-2')).toBeTruthy();
  });
  it('renders a fraction as equal partitions with an accessible count',()=>{
    const {container}=renderVisual({id:'f',type:'fraction_area',text:'Three fourths',alt:'Three equal parts shaded.',values:[3,4]});
    expect(screen.getByRole('img',{name:'3 of 4 equal parts shaded'})).toBeTruthy();
    expect(container.querySelectorAll('[data-shaded=true]')).toHaveLength(3);
    expect(container.querySelectorAll('[data-shaded=false]')).toHaveLength(1);
  });
  it('uses actual numeric spacing and lets the learner inspect markers',()=>{
    const {container}=renderVisual({id:'line',type:'number_line',text:'A number line',alt:'Compare positions.',labels:['Zero','Half','Two'],values:[0,.5,2]});
    expect((container.querySelector('[data-number-position="1"]') as HTMLElement).style.left).toBe('25%');
    fireEvent.click(screen.getByRole('button',{name:'Half (0.5)'}));
    expect(screen.getByRole('button',{name:'Half (0.5)'}).getAttribute('aria-pressed')).toBe('true');
    expect(screen.getByText('Half · 0.5')).toBeTruthy();
    expect(position(0,-1e308,1e308)).toBe(50);
  });
  it('renders chronological and process order with BCE/CE labels, not fictitious spacing',()=>{
    renderVisual({id:'history',type:'timeline',text:'Two dates',alt:'Early then later.',labels:['First event','Second event'],values:[-44,79]},
      {id:'process',type:'process',text:'Investigate',alt:'Observe before explaining.',labels:['Observe','Explain']});
    expect(screen.getByText('44 BCE')).toBeTruthy();
    expect(screen.getByText('79 CE')).toBeTruthy();
    expect(screen.getByText(/spacing not to scale/)).toBeTruthy();
    const steps=within(screen.getByRole('list',{name:'Process stages in order'})).getAllByRole('listitem');
    expect(steps[0].textContent).toContain('Observe');
    expect(steps[1].textContent).toContain('Explain');
  });
  it('keeps staged representations and their reading hidden before reveal',()=>{
    render(<SceneVisual visual={{reading:'This is the explanation.',elements:[{id:'hidden',type:'fraction_area',text:'Answer',alt:'Two halves',values:[2,2]}]}} hiddenIds={['hidden']}/>);
    expect(screen.queryByText('Answer')).toBeNull();
    expect(screen.queryByText('This is the explanation.')).toBeNull();
  });
});

describe('illustrated authoring',()=>{
  it('displays exact relationship labels, details and accessible focus',()=>{
    renderVisual({id:'map',type:'concept_map',text:'Atmosphere',alt:'Two layers of air.',rows:[
      ['contains','Troposphere','Most weather occurs here.'],['contains','Stratosphere','Contains the ozone layer.']]});
    const button=screen.getByRole('button',{name:/Troposphere/});
    expect(screen.getByText('Most weather occurs here.')).toBeTruthy();
    expect(screen.getAllByText('contains')).toHaveLength(2);
    fireEvent.click(button);
    expect(button.getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(screen.getByRole('button',{name:/Stratosphere/}));
    expect(button.getAttribute('aria-pressed')).toBe('false');
  });
  it('renders sourced image and all observations without claiming positional labels',()=>{
    renderVisual({id:'plate',type:'annotated_image',text:'Field photograph',alt:'Two leaves on a stem.',url:'https://example.org/plate.png',rows:[
      ['Leaf','Broad surface'],['Stem','Supports leaves']]});
    expect(screen.getByRole('img',{name:'Two leaves on a stem.'})).toBeTruthy();
    expect(screen.getByText('Observation key')).toBeTruthy();
    expect(screen.getByText('Broad surface')).toBeTruthy();
    expect(screen.getByText('Supports leaves')).toBeTruthy();
  });
});
