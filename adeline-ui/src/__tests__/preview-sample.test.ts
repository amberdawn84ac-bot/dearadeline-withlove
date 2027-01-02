import { afterEach, describe, expect, it, vi } from 'vitest';
import { NextRequest } from 'next/server';
import { middleware } from '../middleware';

afterEach(() => vi.unstubAllEnvs());

describe('public sample preview isolation', () => {
  it('permits the account-free sample only in a preview deployment', async () => {
    vi.stubEnv('NODE_ENV', 'production');
    vi.stubEnv('VERCEL_ENV', 'preview');
    const host = 'https://dearadeline-preview.vercel.app';
    expect((await middleware(new NextRequest(host + '/sample-lesson'))).status).toBe(200);
    for (const path of ['/dashboard/lesson/private', '/login', '/sample-lesson/private']) {
      const response = await middleware(new NextRequest(host + path));
      expect(response.status).toBe(308);
      expect(response.headers.get('location')).toBe('https://www.dearadeline.co' + path);
    }
    for (const env of ['production', undefined]) {
      vi.stubEnv('VERCEL_ENV', env);
      const response = await middleware(new NextRequest(host + '/sample-lesson'));
      expect(response.status).toBe(308);
      expect(response.headers.get('location')).toBe('https://www.dearadeline.co/sample-lesson');
    }
  });
});
