import React, { useRef, useState } from 'react';
import { useLanguage } from '../../locales';

interface QueueItem {
  id: string;
  url: string;
  status: 'waiting' | 'running' | 'done' | 'cancelled' | 'error';
  progress: number;
  detail: string;
}

interface LinkQueueProps {
  apiProvider: 'gemini' | 'openrouter' | 'openai_compatible';
  apiKey: string;
  selectedModel: string;
  openRouterKey: string;
  openRouterModel: string;
  customBaseUrl: string;
  customApiKey: string;
  customModel: string;
  durationPref: string;
  transcriptLanguage: string;
  disabled?: boolean;
}

function splitLinks(raw: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of raw.split(/\s+/)) {
    const url = part.trim();
    if (!/^https?:\/\//i.test(url)) continue;
    if (seen.has(url)) continue;
    seen.add(url);
    out.push(url);
  }
  return out.slice(0, 20);
}

export const LinkQueue: React.FC<LinkQueueProps> = (props) => {
  const { t } = useLanguage();
  const [text, setText] = useState('');
  const [items, setItems] = useState<QueueItem[]>([]);
  const [running, setRunning] = useState(false);
  const stopId = useRef<string>('');
  const abortRef = useRef<AbortController | null>(null);

  const patch = (id: string, next: Partial<QueueItem>) => {
    setItems((prev) => prev.map((item) => (item.id === id ? { ...item, ...next } : item)));
  };

  const analyzeOne = async (item: QueueItem) => {
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    patch(item.id, { status: 'running', progress: 5, detail: t.studio.polishQueueRunning });
    const response = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: ctrl.signal,
      body: JSON.stringify({
        url: item.url,
        duration: props.durationPref,
        api_key: props.apiProvider === 'gemini' ? (props.apiKey.trim() || undefined) : undefined,
        model: props.apiProvider === 'gemini' ? props.selectedModel : undefined,
        api_provider: props.apiProvider,
        openrouter_key: props.apiProvider === 'openrouter' ? (props.openRouterKey.trim() || undefined) : undefined,
        openrouter_model: props.apiProvider === 'openrouter' ? props.openRouterModel : undefined,
        custom_base_url: props.apiProvider === 'openai_compatible' ? props.customBaseUrl.trim() : undefined,
        custom_api_key: props.apiProvider === 'openai_compatible' ? (props.customApiKey.trim() || undefined) : undefined,
        custom_model: props.apiProvider === 'openai_compatible' ? props.customModel.trim() : undefined,
        transcript_language: props.transcriptLanguage,
        target_clip_count: 'auto',
      }),
    });
    if (!response.ok || !response.body) {
      throw new Error(`HTTP ${response.status}`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let result: any = null;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop() || '';
      for (const part of parts) {
        for (const line of part.split('\n')) {
          if (!line.startsWith('data: ')) continue;
          let event: any;
          try { event = JSON.parse(line.slice(6)); } catch { continue; }
          if (event.error) throw new Error(event.error);
          if (event.overall_progress !== undefined) {
            patch(item.id, { progress: Number(event.overall_progress) || 0, detail: event.message || event.stage || '' });
          }
          if (event.done && event.result) result = event.result;
        }
      }
    }
    if (!result?.video_id) throw new Error('no result');
    const cacheKey = `cheat_clip_cache_${result.video_id}_${props.durationPref}_queue_v2`;
    const tsKey = cacheKey.replace('cheat_clip_cache_', 'cheat_clip_ts_');
    localStorage.setItem(cacheKey, JSON.stringify(result));
    localStorage.setItem(tsKey, new Date().toISOString());
    window.dispatchEvent(new Event('cliper-projects-changed'));
    patch(item.id, { status: 'done', progress: 100, detail: t.studio.polishQueueDone });
  };

  const start = async () => {
    const links = splitLinks(text);
    if (!links.length || running) return;
    const queue = links.map((url, index) => ({
      id: `${Date.now()}-${index}`,
      url,
      status: 'waiting' as const,
      progress: 0,
      detail: t.studio.polishQueueWaiting,
    }));
    setItems(queue);
    setRunning(true);
    for (const item of queue) {
      if (stopId.current === item.id) {
        patch(item.id, { status: 'cancelled', detail: t.studio.polishQueueCancelled });
        stopId.current = '';
        continue;
      }
      try {
        await analyzeOne(item);
      } catch (err: any) {
        if (err?.name === 'AbortError' || stopId.current === item.id) {
          patch(item.id, { status: 'cancelled', detail: t.studio.polishQueueCancelled });
          stopId.current = '';
        } else {
          patch(item.id, { status: 'error', detail: err?.message || t.studio.polishQueueFailed });
        }
      }
    }
    abortRef.current = null;
    setRunning(false);
  };

  const cancel = (id: string) => {
    stopId.current = id;
    const current = items.find((item) => item.status === 'running');
    if (current?.id === id) abortRef.current?.abort();
    else patch(id, { status: 'cancelled', detail: t.studio.polishQueueCancelled });
  };

  return (
    <div className="studio-extra-block polish-panel">
      <div className="group-header">
        <span className="group-title">{t.studio.polishQueueTitle}</span>
      </div>
      <p className="studio-extra-note">{t.studio.polishQueueHint}</p>
      <textarea
        className="form-input"
        rows={4}
        value={text}
        disabled={running || props.disabled}
        placeholder={'https://www.youtube.com/watch?v=...\nhttps://www.twitch.tv/videos/...'}
        onChange={(e) => setText(e.target.value)}
      />
      <button type="button" className="pill-btn" disabled={running || props.disabled} onClick={start}>{t.studio.polishQueueStart}</button>
      <ul className="queue-list">
        {items.map((item) => (
          <li key={item.id}>
            <span className="queue-url">{item.url}</span>
            <span>{item.status === 'running' ? `${item.progress}%` : item.detail}</span>
            {(item.status === 'waiting' || item.status === 'running') && (
              <button type="button" className="pill-btn" onClick={() => cancel(item.id)}>{t.studio.polishQueueStop}</button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
};
