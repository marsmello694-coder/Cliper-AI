/** Preview-side copy of backend/video/polish.py. Switches default off. */

export interface TimeRange {
  start: number;
  end: number;
}

export interface SpokenWord {
  text: string;
  start: number;
  end: number;
}

const FILLERS = new Set(['eee', 'ee', 'emm', 'em', 'anu', 'uh', 'um', 'uhm', 'ehm', 'hmm', 'err', 'ah', 'eh']);
const STOP = new Set([
  'the', 'a', 'an', 'and', 'or', 'but', 'to', 'of', 'in', 'on', 'for', 'with', 'at', 'from', 'by',
  'is', 'are', 'was', 'were', 'be', 'it', 'this', 'that', 'i', 'you', 'we', 'they', 'he', 'she',
  'my', 'your', 'our', 'not', 'so', 'if', 'as', 'do', 'yang', 'dan', 'di', 'ke', 'dari', 'ini',
  'itu', 'aku', 'saya', 'kamu', 'kita', 'ada', 'ya', 'nggak', 'tidak', 'untuk', 'dengan', 'atau',
  'juga', 'sudah', 'akan', 'kalau', 'karena', 'pada', 'dalam', 'bisa', 'aja', 'sih', 'dong', 'lah', 'kan',
]);

export const EMOJI_MAP: Record<string, string> = {
  money: '💰', uang: '💰', duit: '💰', cash: '💰', rich: '💰',
  love: '❤️', cinta: '❤️', sayang: '❤️',
  fire: '🔥', panas: '🔥', viral: '🔥', gila: '🔥',
  win: '🏆', winner: '🏆', juara: '🏆', menang: '🏆',
  laugh: '😂', lucu: '😂', ketawa: '😂', haha: '😂', lol: '😂', lul: '😂',
  sad: '😢', sedih: '😢', nangis: '😢',
  wow: '😮', kaget: '😮', shock: '😮', anjir: '😮', astaga: '😮', pog: '😮',
  secret: '🤫', rahasia: '🤫',
  idea: '💡', ide: '💡', tips: '💡', tip: '💡',
  fast: '⚡', cepat: '⚡',
  time: '⏰', waktu: '⏰',
  danger: '⚠️', bahaya: '⚠️',
  stop: '🛑', jangan: '🛑',
  yes: '✅', benar: '✅',
  no: '❌', salah: '❌',
  food: '🍜', makan: '🍜',
  game: '🎮', gaming: '🎮',
  music: '🎵', lagu: '🎵',
  video: '🎬', film: '🎬', clip: '🎬',
  phone: '📱', hp: '📱',
  star: '⭐',
  rocket: '🚀', naik: '📈',
  brain: '🧠', pintar: '🧠',
  question: '❓', kenapa: '❓',
  king: '👑', raja: '👑',
  please: '🙏', tolong: '🙏',
  world: '🌍', dunia: '🌍',
  home: '🏠', rumah: '🏠',
  car: '🚗', mobil: '🚗',
  dead: '💀', mati: '💀',
  cool: '😎', keren: '😎',
  angry: '😡', marah: '😡',
  hundred: '💯', perfect: '💯',
};

export interface PolishState {
  removeSilence: boolean;
  removeFillers: boolean;
  keywordHighlight: boolean;
  keywordColor: string;
  keywordScale: number;
  highlightWords: string[];
  emojiCaptions: boolean;
  emojiOverrides: Record<string, string>;
  zoomPunch: boolean;
  zoomIntensity: number;
  progressBar: boolean;
  progressPosition: 'bottom' | 'top';
  progressColor: string;
  progressThickness: number;
  voiceDenoise: boolean;
  voiceLoudnorm: boolean;
  brollEnabled: boolean;
  brollSource: 'uploads' | 'openverse' | 'pexels';
  pexelsKey: string;
  brollAssets: { path: string; name: string; url?: string }[];
  dubEnabled: boolean;
  dubLanguage: string;
  dubMix: 'duck' | 'replace';
}

