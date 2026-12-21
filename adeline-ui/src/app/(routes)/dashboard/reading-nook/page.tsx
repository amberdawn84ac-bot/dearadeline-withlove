'use client';

import { useRouter } from 'next/navigation';
import { useCallback, useState } from 'react';
import { Palette } from 'lucide-react';
import Studio from './Studio';
import Bookshelf from '@/components/reading-nook/Bookshelf';
import { AddBookDialog } from '@/components/reading-nook/AddBookDialog';
import { useStudent } from '@/lib/useStudent';
import { LITTLE_JUST_SO, CURATED_PUBLIC_DOMAIN_BOOKS } from '@/data/learningVault';
import { addBook } from '@/lib/brain-client';
import { startReading } from '@/lib/bookshelf-client';

export default function ReadingNookPage() {
  const router = useRouter();
  const { student } = useStudent();
  const studentId = student?.id ?? '';
  const [refreshKey, setRefreshKey] = useState(0);
  const [error, setError] = useState('');
  const [addingClassic, setAddingClassic] = useState<string | null>(null);

  const handleBookClick = useCallback((bookId: string) => {
    router.push(`/dashboard/reading-nook/${bookId}`);
  }, [router]);

  const handleBookAdded = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  const addClassicToList = useCallback(async (book: { id: string; title: string; author: string }) => {
    if (!studentId) return;
    setAddingClassic(book.id);
    setError('');
    try {
      const imported = await addBook(book.title, book.author);
      await startReading(studentId, imported.id, 'wishlist');
      setRefreshKey((key) => key + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not add this book.');
    } finally {
      setAddingClassic(null);
    }
  }, [studentId]);

  return (
    <div className="min-h-screen bg-[#FFFEF7] pb-12">
      <div className="max-w-7xl mx-auto">
        <div className="px-6 py-8 flex items-center justify-between border-b border-[#E7DAC3]">
          <div>
            <h1 className="text-4xl font-bold text-[#2F4731]" style={{ fontFamily: 'var(--font-emilys-candy), cursive' }}>
              Reading Nook
            </h1>
            <p className="text-sm text-[#2F4731]/60 mt-2">
              Your personal bookshelf, plus a growing shelf of public-domain books we can restore, annotate, and reillustrate.
            </p>
          </div>
          <AddBookDialog onBookAdded={handleBookAdded} />
        </div>

        {error && <p role="alert" className="px-6 pt-4 text-[#8b3434]">{error}</p>}
        <div className="px-6 py-8">
          <Bookshelf key={refreshKey} studentId={studentId} onBookClick={handleBookClick} onSessionUpdate={() => setRefreshKey((k) => k + 1)} />
        </div>

        <section className="px-6 pb-10">
          <div className="flex items-center gap-2 mb-4">
            <Palette className="w-5 h-5 text-[#BD6809]" />
            <div>
              <h2 className="font-black text-xl text-[#2F4731]">Little Just So Stories</h2>
              <p className="text-xs text-[#2F4731]/55">Dear Adeline Classics · 12 individual stories by Rudyard Kipling</p>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 mb-8">
            {LITTLE_JUST_SO.map((story,i)=>(
              <article key={story.id} className={i===0?'sm:col-span-2 rounded-2xl bg-[#2F4731] text-white p-6':'rounded-2xl bg-[#F5F0E8] text-[#2F4731] p-4'}>
                {i===0&&<p className="text-xs uppercase tracking-widest text-[#F3CF85]">Book one · Ages 1–3</p>}
                <h3 className="font-serif text-xl">{story.coverEmoji} {story.editionTitle}</h3>
                {i===0&&<p className="text-sm my-2">Adapted from The Elephant’s Child · 12 watercolor spreads</p>}
                <div className="inline-block bg-white rounded-xl px-4 pb-3 mt-2 text-[#2F4731]"><Studio book={story}/></div>
              </article>
            ))}
          </div>
          <h2 className="font-black text-xl text-[#2F4731] mb-4">Other Classics candidates</h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
            {CURATED_PUBLIC_DOMAIN_BOOKS.map((book) => (
              <article key={book.id} className="rounded-2xl border-2 border-[#E7DAC3] bg-white p-4 flex flex-col">
                <div className="aspect-[2/3] rounded-xl bg-[#F5F0E8] flex items-center justify-center text-6xl mb-3">{book.coverEmoji}</div>
                <p className="text-[10px] uppercase tracking-wider font-black text-[#BD6809]">{book.year} · Public domain</p>
                <h3 className="font-black text-[#2F4731] leading-tight mt-1">{book.title}</h3>
                <p className="text-xs text-[#2F4731]/50 mt-1">{book.author}</p>
                <p className="text-xs text-[#2F4731]/65 mt-3 line-clamp-4">{book.description}</p>
                {book.notes && <p className="text-[11px] text-[#2F4731]/50 mt-3 italic">{book.notes}</p>}
                <div className="mt-auto pt-4 flex gap-2">
                  <button
                    onClick={() => router.push(`/dashboard/reading-nook/${book.id}`)}
                    className="rounded-lg bg-[#2F4731] px-3 py-2 text-xs font-bold text-white"
                  >
                    Read here
                  </button>
                  <button
                    onClick={() => void addClassicToList(book)}
                    disabled={addingClassic === book.id || !studentId}
                    className="rounded-lg border border-[#2F4731] px-3 py-2 text-xs font-bold text-[#2F4731] disabled:opacity-50"
                  >
                    {addingClassic === book.id ? 'Adding…' : 'Add to list'}
                  </button>
                </div>
              <Studio book={book} />
              </article>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
