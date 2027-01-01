import type { Checkpoint } from '../setupDraft';
import { decodeCheckpoint, encodeCheckpoint } from './checkpoint';

const key = 'tnyx.preview.onboarding.v1';
const timeoutMs = 3000;

type Storage = {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
  removeItem(key: string): Promise<void>;
};
type Status =
  | 'idle'
  | 'loading'
  | 'readError'
  | 'invalid'
  | 'ready'
  | 'saving'
  | 'clearing'
  | 'slow'
  | 'saveError'
  | 'clearError';
type Snapshot = { status: Status; point: Checkpoint | null };

// One local writer for the preview route, including across route remounts.
// Never race a slow write against a newer save or completion cleanup.
export class PreviewDraftStore {
  private snapshot: Snapshot = { status: 'idle', point: null };
  private listeners = new Set<() => void>();
  private timer?: ReturnType<typeof setTimeout>;
  private writing = false;
  private pending = false;

  constructor(private readonly storage: Storage) {}

  getSnapshot = () => this.snapshot;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  private publish(status: Status, point = this.snapshot.point) {
    this.snapshot = { status, point };
    this.listeners.forEach((listener) => listener());
  }

  load = async () => {
    if (!__DEV__ || !['idle', 'readError'].includes(this.snapshot.status))
      return;
    this.publish('loading');
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      const raw = await Promise.race([
        this.storage.getItem(key),
        new Promise<never>((_, reject) => {
          timer = setTimeout(
            () => reject(new Error('Draft unavailable.')),
            timeoutMs,
          );
        }),
      ]);
      const point = raw === null ? null : decodeCheckpoint(raw);
      this.publish(raw !== null && !point ? 'invalid' : 'ready', point);
    } catch {
      this.publish('readError');
    } finally {
      clearTimeout(timer);
    }
  };

  save = (point: Checkpoint) => {
    if (
      !__DEV__ ||
      !['ready', 'saving', 'slow', 'saveError'].includes(this.snapshot.status)
    )
      return;
    const previous = this.snapshot.point;
    if (!previous && this.snapshot.status === 'slow') return;
    if (
      previous?.draft === point.draft &&
      previous.furthest === point.furthest &&
      previous.profile === point.profile
    )
      return;
    const advanced = previous?.furthest !== point.furthest;
    this.publish(this.snapshot.status === 'slow' ? 'slow' : 'saving', point);
    this.pending = true;
    clearTimeout(this.timer);
    if (advanced) this.flush();
    else this.timer = setTimeout(this.flush, 300);
  };

  clear = () => {
    if (
      !__DEV__ ||
      ['loading', 'readError', 'idle'].includes(this.snapshot.status)
    )
      return;
    this.publish('clearing', null);
    this.pending = true;
    this.flush();
  };

  // Completion must observe the actual removal, including any earlier write.
  // Temporary runs never request a clear and cannot affect another draft.
  clearForHome = () => {
    if (
      !__DEV__ ||
      ['idle', 'loading', 'readError', 'invalid'].includes(this.snapshot.status)
    ) {
      return Promise.resolve(false);
    }
    return new Promise<boolean>((resolve) => {
      const unsubscribe = this.subscribe(() => {
        const { status, point } = this.snapshot;
        if (status !== 'clearError' && !(status === 'ready' && !point)) return;
        unsubscribe();
        resolve(status === 'ready');
      });
      this.clear();
    });
  };

  retry = () => {
    if (this.snapshot.status === 'readError') void this.load();
    else if (this.snapshot.status === 'clearError') this.clear();
    else if (this.snapshot.status === 'saveError') {
      this.publish('saving');
      this.pending = true;
      this.flush();
    }
  };

  flush = () => {
    clearTimeout(this.timer);
    if (!__DEV__ || this.writing || !this.pending) return;
    void this.write();
  };

  private async write() {
    this.writing = true;
    this.pending = false;
    const { point } = this.snapshot;
    const timer = setTimeout(() => this.publish('slow'), timeoutMs);
    try {
      if (point) await this.storage.setItem(key, encodeCheckpoint(point));
      else await this.storage.removeItem(key);
      if (!this.pending) this.publish('ready');
    } catch {
      if (!this.pending) this.publish(point ? 'saveError' : 'clearError');
    } finally {
      clearTimeout(timer);
      this.writing = false;
      if (this.pending) {
        this.publish(this.snapshot.point ? 'saving' : 'clearing');
        this.flush();
      }
    }
  }
}
