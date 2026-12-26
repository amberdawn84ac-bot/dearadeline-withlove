'use client';

import { useEffect, useRef, useState, useCallback } from 'react';
import { ChevronLeft, ChevronRight, BookOpen, Clock, X, MessageCircle } from 'lucide-react';
import { TRACK_CONFIG } from './BookCard';
import { useReader } from '@/lib/reader-context';
import { saveReadingCheckpoint, BookshelfAPIError, type ReadingProgress, type ReadingSession } from '@/lib/bookshelf-client';

// epubjs doesn't provide TypeScript types (@types/epubjs not available)
// Using `any` for EPUB book and rendition refs is necessary but safe
// since epubjs has stable API and we validate through runtime behavior
/* eslint-disable @typescript-eslint/no-explicit-any */

interface EPUBReaderProps {
  bookId: string;
  sessionId: string;
  initialProgress?: Pick<ReadingSession, 'current_location' | 'reading_minutes' | 'reading_seconds' | 'progress_revision' | 'bookmarks'>;
  studentId: string;
  book: {
    title: string;
    author: string;
    source_url: string;
    lexile_level?: number;
    track: string;
    cover_url?: string;
  };
  htmlUrl?: string;
  onComplete: () => void;
  onBack: () => void;
}

export function EPUBReader({
  bookId,
  sessionId,
  initialProgress,
  studentId,
  book,
  htmlUrl,
  onComplete,
  onBack,
}: EPUBReaderProps) {
  const viewerRef = useRef<HTMLDivElement>(null);
  const epubRef = useRef<any>(null);
  const bookRef = useRef<any>(null);
  const renditionRef = useRef<any>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isAtEnd, setIsAtEnd] = useState(false);
  const [progress, setProgress] = useState(0);
  const [location, setLocation] = useState<string>(initialProgress?.current_location || '');
  const [readingSeconds, setReadingSeconds] = useState(initialProgress?.reading_seconds ?? (initialProgress?.reading_minutes || 0) * 60);
  const readingMinutes = Math.floor(readingSeconds / 60);
  const [showTOC, setShowTOC] = useState(false);
  const [chapter, setChapter] = useState('');
  const [chapterTitle, setChapterTitle] = useState('');
  const [bookmarks, setBookmarks] = useState<Array<{ cfi: string; chapter: string }>>(initialProgress?.bookmarks || []);

  // Text selection state for "Discuss with Adeline" feature
  const [selectedText, setSelectedText] = useState<string | null>(null);
  const [selectedCfiRange, setSelectedCfiRange] = useState<string | null>(null);
  const [selectionPosition, setSelectionPosition] = useState<{ top: number; left: number } | null>(null);

  const desired = useRef<ReadingProgress>({
    current_location: initialProgress?.current_location || null,
    reading_seconds: initialProgress?.reading_seconds ?? (initialProgress?.reading_minutes || 0) * 60,
    bookmarks: initialProgress?.bookmarks || [],
    revision: initialProgress?.progress_revision || 0,
  });
  const acknowledged = useRef(JSON.stringify(desired.current));
  const readyRef = useRef(false);
  const mountedRef = useRef(false);
  const conflictRef = useRef(false);
  const closingRef = useRef(false);
  const inFlight = useRef<Promise<boolean> | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const readerContext = useReader();

  // Always save the latest event snapshot, not a stale React closure. Serialize
  // writes so a slow network cannot restore an older page after a newer one.
  const saveProgress = useCallback(async (keepalive = false): Promise<boolean> => {
    if (!sessionId || conflictRef.current) return !conflictRef.current;
    if (!readyRef.current) return true;
    if (inFlight.current) return inFlight.current;
    if (JSON.stringify(desired.current) === acknowledged.current) return true;
    const snapshot = { ...desired.current };
    if (mountedRef.current && !keepalive) setSaving(true);
    const job = (async () => {
      try {
        const saved = await saveReadingCheckpoint(studentId, sessionId, snapshot, keepalive);
        if (saved.student_id !== studentId || saved.id !== sessionId || typeof saved.progress_revision !== 'number') {
          throw new Error('Reading checkpoint was not acknowledged');
        }
        const revision = saved.progress_revision;
        const accepted = { ...snapshot, revision, reading_seconds: saved.reading_seconds ?? snapshot.reading_seconds };
        acknowledged.current = JSON.stringify(accepted);
        desired.current = { ...desired.current, revision, reading_seconds: Math.max(desired.current.reading_seconds, accepted.reading_seconds) };
        if (mountedRef.current) {
          setReadingSeconds(desired.current.reading_seconds);
          setSaveError(null);
          if (desired.current.current_location !== snapshot.current_location ||
              desired.current.bookmarks !== snapshot.bookmarks) {
            // A navigation/bookmark event arrived while this request was in flight.
            queueMicrotask(() => { if (mountedRef.current) void saveProgress(); });
          }
        }
        return true;
      } catch (err) {
        if (err instanceof BookshelfAPIError && [401, 403, 409].includes(err.statusCode)) conflictRef.current = true;
        if (mountedRef.current) setSaveError(conflictRef.current
          ? 'Reading progress changed or your account changed. Reopen the book to resume.'
          : 'Reading progress has not saved yet. Retry before closing.');
        return false;
      } finally {
        inFlight.current = null;
        if (mountedRef.current) setSaving(false);
      }
    })();
    inFlight.current = job;
    return job;
  }, [sessionId, studentId]);

  const flush = useCallback(async () => {
    closingRef.current = true;
    try {
      // The first save may already be in flight. Flush any newer snapshot too.
      if (!(await saveProgress())) return false;
      return await saveProgress();
    } finally { closingRef.current = false; }
  }, [saveProgress]);

  const handleLeave = useCallback((action: () => void) => {
    if (!inFlight.current && JSON.stringify(desired.current) === acknowledged.current) {
      action();
      return;
    }
    void flush().then(ok => { if (ok && mountedRef.current) action(); });
  }, [flush]);

  useEffect(() => {
    mountedRef.current = true;
    const timer = setInterval(() => {
      if (!readyRef.current || closingRef.current || document.visibilityState === 'hidden' || conflictRef.current) return;
      desired.current = { ...desired.current, reading_seconds: desired.current.reading_seconds + 1 };
      setReadingSeconds(desired.current.reading_seconds);
    }, 1000);
    const autosave = setInterval(() => { void saveProgress(); }, 15000);
    const onHidden = () => { if (document.visibilityState === 'hidden') void saveProgress(true); };
    const onPageHide = () => { void saveProgress(true); };
    document.addEventListener('visibilitychange', onHidden);
    window.addEventListener('pagehide', onPageHide);
    return () => {
      mountedRef.current = false;
      clearInterval(timer);
      clearInterval(autosave);
      document.removeEventListener('visibilitychange', onHidden);
      window.removeEventListener('pagehide', onPageHide);
      void saveProgress(true);
    };
  }, [saveProgress]);

  // Initialize EPUB.js
  useEffect(() => {
    let cancelled = false;
    let activeBook: any = null;
    const initEPUB = async () => {
      try {
        setLoading(true);
        setError(null);
        readyRef.current = false;

        // Dynamic import to avoid SSR issues
        const EPub = (await import('epubjs')).default;
        if (cancelled) return;

        // Create new book
        const newBook = new (EPub as any)({
          requestCredentials: true,
        });

        activeBook = newBook;
        bookRef.current = newBook;
        epubRef.current = EPub;

        // Load book from source_url
        // The authenticated proxy URL has no .epub suffix; never infer a folder.
        await newBook.open(book.source_url, 'epub');
        if (cancelled) return;

        // Create rendition
        const rendition = newBook.renderTo(viewerRef.current, {
          width: '100%',
          height: '100%',
          flow: 'paginated',
        });

        renditionRef.current = rendition;

        // Helper function to get chapter title from navigation
        const getChapterTitle = (href: string): string => {
          if (!newBook.navigation || !newBook.navigation.toc) {
            return 'Current Section';
          }
          
          // Find matching TOC item by href
          const findTocItem = (items: any[], targetHref: string): string | null => {
            for (const item of items) {
              // Check if href matches (strip any anchor fragments)
              const itemHref = item.href?.split('#')[0];
              const target = targetHref?.split('#')[0];
              
              if (itemHref === target && item.label) {
                return item.label.trim();
              }
              
              // Check subitems
              if (item.subitems?.length > 0) {
                const subResult = findTocItem(item.subitems, targetHref);
                if (subResult) return subResult;
              }
            }
            return null;
          };
          
          const title = findTocItem(newBook.navigation.toc, href);
          return title || 'Current Section';
        };

        // Create event handlers with proper references for cleanup
        const handleRelocated = (location: any) => {
          if (cancelled || !location?.start?.cfi) return;
          const cfi = location.start.cfi;
          const href = location.start.href;
          // Ignore preliminary first-page events while restoring an existing CFI.
          if (!readyRef.current && initialProgress?.current_location) return;
          desired.current = { ...desired.current, current_location: cfi };
          if (readyRef.current) void saveProgress();
          
          setLocation(cfi);
          setChapter(href);
          
          // Extract chapter title from navigation
          const chapterTitle = getChapterTitle(href);
          setChapterTitle(chapterTitle);
          
          let fraction = 0;
          try { fraction = newBook.locations.percentageFromCfi(cfi) || 0; } catch { /* Index builds asynchronously. */ }
          // Update context with current location
          if (readerContext) {
            readerContext.setLocation({
              cfi,
              chapterTitle,
              href,
              progress: Math.round(Math.max(0, fraction) * 100),
            });
          }

          setIsAtEnd(Boolean(location.atEnd));

          // Update progress percentage
          setProgress(Math.round(Math.max(0, fraction) * 100));
        };
        
        // Handle text selection for "Discuss with Adeline" feature
        const handleSelected = (cfiRange: string, contents: any) => {
          // Get selected text from the range
          const selected = rendition.getRange(cfiRange);
          if (selected && selected.toString().trim()) {
            const text = selected.toString().trim();
            setSelectedText(text);
            setSelectedCfiRange(cfiRange);
            
            // Calculate position for floating button
            const range = selected.getRangeAt(0);
            const rect = range.getBoundingClientRect();
            setSelectionPosition({
              top: rect.top - 50, // Position above selection
              left: rect.left + rect.width / 2,
            });
            
            // Pass to context
            if (readerContext) {
              readerContext.setSelectedText(text, cfiRange);
            }
          }
        };

        const handleError = (err: any) => {
          readyRef.current = false;
          console.error('Rendition error:', err);
          if (err.message && err.message.includes('404')) {
            setError('Unable to load this book. Please try again later.');
          } else {
            setError('An error occurred while loading the book.');
          }
        };

        rendition.on('relocated', handleRelocated);
        rendition.on('error', handleError);
        rendition.on('selected', handleSelected);

        // Restore the exact saved EPUB CFI (or legacy chapter reference).
        await rendition.display(initialProgress?.current_location || undefined);
        if (cancelled) return;
        const restored = await rendition.currentLocation?.();
        if (cancelled) return;
        readyRef.current = true;
        setLoading(false);
        if (restored?.start?.cfi) handleRelocated(restored);
        void saveProgress();
        
        // Set current book in context
        if (readerContext) {
          readerContext.setCurrentBook({
            id: bookId,
            title: book.title,
            author: book.author,
            track: book.track,
            lexile_level: book.lexile_level,
          });
        }

        // Index chapters in the background; the first page is already readable.
        void newBook.ready.then(() => {
          if (!cancelled) return newBook.locations.generate();
        }).catch((err: unknown) => console.warn('Book progress index unavailable:', err));
      } catch (err: any) {
        if (cancelled) return;
        console.error('Error initializing EPUB:', err);
        readyRef.current = false;
        setError(initialProgress?.current_location ? 'The saved reading position could not be opened. Your saved position has not been cleared.' : err.message || 'Failed to load book');
        setLoading(false);
      }
    };

    void initEPUB();
    return () => {
      cancelled = true;
      activeBook?.destroy?.();
      bookRef.current = null;
      renditionRef.current = null;
    };
  }, [book.source_url]);

  // Handle previous chapter
  const handlePrevious = useCallback(async () => {
    if (renditionRef.current) {
      await renditionRef.current.prev();
      void saveProgress();
    }
  }, [saveProgress]);

  // Handle next chapter
  const handleNext = useCallback(async () => {
    if (renditionRef.current) {
      await renditionRef.current.next();
      saveProgress();
    }
  }, [saveProgress]);

  // Handle TOC
  const handleTOC = useCallback(async (href: string) => {
    if (renditionRef.current) {
      await renditionRef.current.display(href);
      setShowTOC(false);
      saveProgress();
    }
  }, [saveProgress]);

  // Bookmarks use the exact saved CFI, never the chapter's first page.
  const handleBookmark = useCallback(() => {
    if (!location || !chapter || !readyRef.current) return;
    const existing = desired.current.bookmarks;
    if (existing.length >= 100 && !existing.some(b => b.cfi === location)) {
      setSaveError('You have 100 bookmarks. Remove one before adding another.');
      return;
    }
    const next = existing.some(b => b.cfi === location)
      ? existing.filter(b => b.cfi !== location)
      : [...existing, { cfi: location, chapter }];
    desired.current = { ...desired.current, bookmarks: next };
    setBookmarks(next);
    void saveProgress();
  }, [location, chapter, saveProgress]);

  const handleNavigateToBookmark = useCallback(async (bookmark: { cfi: string; chapter: string }) => {
    if (renditionRef.current) await renditionRef.current.display(bookmark.cfi);
  }, []);

  // Get track color
  const trackColor = TRACK_CONFIG[book.track as keyof typeof TRACK_CONFIG]?.color || '#2F4731';

  if (error) {
    if (htmlUrl) {
      return (
        <div className="flex h-screen flex-col bg-[#FFFEF7]">
          <div className="flex items-center justify-between border-b-2 border-[#E7DAC3] bg-white px-6 py-4">
            <button onClick={onBack} className="flex items-center gap-2 text-[#2F4731]" type="button">
              <X className="h-5 w-5" /> Close
            </button>
            <p className="font-bold text-[#2F4731]">{book.title}</p>
            <span className="text-xs text-[#2F4731]/55">Public-domain edition · position not tracked</span>
          </div>
          <iframe title={book.title} src={htmlUrl} className="h-full w-full border-0 bg-white" />
          <div className="border-t border-[#E7DAC3] bg-white px-6 py-3">
            <a href={htmlUrl} target="_blank" rel="noreferrer" className="text-sm font-bold text-[#BD6809]">
              Open the public-domain edition
            </a>
          </div>
        </div>
      );
    }
    return (
      <div className="flex flex-col items-center justify-center w-full h-screen bg-[#FFFEF7] gap-4">
        <p className="text-red-600 font-semibold">{error}</p>
        <button
          onClick={onBack}
          className="px-4 py-2 bg-[#2F4731] text-white rounded-lg hover:bg-[#BD6809] transition-colors"
        >
          Back to Shelf
        </button>
      </div>
    );
  }

  return (
    <div className="flex h-screen bg-[#FFFEF7]">
      {/* ── Main Reader ── */}
      <div className="flex-1 flex flex-col">
        {/* Controls bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b-2 border-[#E7DAC3] bg-white">
          <button
            onClick={() => handleLeave(onBack)}
            className="flex items-center gap-2 text-[#2F4731] hover:text-[#BD6809] transition-colors"
            aria-label="Close book and return to bookshelf"
          >
            <X className="w-5 h-5" />
            Close
          </button>
          <div className="flex items-center gap-4">
            <button
              onClick={handlePrevious}
              className="p-2 hover:bg-[#E7DAC3] rounded-lg transition-colors"
              disabled={loading}
              aria-label="Go to previous chapter"
            >
              <ChevronLeft className="w-5 h-5 text-[#2F4731]" />
            </button>
            <span
              className="text-sm text-[#2F4731]/60 min-w-12 text-center"
              aria-label={`Reading progress: ${progress} percent`}
            >
              {progress}%
            </span>
            <button
              onClick={handleNext}
              className="p-2 hover:bg-[#E7DAC3] rounded-lg transition-colors"
              disabled={loading}
              aria-label="Go to next chapter"
            >
              <ChevronRight className="w-5 h-5 text-[#2F4731]" />
            </button>
            <button
              onClick={() => setShowTOC(!showTOC)}
              className="px-3 py-1 text-sm bg-[#E7DAC3] hover:bg-[#BD6809] text-[#2F4731] rounded-lg transition-colors"
              aria-label={showTOC ? 'Close table of contents' : 'Open table of contents'}
            >
              TOC
            </button>
            <button
              onClick={handleBookmark}
              className={`p-2 rounded-lg transition-colors ${
                bookmarks.some((b) => b.cfi === location)
                  ? 'bg-[#BD6809] text-white'
                  : 'hover:bg-[#E7DAC3] text-[#2F4731]'
              }`}
              aria-label={
                bookmarks.some((b) => b.cfi === location)
                  ? 'Remove bookmark'
                  : 'Add bookmark'
              }
            >
              <BookOpen className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="px-4 py-1 text-xs text-[#2F4731]/70 bg-[#FFFEF7]" aria-live="polite">
          {saveError ? (
            <div role="alert" className="flex flex-wrap gap-2 items-center">
              <span>{saveError}</span>
              <button type="button" className="underline" onClick={() => void saveProgress()}>Retry save</button>
              <button type="button" className="underline" onClick={onBack}>Leave without unsaved changes</button>
            </div>
          ) : saving ? 'Saving reading progress…' : 'Reading progress saves automatically'}
        </div>
        <div className="md:hidden px-4 pb-1 text-xs text-[#2F4731]/70">{readingMinutes} min · {bookmarks.length} bookmarks (open TOC)</div>
        {/* EPUB viewer */}
        <div className="flex-1 overflow-auto relative" aria-busy={loading}>
          <div ref={viewerRef} data-testid="epub-viewer" className="absolute inset-0" />
          {loading && <div role="status" className="absolute inset-0 z-10 flex items-center justify-center bg-[#FFFEF7]">
            <p className="text-[#2F4731]/60">Loading book...</p>
          </div>}
          {/* Floating Discuss Button - appears when text is selected */}
          {selectedText && selectionPosition && (
            <button
              onClick={() => {
                // Trigger the discussion via context
                if (readerContext) {
                  readerContext.setSelectedText(selectedText, selectedCfiRange || undefined);
                }
                // Clear selection after clicking
                setSelectedText(null);
                setSelectionPosition(null);
              }}
              className="fixed z-50 flex items-center gap-2 px-4 py-2 
                         bg-[#BD6809] hover:bg-[#9A5507] text-white 
                         rounded-full shadow-lg 
                         transition-all duration-200 
                         animate-in fade-in zoom-in"
              style={{
                top: `${selectionPosition.top}px`,
                left: `${selectionPosition.left}px`,
                transform: 'translateX(-50%)',
              }}
              aria-label="Discuss selected text with Adeline"
            >
              <MessageCircle className="w-4 h-4" />
              <span className="text-sm font-semibold">Discuss</span>
              {/* Tooltip arrow */}
              <div 
                className="absolute -bottom-1 left-1/2 -translate-x-1/2 
                           w-2 h-2 bg-[#BD6809] rotate-45"
              />
            </button>
          )}
        </div>

        {/* Finish button (at end) */}
        {isAtEnd && (
          <div className="px-6 py-4 border-t-2 border-[#E7DAC3] bg-white flex items-center justify-between">
            <p className="text-[#2F4731] font-semibold">You&apos;ve reached the end of the book!</p>
            <button
              onClick={() => handleLeave(onComplete)}
              className="px-6 py-2 bg-[#BD6809] text-white rounded-lg hover:bg-[#2F4731] transition-colors font-semibold"
            >
              Mark as Complete
            </button>
          </div>
        )}
      </div>

      {/* ── Sidebar ── */}
      <div className="w-80 border-l-2 border-[#E7DAC3] bg-white p-6 overflow-y-auto hidden md:flex flex-col gap-6">
        {/* Book metadata */}
        <div className="space-y-3">
          {book.cover_url && (
            <img
              src={book.cover_url}
              alt={book.title}
              className="w-full h-40 object-cover rounded-lg bg-[#E7DAC3]"
            />
          )}
          <h2 className="font-bold text-lg text-[#2F4731] line-clamp-2">{book.title}</h2>
          <p className="text-sm text-[#2F4731]/60">{book.author}</p>
          <div className="flex gap-2">
            <span
              className="px-3 py-1 text-xs font-bold text-white rounded-full"
              style={{ backgroundColor: trackColor }}
            >
              {TRACK_CONFIG[book.track as keyof typeof TRACK_CONFIG]?.label || book.track}
            </span>
            {book.lexile_level && (
              <span className="px-3 py-1 text-xs font-bold bg-[#E7DAC3] text-[#2F4731] rounded-full">
                {book.lexile_level}L
              </span>
            )}
          </div>
        </div>

        {/* Progress */}
        <div className="space-y-2">
          <p className="text-sm font-semibold text-[#2F4731]">Progress</p>
          <div className="w-full h-2 bg-[#E7DAC3] rounded-full overflow-hidden">
            <div
              className="h-full bg-[#BD6809] transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-xs text-[#2F4731]/60">{progress}% complete</p>
        </div>

        {/* Reading time */}
        <div className="flex items-center gap-2 text-sm text-[#2F4731]">
          <Clock className="w-4 h-4" />
          <span>{readingMinutes} minutes reading time</span>
        </div>

        {/* Bookmarks */}
        {bookmarks.length > 0 && (
          <div className="space-y-2 pt-4 border-t border-[#E7DAC3]">
            <p className="text-sm font-semibold text-[#2F4731]">
              Bookmarks ({bookmarks.length})
            </p>
            <div className="space-y-1 max-h-32 overflow-y-auto">
              {bookmarks.map((bookmark) => (
                <button
                  key={bookmark.cfi}
                  onClick={() => handleNavigateToBookmark(bookmark)}
                  className="text-xs text-[#BD6809] hover:text-[#2F4731] w-full text-left px-2 py-1 rounded hover:bg-[#E7DAC3] transition-colors"
                  aria-label={`Jump to bookmark at ${bookmark.chapter}`}
                >
                  Bookmark
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* ── TOC Modal ── */}
      {showTOC && bookRef.current && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50"
          onClick={() => setShowTOC(false)}
        >
          <div
            className="bg-white rounded-lg max-h-96 w-96 overflow-y-auto shadow-lg"
            role="dialog"
            aria-labelledby="toc-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sticky top-0 bg-white border-b border-[#E7DAC3] px-6 py-4 flex items-center justify-between">
              <h3 id="toc-title" className="font-bold text-[#2F4731]">
                Table of Contents
              </h3>
              <button
                onClick={() => setShowTOC(false)}
                className="text-[#2F4731]/60 hover:text-[#2F4731]"
                aria-label="Close table of contents"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {bookmarks.length > 0 && (
              <div className="md:hidden border-b border-[#E7DAC3] p-3">
                <p className="text-sm font-bold text-[#2F4731] px-3 pb-2">Your bookmarks</p>
                {bookmarks.map((bookmark, index) => (
                  <button key={bookmark.cfi} type="button"
                    className="w-full text-left px-3 py-2 text-sm text-[#BD6809]"
                    onClick={() => { void handleNavigateToBookmark(bookmark); setShowTOC(false); }}>
                    Bookmark {index + 1}
                  </button>
                ))}
              </div>
            )}
            <div className="divide-y divide-[#E7DAC3]">
              {bookRef.current.navigation.toc.map((item: any, idx: number) => (
                <button
                  key={idx}
                  onClick={() => handleTOC(item.href)}
                  className="w-full text-left px-6 py-3 hover:bg-[#E7DAC3] transition-colors text-sm text-[#2F4731] font-medium focus:outline-none focus:ring-2 focus:ring-[#BD6809] focus:ring-inset"
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
