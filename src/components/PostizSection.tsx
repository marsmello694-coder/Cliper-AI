import React, { useEffect, useState } from 'react';
import type { BatchRenderProgress, ViralClip } from '../types';
import { useLanguage } from '../locales';
import {
  captionForClip,
  loadPostizSettings,
  localDateTimeValue,
  localInputToIso,
  savePostizSettings,
  type PostizDraft,
  type PostizSettings,
} from '../services/postizStore';

interface Channel {
  id: string;
  name: string;
  identifier: string;
  picture?: string;
  profile?: string;
}

const OPEN_EVENT = 'cliper-postiz-open';

export function openPostizDialog(drafts: PostizDraft[]) {
  window.dispatchEvent(new CustomEvent(OPEN_EVENT, { detail: drafts }));
}

async function readError(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return String(body.detail || body.message || `HTTP ${response.status}`);
  } catch {
    return `HTTP ${response.status}`;
  }
}

export const PostizSettingsCard: React.FC<{
  batchProgress?: BatchRenderProgress | null;
  selectedClips: ViralClip[];
}> = ({ batchProgress, selectedClips }) => {
  const { t } = useLanguage();
  const [settings, setSettings] = useState<PostizSettings>(() => loadPostizSettings());
  const [channels, setChannels] = useState<Channel[]>([]);
  const [testing, setTesting] = useState(false);
  const [statusText, setStatusText] = useState('');
  const [statusKind, setStatusKind] = useState<'info' | 'ok' | 'error'>('info');
  const [drafts, setDrafts] = useState<PostizDraft[] | null>(null);
  const [autoNote, setAutoNote] = useState('');

  const update = (patch: Partial<PostizSettings>) => {
    setSettings((prev) => {
      const next = { ...prev, ...patch };
      savePostizSettings(next);
      return next;
    });
  };

  useEffect(() => {
    const onOpen = (event: Event) => {
      const detail = (event as CustomEvent<PostizDraft[]>).detail;
      if (Array.isArray(detail) && detail.length) setDrafts(detail);
    };
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_EVENT, onOpen);
  }, []);

  useEffect(() => {
    if (!settings.autoPost || !batchProgress || batchProgress.overall_status !== 'completed') return;
    const marker = `auto:${batchProgress.batch_id}`;
    if (sessionStorage.getItem(marker) === '1') return;
    if (!settings.apiKey.trim() || !settings.integrationId) return;
    const ready = batchProgress.clips.filter((clip) => clip.status === 'completed' && clip.download_url);
    if (!ready.length) return;
    sessionStorage.setItem(marker, '1');
    const items = ready.map((clip) => ({
      downloadUrl: clip.download_url || '',
      title: clip.title,
      caption: captionForClip(selectedClips[clip.clip_index], clip.title),
    }));
    const start = new Date();
    void (async () => {
      setAutoNote(t.studio.postizAutoRunning);
      for (let i = 0; i < items.length; i += 1) {
        const when = new Date(start.getTime() + i * settings.intervalHours * 3600 * 1000);
        const scheduled = settings.intervalHours > 0 || i > 0;
        try {
          await publishOne(settings, items[i], scheduled ? 'schedule' : 'now', scheduled ? localInputToIso(localDateTimeValue(when)) : null);
        } catch (err) {
          setAutoNote(err instanceof Error ? err.message : t.studio.postizFailed);
          return;
        }
      }
      setAutoNote(t.studio.postizAutoDone(items.length));
    })();
  }, [batchProgress, selectedClips, settings, t]);

  const testConnection = async (showAll = settings.showAllChannels) => {
    if (!settings.apiKey.trim()) {
      setStatusKind('error');
      setStatusText(t.studio.postizKeyMissing);
      return;
    }
    setTesting(true);
    setStatusKind('info');
    setStatusText(t.studio.postizTesting);
    try {
      const response = await fetch('/api/postiz/channels', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          api_key: settings.apiKey.trim(),
          base_url: settings.baseUrl.trim(),
          tiktok_only: !showAll,
        }),
      });
      if (!response.ok) throw new Error(await readError(response));
      const data = await response.json();
      const list: Channel[] = Array.isArray(data.channels) ? data.channels : [];
      setChannels(list);
      if (!list.length) {
        setStatusKind('error');
        setStatusText(data.message || t.studio.postizNoTikTok);
        update({ integrationId: '', integrationName: '', provider: 'tiktok' });
      } else {
        const current = list.find((item) => item.id === settings.integrationId) || list[0];
        update({
          integrationId: current.id,
          integrationName: current.name,
          provider: current.identifier || 'tiktok',
          showAllChannels: showAll,
        });
        setStatusKind('ok');
        setStatusText(t.studio.postizConnected(list.length));
      }
    } catch (err) {
      setStatusKind('error');
      setStatusText(err instanceof Error ? err.message : t.studio.postizFailed);
    } finally {
      setTesting(false);
    }
  };

  return (
    <>
      <div className="studio-card-group group-postiz">
        <div className="group-header">
          <span className="group-title">{t.studio.postizTitle}</span>
        </div>
        <p style={{ margin: '0 0 0.7rem 0', fontSize: '0.75rem', color: 'var(--text-muted)', lineHeight: 1.45 }}>
          {t.studio.postizHint}
        </p>
        <label style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '0.55rem' }}>
          {t.studio.postizKeyLabel}
          <input
            type="password"
            autoComplete="off"
            className="studio-select"
            value={settings.apiKey}
            placeholder={t.studio.postizKeyPlaceholder}
            onChange={(event) => update({ apiKey: event.target.value })}
            style={{ width: '100%', marginTop: '0.25rem' }}
          />
        </label>
        <label style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '0.55rem' }}>
          {t.studio.postizBaseUrlLabel}
          <input
            type="url"
            className="studio-select"
            value={settings.baseUrl}
            placeholder="https://api.postiz.com/public/v1"
            onChange={(event) => update({ baseUrl: event.target.value })}
            style={{ width: '100%', marginTop: '0.25rem' }}
          />
        </label>
        <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', marginBottom: '0.55rem' }}>
          <button type="button" className="pill-btn" disabled={testing} onClick={() => testConnection()}>
            {testing ? t.studio.postizTesting : t.studio.postizTest}
          </button>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
            <input
              type="checkbox"
              checked={settings.showAllChannels}
              onChange={(event) => {
                update({ showAllChannels: event.target.checked });
                if (settings.apiKey.trim()) void testConnection(event.target.checked);
              }}
            />
            {t.studio.postizShowAll}
          </label>
        </div>
        {channels.length > 0 && (
          <label style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: '0.55rem' }}>
            {t.studio.postizChannelLabel}
            <select
              className="studio-select"
              value={settings.integrationId}
              onChange={(event) => {
                const chosen = channels.find((item) => item.id === event.target.value);
                update({
                  integrationId: event.target.value,
                  integrationName: chosen?.name || '',
                  provider: chosen?.identifier || 'tiktok',
                });
              }}
              style={{ width: '100%', marginTop: '0.25rem' }}
            >
              {channels.map((channel) => (
                <option key={channel.id} value={channel.id}>
                  {channel.name} ({channel.identifier}{channel.profile ? ` · ${channel.profile}` : ''})
                </option>
              ))}
            </select>
          </label>
        )}
        <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: '0.45rem' }}>
          <input
            type="checkbox"
            checked={settings.autoPost}
            onChange={(event) => update({ autoPost: event.target.checked })}
          />
          {t.studio.postizAuto}
        </label>
        <label style={{ display: 'block', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
          {t.studio.postizInterval}: {settings.intervalHours}
          <input
            type="range"
            min={0}
            max={24}
            step={1}
            value={settings.intervalHours}
            onChange={(event) => update({ intervalHours: Number(event.target.value) })}
            style={{ width: '100%' }}
          />
        </label>
        {statusText && (
          <p style={{ margin: '0.55rem 0 0', fontSize: '0.75rem', color: statusKind === 'error' ? '#f87171' : statusKind === 'ok' ? '#34d399' : 'var(--text-muted)' }}>
            {statusText}
          </p>
        )}
        {autoNote && (
          <p style={{ margin: '0.35rem 0 0', fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{autoNote}</p>
        )}
      </div>
      {drafts && (
        <PostizPublishDialog
          drafts={drafts}
          settings={settings}
          onChangeSettings={update}
          onClose={() => setDrafts(null)}
        />
      )}
    </>
  );
};

async function publishOne(
  settings: PostizSettings,
  draft: PostizDraft,
  publishType: 'now' | 'schedule',
  scheduleAt: string | null,
) {
  const response = await fetch('/api/postiz/publish', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      api_key: settings.apiKey.trim(),
      base_url: settings.baseUrl.trim(),
      integration_id: settings.integrationId,
      provider: settings.provider || 'tiktok',
      download_url: draft.downloadUrl,
      caption: draft.caption,
      title: draft.title,
      publish_type: publishType,
      schedule_at: scheduleAt,
      privacy_level: settings.privacyLevel,
      duet: settings.allowDuet,
      stitch: settings.allowStitch,
      comment: settings.allowComment,
    }),
  });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

