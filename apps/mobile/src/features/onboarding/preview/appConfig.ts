import type { PreviewStart } from '../setupDraft';

// Developer shortcut. Normal launch stays on Welcome. Direct entries are always
// temporary and cannot opt in to device storage or restore an auth session.
export const appConfig: {
  readonly startAt: 'welcome' | 'preview' | 'guest' | PreviewStart;
} = {
  startAt: 'welcome',
};
