import { ChangeDetectionStrategy, Component } from '@angular/core';

/** What `docker/40-env.sh` writes into env.js for an image that was built as a release. */
interface AppRelease {
  version: string;
  build: string;
  commit: string;
}

/**
 * The release running in this browser, e.g. `v1.1.0 (build 42)`, or `Local build` when the image (or `nx serve`) was
 * not built as one. It is read at runtime, from `window.__APP_RELEASE__`, so that the same bundle serves any release
 * and a page that names a version is naming the image it came from. See docs/ci-gate-and-releases.md.
 */
export function releaseLabel(): string {
  const release = (globalThis as { __APP_RELEASE__?: Partial<AppRelease> }).__APP_RELEASE__;
  return release?.version && release.build ? `v${release.version} (build ${release.build})` : 'Local build';
}

/** The shell's footer: one quiet line saying which release this is, for a bug report or a test note to quote. */
@Component({
  selector: 'app-footer',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<footer class="app-footer"><bdi dir="ltr">{{ label }}</bdi></footer>`,
})
export class AppFooterComponent {
  protected readonly label = releaseLabel();
}