const PostizPublishDialog: React.FC<{
  drafts: PostizDraft[];
  settings: PostizSettings;
  onChangeSettings: (patch: Partial<PostizSettings>) => void;
  onClose: () => void;
}> = ({ drafts, settings, onChangeSettings, onClose }) => {
  const { t } = useLanguage();
  const batch = drafts.length > 1;
  const [caption, setCaption] = useState(drafts[0]?.caption || '');
  const [captions, setCaptions] = useState(drafts.map((item) => item.caption));
  const [mode, setMode] = useState<'now' | 'schedule'>(batch ? 'schedule' : 'now');
  const [when, setWhen] = useState(() => localDateTimeValue(new Date(Date.now() + 10 * 60 * 1000)));
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const isTikTok = (settings.provider || 'tiktok') === 'tiktok';

  const send = async () => {
    if (!settings.apiKey.trim() || !settings.integrationId) {
      setError(t.studio.postizNeedChannel);
      return;
    }
    setBusy(true);
    setError('');
    setDone(false);
    try {
      const items = drafts.map((draft, index) => ({
        ...draft,
        caption: batch ? captions[index] : caption,
      }));
      const start = mode === 'schedule' ? new Date(when) : new Date();
      if (mode === 'schedule' && Number.isNaN(start.getTime())) {
        throw new Error(t.studio.postizBadTime);
      }
      for (let i = 0; i < items.length; i += 1) {
        setProgress(t.studio.postizProgress(i + 1, items.length));
        const slot = new Date(start.getTime() + i * settings.intervalHours * 3600 * 1000);
        const scheduled = mode === 'schedule' || (batch && i > 0 && settings.intervalHours > 0);
        await publishOne(
          settings,
          items[i],
          scheduled ? 'schedule' : 'now',
          scheduled ? localInputToIso(localDateTimeValue(slot)) : null,
        );
      }
      setDone(true);
      setProgress(t.studio.postizSuccess);
    } catch (err) {
      setError(err instanceof Error ? err.message : t.studio.postizFailed);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t.studio.postizSend}
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.62)',
        zIndex: 80,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1rem',
      }}
      onClick={onClose}
    >
      <div
        onClick={(event) => event.stopPropagation()}
        style={{
          width: 'min(520px, 100%)',
          maxHeight: '90vh',
          overflow: 'auto',
          background: '#12141c',
          border: '1px solid rgba(255,255,255,0.12)',
          borderRadius: '12px',
          padding: '1rem',
          color: '#f4f4f5',
        }}
      >
        <h3 style={{ margin: '0 0 0.35rem', fontSize: '1rem' }}>{batch ? t.studio.postizSendAll : t.studio.postizSend}</h3>
        <p style={{ margin: '0 0 0.7rem', fontSize: '0.75rem', color: '#a1a1aa' }}>
          {settings.integrationName ? `${settings.integrationName} · ${settings.provider}` : t.studio.postizNeedChannel}
        </p>
        {batch ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem', marginBottom: '0.6rem' }}>
            {drafts.map((draft, index) => (
              <label key={draft.downloadUrl + index} style={{ fontSize: '0.75rem' }}>
                {draft.title}
                <textarea
                  value={captions[index]}
                  onChange={(event) => setCaptions((prev) => prev.map((item, i) => (i === index ? event.target.value : item)))}
                  rows={3}
                  style={{ width: '100%', marginTop: '0.2rem' }}
                />
              </label>
            ))}
          </div>
        ) : (
          <label style={{ display: 'block', fontSize: '0.75rem', marginBottom: '0.6rem' }}>
            {t.studio.postizCaption}
            <textarea value={caption} onChange={(event) => setCaption(event.target.value)} rows={5} style={{ width: '100%', marginTop: '0.2rem' }} />
          </label>
        )}
        <div style={{ display: 'flex', gap: '0.4rem', marginBottom: '0.6rem' }}>
          <button type="button" className={`pill-btn ${mode === 'now' ? 'active' : ''}`} onClick={() => setMode('now')}>
            {t.studio.postizNow}
          </button>
          <button type="button" className={`pill-btn ${mode === 'schedule' ? 'active' : ''}`} onClick={() => setMode('schedule')}>
            {t.studio.postizSchedule}
          </button>
        </div>
        {mode === 'schedule' && (
          <label style={{ display: 'block', fontSize: '0.75rem', marginBottom: '0.6rem' }}>
            {t.studio.postizWhen}
            <input type="datetime-local" value={when} onChange={(event) => setWhen(event.target.value)} style={{ display: 'block', marginTop: '0.25rem' }} />
          </label>
        )}
        {batch && (
          <p style={{ fontSize: '0.72rem', color: '#a1a1aa' }}>
            {t.studio.postizInterval}: {settings.intervalHours} {t.studio.postizHours}
          </p>
        )}
        {isTikTok && (
          <>
            <label style={{ display: 'block', fontSize: '0.75rem', marginBottom: '0.45rem' }}>
              {t.studio.postizPrivacy}
              <select
                value={settings.privacyLevel}
                onChange={(event) => onChangeSettings({ privacyLevel: event.target.value })}
                style={{ display: 'block', marginTop: '0.25rem', width: '100%' }}
              >
                <option value="PUBLIC_TO_EVERYONE">{t.studio.postizPrivacyPublic}</option>
                <option value="FOLLOWER_OF_CREATOR">{t.studio.postizPrivacyFollowers}</option>
                <option value="MUTUAL_FOLLOW_FRIENDS">{t.studio.postizPrivacyFriends}</option>
                <option value="SELF_ONLY">{t.studio.postizPrivacySelf}</option>
              </select>
            </label>
            <p style={{ fontSize: '0.7rem', color: '#a1a1aa', marginTop: 0 }}>{t.studio.postizPrivacyHint}</p>
            <label style={{ display: 'flex', gap: '0.35rem', fontSize: '0.75rem', marginBottom: '0.3rem' }}>
              <input type="checkbox" checked={settings.allowComment} onChange={(event) => onChangeSettings({ allowComment: event.target.checked })} />
              {t.studio.postizComment}
            </label>
            <label style={{ display: 'flex', gap: '0.35rem', fontSize: '0.75rem', marginBottom: '0.3rem' }}>
              <input type="checkbox" checked={settings.allowDuet} onChange={(event) => onChangeSettings({ allowDuet: event.target.checked })} />
              {t.studio.postizDuet}
            </label>
            <label style={{ display: 'flex', gap: '0.35rem', fontSize: '0.75rem', marginBottom: '0.6rem' }}>
              <input type="checkbox" checked={settings.allowStitch} onChange={(event) => onChangeSettings({ allowStitch: event.target.checked })} />
              {t.studio.postizStitch}
            </label>
          </>
        )}
        {progress && <p style={{ fontSize: '0.78rem', color: done ? '#34d399' : '#e4e4e7' }}>{progress}</p>}
        {error && <p style={{ fontSize: '0.78rem', color: '#f87171' }}>{error}</p>}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.45rem' }}>
          <button type="button" className="pill-btn" onClick={onClose} disabled={busy}>{t.studio.postizClose}</button>
          <button type="button" className="pill-btn active" onClick={send} disabled={busy || done}>
            {busy ? t.studio.postizSending : t.studio.postizSendBtn}
          </button>
        </div>
      </div>
    </div>
  );
};
