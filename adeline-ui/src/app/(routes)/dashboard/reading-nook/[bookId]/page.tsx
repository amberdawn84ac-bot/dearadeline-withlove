'use client';

import { useParams, useRouter } from 'next/navigation';
import { useState, useEffect, useCallback } from 'react';
import { Loader2, AlertCircle, ChevronLeft } from 'lucide-react';
import {
  getBook,
  startReading,
  ReadingSession,
  BookshelfAPIError,
} from '@/lib/bookshelf-client';
import { EPUBReader } from '@/components/reading-nook/EPUBReader';
import { ReflectionModal } from '@/components/reading-nook/ReflectionModal';
import { ReaderProvider } from '@/lib/reader-context';
import { useStudent } from '@/lib/useStudent';
import { curatedBookAsReaderData, findCuratedBook, findCuratedEdition } from '@/lib/public-domain-books';

interface BookData {
  id: string;
  title: string;
  author: string;
  description?: string;
  lexile_level?: number;
  grade_band?: string;
  track: string;
  cover_url?: string;
  source_url: string;
  source_library?: string;
  total_pages?: number;
}

export default function ReadingPage() {
  const params = useParams();
  const bookId = params.bookId as string;

  const { student } = useStudent();
  const studentId = student?.id ?? '';
  if (!studentId) return <p className="p-6">Select or sign in to your reading account to open this book.</p>;
  return <ReadingPageSession key={`${studentId}:${bookId}`} studentId={studentId} bookId={bookId} />;
}

function ReadingPageSession({ studentId, bookId }: { studentId: string; bookId: string }) {
  const router = useRouter();

  const [book, setBook] = useState<BookData | null>(null);
  const [session, setSession] = useState<ReadingSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showReflection, setShowReflection] = useState(false);

  // Do not mount the reader until the authenticated, durable session is loaded.
  useEffect(() => {
    let cancelled = false;
    const loadBook = async () => {
      try {
        const curated = findCuratedBook(bookId);
        const data = curated ? curatedBookAsReaderData(curated) : await getBook(studentId, bookId);
        if (cancelled) return;
        const active = await startReading(studentId, bookId, 'reading');
        if (cancelled) return;
        if (active.student_id !== studentId) throw new Error('Your reading account changed. Please reopen the book.');
        // Use the canonical session's edition for both entry points, including
        // previously imported copies with existing EPUB positions.
        setBook({ ...data, source_url: `/api/reading-books/${encodeURIComponent(active.book_id)}` } as BookData);
        setSession(active);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof BookshelfAPIError && err.statusCode === 404) {
          setError('Book not found. It may have been removed from the library.');
        } else {
          setError(`Failed to load book: ${err instanceof Error ? err.message : 'Unknown error'}`);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    void loadBook();
    return () => { cancelled = true; };
  }, [bookId, studentId]);

  const handleComplete = useCallback(() => {
    setShowReflection(true);
  }, []);

  const handleReflectionClose = useCallback(() => {
    setShowReflection(false);
    // Redirect back to reading nook after reflection
    router.push('/dashboard/reading-nook');
  }, [router]);

  const handleReflectionSuccess = useCallback(() => {
    // Callback triggers onClose which handles the redirect
  }, []);

  // Loading state
  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen bg-[#FFFEF7]">
        <div className="text-center">
          <Loader2 className="w-8 h-8 animate-spin text-[#BD6809] mx-auto mb-4" />
          <p className="text-[#2F4731]/60">Loading book...</p>
        </div>
      </div>
    );
  }

  // Error state
  if (error) {
    return (
      <div className="flex flex-col items-center justify-center h-screen bg-[#FFFEF7] gap-4 px-4">
        <div className="flex items-center gap-3 text-red-600">
          <AlertCircle className="w-6 h-6 flex-shrink-0" />
          <div>
            <p className="font-semibold">Error loading book</p>
            <p className="text-sm text-red-500">{error}</p>
          </div>
        </div>
        <button
          onClick={() => router.push('/dashboard/reading-nook')}
          className="inline-flex items-center gap-2 px-4 py-2 bg-[#2F4731] text-white rounded-lg hover:bg-[#1a2d1f] transition-colors"
        >
          <ChevronLeft className="w-4 h-4" />
          Back to Bookshelf
        </button>
      </div>
    );
  }

  // Render reader
  return (
    <ReaderProvider>
      {book && session ? (
        <>
          <EPUBReader
            bookId={session.book_id}
            sessionId={session.id}
            initialProgress={session}
            studentId={studentId}
            book={book}
            htmlUrl={findCuratedEdition(book.title, book.author)?.readingUrl}
            onComplete={handleComplete}
            onBack={() => router.push('/dashboard/reading-nook')}
          />

          {showReflection && session && (
            <ReflectionModal
              sessionId={session.id}
              studentId={studentId}
              bookTitle={book.title}
              onClose={handleReflectionClose}
              onSuccess={handleReflectionSuccess}
            />
          )}
        </>
      ) : (
        <div className="flex items-center justify-center h-screen bg-[#FFFEF7]">
          <div className="text-center">
            <Loader2 className="w-8 h-8 animate-spin text-[#BD6809] mx-auto mb-4" />
            <p className="text-[#2F4731]/60">Initializing reader...</p>
          </div>
        </div>
      )}
    </ReaderProvider>
  );
}
