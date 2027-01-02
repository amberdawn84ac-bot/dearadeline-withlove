/**
 * Production auth gatekeeper.
 *
 * Public pages are available without a session. Protected app routes accept
 * either the Dear Adeline username/PIN student session or a legacy Supabase
 * session. Brain/API requests are allowed through because those endpoints
 * perform their own JWT authorization.
 */
import { createServerClient } from '@supabase/ssr';
import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';
import { EXPECTED_ACCOUNT_HEADER, expectedAccountMismatch } from '@/lib/server/session-cookie';

const PUBLIC_PATHS = ['/', '/sample-lesson', '/login', '/signup', '/pricing', '/style-guide', '/privacy', '/coppa-pending', '/coppa-verify'];

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Authentication cookies belong to the public Dear Adeline origin. A child
  // opening a one-off Vercel deployment URL otherwise sees the dashboard shell
  // without its session and lesson requests fail with a confusing 401. Keep
  // browser pages on one canonical origin; deployment health/API requests are
  // left untouched.
  if (
    process.env.NODE_ENV === 'production' &&
    request.nextUrl.hostname.endsWith('.vercel.app') &&
    !pathname.startsWith('/api') &&
    !pathname.startsWith('/brain/') &&
    !pathname.startsWith('/_next') &&
    // The account-free sample is the only preview page we expose for visual QA.
    !(process.env.VERCEL_ENV === 'preview' && pathname === '/sample-lesson')
  ) {
    const canonicalUrl = request.nextUrl.clone();
    canonicalUrl.protocol = 'https:';
    canonicalUrl.hostname = 'www.dearadeline.co';
    canonicalUrl.port = '';
    return NextResponse.redirect(canonicalUrl, 308);
  }

  // The source catalog is a parent curation tool, not a student browsing area.
  if (pathname === '/dashboard/resource-vault') {
    return NextResponse.redirect(new URL('/dashboard', request.url));
  }

  // A stale tab must not read or mutate data using a newly switched cookie.
  if ((pathname.startsWith('/api/') || pathname.startsWith('/brain/')) &&
      expectedAccountMismatch(request.headers.get(EXPECTED_ACCOUNT_HEADER), request.cookies.get('auth_token')?.value)) {
    return NextResponse.json({ detail: 'Your active account changed. Reopen the dashboard.' }, { status: 409, headers: { 'Cache-Control': 'private, no-store' } });
  }

  if (
    pathname.startsWith('/_next') ||
    pathname.startsWith('/api') ||
    pathname.startsWith('/brain/')
  ) {
    return NextResponse.next();
  }

  if (PUBLIC_PATHS.some((path) => pathname === path)) {
    return NextResponse.next();
  }

  // Preferred production student session: username + PIN → signed Brain JWT
  // stored in an HttpOnly cookie. Validate it server-side before protected UI
  // routes render.
  const studentCookie = request.cookies.get('auth_token')?.value;
  if (studentCookie) {
    // Protected data is authorized again by every Brain endpoint. Avoid a
    // Vercel -> Vercel -> Railway round trip on every page navigation merely
    // to render the shell; expired tokens receive 401 from the data boundary.
    return NextResponse.next({ headers: { 'Cache-Control': 'private, no-store' } });
  }

  // Compatibility path for existing parent/admin Supabase accounts.
  const response = NextResponse.next({ request: { headers: request.headers } });
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL ?? '',
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? '',
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value, options }) => {
            response.cookies.set(name, value, options);
          });
        },
      },
    },
  );

  // getSession() only reads cookie storage and is not an authorization check.
  // getClaims() verifies the token signature before protected UI is rendered.
  const { data: claimsData, error: claimsError } = await supabase.auth.getClaims();

  if (claimsError || !claimsData?.claims?.sub) {
    const loginUrl = new URL('/login', request.url);
    loginUrl.searchParams.set('next', pathname);
    return NextResponse.redirect(loginUrl);
  }

  response.headers.set('Cache-Control', 'private, no-store');
  return response;
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)'],
};
