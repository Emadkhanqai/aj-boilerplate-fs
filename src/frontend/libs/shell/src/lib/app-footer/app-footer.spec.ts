import { provideZonelessChangeDetection } from '@angular/core';
import { render, screen } from '@testing-library/angular';
import { afterEach, describe, expect, it } from 'vitest';
import { AppFooterComponent } from './app-footer';

const page = globalThis as { __APP_RELEASE__?: unknown };

async function footerText(): Promise<string> {
  await render(AppFooterComponent, { providers: [provideZonelessChangeDetection()] });
  return screen.getByRole('contentinfo').textContent?.trim() ?? '';
}

describe('AppFooterComponent', () => {
  afterEach(() => delete page.__APP_RELEASE__);

  it('shows the version and build the container was built as', async () => {
    page.__APP_RELEASE__ = { version: '1.4.2', build: '418', commit: 'abc1234' };
    expect(await footerText()).toBe('v1.4.2 (build 418)');
  });

  it('says so when this is not a release build', async () => {
    expect(await footerText()).toBe('Local build');
  });

  it('never shows half a release', async () => {
    page.__APP_RELEASE__ = { version: '1.4.2' };
    expect(await footerText()).toBe('Local build');
  });
});
