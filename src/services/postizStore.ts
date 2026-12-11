import type { ViralClip } from '../types';

export const POSTIZ_STORAGE_KEY = 'cliper_postiz_settings';

export interface PostizSettings {
  apiKey: string;
  baseUrl: string;
  integrationId: string;
  integrationName: string;
  provider: string;
  showAllChannels: boolean;
  autoPost: boolean;
  intervalHours: number;
  privacyLevel: string;
  allowComment: boolean;
  allowDuet: boolean;
  allowStitch: boolean;
}

export interface PostizDraft {
  downloadUrl: string;
  title: string;
  caption: string;
}

export const DEFAULT_POSTIZ_SETTINGS: PostizSettings = {
  apiKey: '',
  baseUrl: '',
  integrationId: '',
  integrationName: '',
  provider: 'tiktok',
  showAllChannels: false,
  autoPost: false,
  intervalHours: 1,
  privacyLevel: 'PUBLIC_TO_EVERYONE',
  allowComment: true,
  allowDuet: false,
  allowStitch: false,
};

export function loadPostizSettings(): PostizSettings {
  try {
    const raw = localStorage.getItem(POSTIZ_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_POSTIZ_SETTINGS };
    const parsed = JSON.parse(raw) as Partial<PostizSettings>;
    return { ...DEFAULT_POSTIZ_SETTINGS, ...parsed, apiKey: String(parsed.apiKey || '') };
  } catch {
    return { ...DEFAULT_POSTIZ_SETTINGS };
  }
}

export function savePostizSettings(next: PostizSettings) {
  localStorage.setItem(POSTIZ_STORAGE_KEY, JSON.stringify(next));
}

export function captionForClip(clip: ViralClip | undefined, fallbackTitle: string): string {
  const title = (clip?.title_suggestion || clip?.title || fallbackTitle || '').trim();
  const caption = (clip?.caption_suggestion || '').trim();
  const tags = (clip?.hashtag_suggestion || '').trim();
  return [caption || title, tags].filter(Boolean).join('\n\n');
}

export function localDateTimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** datetime-local value -> ISO 8601 with the browser's timezone offset. */
export function localInputToIso(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    throw new Error('Waktu jadwal tidak valid.');
  }
  const pad = (n: number) => String(Math.abs(Math.trunc(n))).padStart(2, '0');
  const offset = -date.getTimezoneOffset();
  const sign = offset >= 0 ? '+' : '-';
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}` +
    `${sign}${pad(Math.floor(Math.abs(offset) / 60))}:${pad(Math.abs(offset) % 60)}`
  );
}