export const DEFAULT_POLISH: PolishState = {
  removeSilence: false,
  removeFillers: false,
  keywordHighlight: false,
  keywordColor: '#FF2E2E',
  keywordScale: 124,
  highlightWords: [],
  emojiCaptions: false,
  emojiOverrides: {},
  zoomPunch: false,
  zoomIntensity: 2,
  progressBar: false,
  progressPosition: 'bottom',
  progressColor: '#FFE600',
  progressThickness: 10,
  voiceDenoise: false,
  voiceLoudnorm: false,
  brollEnabled: false,
  brollSource: 'uploads',
  pexelsKey: '',
  brollAssets: [],
  dubEnabled: false,
  dubLanguage: 'en',
  dubMix: 'duck',
};

export function polishChangesOutput(polish: PolishState, struckCount: number): boolean {
  return Boolean(
    polish.removeSilence || polish.removeFillers || struckCount || polish.keywordHighlight ||
    polish.emojiCaptions || polish.zoomPunch || polish.progressBar || polish.voiceDenoise ||
    polish.voiceLoudnorm || polish.brollEnabled || polish.dubEnabled,
  );
}

function token(word: string): string {
  return (word || '').toLowerCase().replace(/[^a-z0-9']/g, '').replace(/^'+|'+$/g, '');
}

function mergeRanges(ranges: TimeRange[], duration: number): TimeRange[] {
  const clipped = ranges
    .map((r) => ({ start: Math.max(0, Math.min(duration, r.start)), end: Math.max(0, Math.min(duration, r.end)) }))
    .filter((r) => r.end - r.start >= 0.04)
    .sort((a, b) => a.start - b.start);
  const merged: TimeRange[] = [];
  for (const range of clipped) {
    const last = merged[merged.length - 1];
    if (last && range.start <= last.end + 0.02) last.end = Math.max(last.end, range.end);
    else merged.push({ ...range });
  }
  return merged;
}

export function keepSegments(removals: TimeRange[], duration: number): TimeRange[] {
  if (duration <= 0) return [];
  if (!removals.length) return [{ start: 0, end: duration }];
  const keeps: TimeRange[] = [];
  let cursor = 0;
  for (const range of removals) {
    if (range.start > cursor + 0.02) keeps.push({ start: cursor, end: range.start });
    cursor = Math.max(cursor, range.end);
  }
  if (cursor < duration - 0.02) keeps.push({ start: cursor, end: duration });
  return keeps.filter((r) => r.end - r.start >= 0.04);
}

export function planRemovals(
  words: SpokenWord[],
  duration: number,
  options: { removeSilence?: boolean; removeFillers?: boolean; struck?: TimeRange[] },
): TimeRange[] {
  if (!options.removeSilence && !options.removeFillers && !(options.struck || []).length) return [];
  const ranges: TimeRange[] = [];
  const gap = 0.45;
  const pad = 0.06;
  const ordered = [...words].sort((a, b) => a.start - b.start);
  if (options.removeSilence && ordered.length) {
    if (ordered[0].start > gap) ranges.push({ start: 0, end: Math.max(0, ordered[0].start - pad) });
    for (let i = 0; i < ordered.length - 1; i += 1) {
      const hole = ordered[i + 1].start - ordered[i].end;
      if (hole > gap) ranges.push({ start: ordered[i].end + pad, end: ordered[i + 1].start - pad });
    }
    const last = ordered[ordered.length - 1].end;
    if (duration - last > gap) ranges.push({ start: Math.min(duration, last + pad), end: duration });
  }
  if (options.removeFillers) {
    for (let i = 0; i < ordered.length; i += 1) {
      const cur = token(ordered[i].text);
      const nxt = ordered[i + 1] ? token(ordered[i + 1].text) : '';
      if (cur === 'you' && nxt === 'know') {
        ranges.push({ start: ordered[i].start, end: ordered[i + 1].end });
        i += 1;
        continue;
      }
      if (FILLERS.has(cur)) ranges.push({ start: ordered[i].start, end: Math.max(ordered[i].end, ordered[i].start + 0.08) });
    }
  }
  ranges.push(...(options.struck || []));
  const merged = mergeRanges(ranges, duration);
  const kept = keepSegments(merged, duration).reduce((sum, r) => sum + (r.end - r.start), 0);
  if (kept < 0.45) return [];
  return merged;
}

export function compactTime(t: number, keeps: TimeRange[]): number {
  let acc = 0;
  for (const range of keeps) {
    if (t <= range.start) return acc;
    if (t <= range.end) return acc + (t - range.start);
    acc += range.end - range.start;
  }
  return acc;
}

export function pickKeywordIndex(words: string[], preferred: string[] = []): number {
  const tokens = words.map(token);
  if (!tokens.length) return -1;
  const wanted = new Set(preferred.map(token).filter(Boolean));
  for (let i = 0; i < tokens.length; i += 1) {
    if (tokens[i] && wanted.has(tokens[i]) && !FILLERS.has(tokens[i])) return i;
  }
  let best = -1;
  let score = 0;
  tokens.forEach((tok, i) => {
    if (!tok || STOP.has(tok) || FILLERS.has(tok)) return;
    if (tok.length > score) {
      best = i;
      score = tok.length;
    }
  });
  if (best >= 0) return best;
  let longest = 0;
  tokens.forEach((tok, i) => {
    if (tok.length > (tokens[longest] || '').length) longest = i;
  });
  return tokens[longest] ? longest : -1;
}

export function emojiFor(word: string, overrides: Record<string, string> = {}): string {
  const tok = token(word);
  if (!tok) return '';
  for (const [key, value] of Object.entries(overrides)) {
    if (token(key) === tok && value) return value;
  }
  return EMOJI_MAP[tok] || '';
}

export function zoomScale(intensity: number): number {
  const level = Math.max(1, Math.min(3, Math.round(intensity || 2)));
  return ({ 1: 1.08, 2: 1.16, 3: 1.28 } as Record<number, number>)[level];
}

export function punchWindows(words: SpokenWord[], duration: number, preferred: string[] = []): TimeRange[] {
  if (!words.length || duration <= 0.4) return [];
  const lines: SpokenWord[][] = [];
  let bucket: SpokenWord[] = [];
  const ordered = [...words].sort((a, b) => a.start - b.start);
  for (const word of ordered) {
    if (bucket.length && word.start - bucket[bucket.length - 1].end >= 0.38) {
      lines.push(bucket);
      bucket = [];
    }
    bucket.push(word);
    if (bucket.length >= 3) {
      lines.push(bucket);
      bucket = [];
    }
  }
  if (bucket.length) lines.push(bucket);
  const hits: number[] = [];
  for (const line of lines) {
    const idx = pickKeywordIndex(line.map((w) => w.text), preferred);
    if (idx >= 0) hits.push(line[idx].start);
  }
  const chosen: TimeRange[] = [];
  let last = -10;
  for (const t of hits) {
    if (t - last < 1.1) continue;
    const end = Math.min(duration, t + 0.42);
    if (end - t >= 0.2) chosen.push({ start: t, end });
    last = t;
    if (chosen.length >= 6) break;
  }
  return chosen;
}

export function groupSentences(words: SpokenWord[]): SpokenWord[][] {
  const groups: SpokenWord[][] = [];
  let bucket: SpokenWord[] = [];
  for (const word of words) {
    if (bucket.length) {
      const pause = word.start - bucket[bucket.length - 1].end;
      const ended = /[.!?]$/.test(bucket[bucket.length - 1].text);
      if (pause >= 0.55 || ended || bucket.length >= 14) {
        groups.push(bucket);
        bucket = [];
      }
    }
    bucket.push(word);
  }
  if (bucket.length) groups.push(bucket);
  return groups;
}
