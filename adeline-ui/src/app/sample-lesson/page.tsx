import type { Metadata } from 'next';
import Link from 'next/link';
import SceneVisual from '@/components/classroom/SceneVisual';

export const metadata: Metadata = {
  title: 'When the River Meets the Sea | Dear Adeline sample lesson',
  description: 'Try a hands-on family science investigation about fresh and salt water. No account required.',
};

export default function SampleLesson() {
  return (
    <main className="min-h-screen bg-[#fbf5ea] px-5 py-8 text-[#263b2d] sm:py-14">
      <div className="mx-auto max-w-3xl">
        <Link href="/" className="inline-flex min-h-11 items-center font-bold underline">← Dear Adeline</Link>
        <p className="mt-6 text-xs font-black uppercase tracking-[.14em] text-[#79531e]">Free sample · Family science</p>
        <h1 className="mt-2 text-4xl leading-tight sm:text-6xl" style={{ fontFamily: 'var(--font-emilys-candy), Georgia, serif' }}>When the River Meets the Sea</h1>
        <p className="mt-4 text-xl">Why can water from the same estuary settle into layers?</p>
        <p className="mt-2 text-sm">Try the prediction and explanation online, or do the experiment together. Nothing is saved.</p>

        <section className="mt-6 rounded-2xl border border-[#d3c5a9] bg-[#fffdf7] p-5 sm:p-7" aria-labelledby="lab-materials">
          <h2 id="lab-materials" className="text-2xl font-bold">Gather your materials</h2>
          <p className="mt-2">Two clear cups, room-temperature water, table salt, a spoon, paper and pencil. Food coloring is optional.</p>
        </section>

        <div className="mt-7 space-y-6">
          <section aria-labelledby="lab-predict">
            <h2 id="lab-predict" className="text-2xl font-bold">1. Make a prediction</h2>
            <p className="mt-2">Imagine a river meeting the ocean. Draw the water from the side. Which water do you think will be near the top, and which near the bottom? Explain why before looking at the answer.</p>
          </section>
          <section aria-labelledby="lab-try">
            <h2 id="lab-try" className="text-2xl font-bold">2. Try it</h2>
            <p className="mt-2">Half fill one cup with water and dissolve a tablespoon of salt in it. Add food coloring to the salty water if you have it. Put plain water in the second cup. Slowly pour a little plain water over the back of a spoon into the salty cup. Look from the side. Draw what you see and compare it with your prediction.</p>
          </section>
          <details className="rounded-2xl border border-[#b9cbb6] bg-[#ebf2e9] p-5">
            <summary className="cursor-pointer font-black">3. Reveal the explanation and a sample observation</summary>
            <p className="mt-3">Dissolved salt makes water denser. If the water is the same temperature and you pour carefully, the less-dense fresh water can sit above the salt water. Real estuaries can also mix because of tides, wind, or river flow.</p>
            <div className="mt-4">
              <SceneVisual visual={{reading:'At equal temperature, carefully poured fresh water can remain above denser salt water. Mixing can disrupt this boundary.', elements:[{id:'estuary-layers',type:'layer_stack',text:'Fresh and salt water',labels:['Fresh water (less dense)','Salt water (more dense)'],alt:'The sketch represents fresh water above salt water in this controlled demonstration.'}]}}/>
            </div>
            <p className="mt-2"><strong>Sample observation:</strong> The colored salt water stayed mostly below the clear layer after a slow pour. When I stirred, the boundary disappeared.</p>
          </details>
          <section aria-labelledby="lab-family">
            <h2 id="lab-family" className="text-2xl font-bold">One experiment, two ways to show learning</h2>
            <ul className="mt-2 list-disc space-y-2 pl-6">
              <li><strong>Early learner:</strong> Draw the two layers and point out which is fresh and which is salty.</li>
              <li><strong>Older learner:</strong> Explain how the observation supports or challenges the prediction. Suggest a way to compare a slow pour with a fast pour.</li>
            </ul>
            <p className="mt-4 rounded-xl bg-[#fffdf7] p-4"><strong>Example learning record:</strong> Science · Compared a prediction with an observation. Evidence: labeled drawing and a short explanation. This is a sample only; no work or credit is recorded here.</p>
          </section>
        </div>

        <Link href="/login?parent=1&mode=register" className="mt-8 inline-flex min-h-12 items-center rounded-full bg-[#294c35] px-6 py-3 font-black text-white underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-4">Create a family account</Link>
      </div>
    </main>
  );
}
