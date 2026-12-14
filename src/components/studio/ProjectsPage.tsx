import React, { useEffect, useMemo, useState } from 'react';
import { useLanguage } from '../../locales';
import type { AnalyzeResponse } from '../../types';

interface ProjectCard {
  key: string;
  videoId: string;
  title: string;
  thumbnail: string;
  analyzedAt: string;
  scores: number[];
  clipCount: number;
}

function readProjects(): ProjectCard[] {
  const cards: ProjectCard[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (!key || !key.startsWith('cheat_clip_cache_')) continue;
    try {
      const data = JSON.parse(localStorage.getItem(key) || '') as AnalyzeResponse;
      if (!data?.video_id) continue;
      const scores = (data.clips || [])
        .map((clip) => Number(clip.virality_score) || 0)
        .filter((score) => score > 0);
      const youtubeThumb = /^[a-zA-Z0-9_-]{6,}$/.test(data.video_id)
        ? `https://i.ytimg.com/vi/${data.video_id}/hqdefault.jpg`
        : '';
      cards.push({
        key,
        videoId: data.video_id,
        title: data.title || data.video_id,
        thumbnail: youtubeThumb,
        analyzedAt: localStorage.getItem(key.replace('cheat_clip_cache_', 'cheat_clip_ts_')) || '',
        scores,
        clipCount: (data.clips || []).length,
      });
    } catch {
      // Skip a broken cache entry.
    }
  }
  cards.sort((a, b) => (b.analyzedAt || '').localeCompare(a.analyzedAt || ''));
  const seen = new Set<string>();
  return cards.filter((card) => {
    if (seen.has(card.videoId)) return false;
    seen.add(card.videoId);
    return true;
  });
}

interface StorageInfo {
  total_label?: string;
  cleanable_label?: string;
  export_label?: string;
}

export const ProjectsPage: React.FC<{
  onClose: () => void;
  onOpenVideo?: (videoId: string) => void;
}> = ({ onClose, onOpenVideo }) => {
  const { t } = useLanguage();
  const [projects, setProjects] = useState<ProjectCard[]>(() => readProjects());
  const [storage, setStorage] = useState<StorageInfo>({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');

  const refreshStorage = () => {
    fetch('/api/studio-storage')
      .then((res) => (res.ok ? res.json() : {}))
      .then((data) => setStorage(data || {}))
      .catch(() => setStorage({}));
  };

  useEffect(() => {
    refreshStorage();
    const refresh = () => setProjects(readProjects());
    window.addEventListener('cliper-projects-changed', refresh);
    return () => window.removeEventListener('cliper-projects-changed', refresh);
  }, []);

  const scoreLine = useMemo(
    () => projects.reduce((sum, project) => sum + project.clipCount, 0),
    [projects],
  );

  const cleanup = async () => {
    if (!window.confirm(`${t.studio.projectsCleanup}?`)) return;
    setBusy(true);
    setNote('');
    try {
      const res = await fetch('/api/clear-temp', { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Gagal membersihkan');
      setNote(data.message || 'File kerja sudah dibersihkan.');
      refreshStorage();
    } catch (err) {
      setNote(err instanceof Error ? err.message : 'Gagal membersihkan');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="projects-page" translate="no">
      <div className="projects-page-head">
        <div>
          <h2>{t.studio.projectsTitle}</h2>
          <p>{t.studio.projectsBlurb}</p>
        </div>
        <button type="button" className="pill-btn" onClick={onClose}>{t.studio.projectsClose}</button>
      </div>
      <div className="projects-stats">
        <div><strong>{projects.length}</strong><span>{t.studio.projectsProcessed}</span></div>
        <div><strong>{scoreLine}</strong><span>{t.studio.projectsClips}</span></div>
        <div><strong>{storage.total_label || '…'}</strong><span>{t.studio.projectsDisk}</span></div>
        <div><strong>{storage.cleanable_label || '…'}</strong><span>{t.studio.projectsCleanable}</span></div>
      </div>
      <div className="projects-actions">
        <button type="button" className="pill-btn active" onClick={cleanup} disabled={busy}>
          {busy ? t.studio.projectsCleaning : t.studio.projectsCleanup}
        </button>
        <span>{storage.export_label ? `${t.studio.projectsExports}: ${storage.export_label}` : ''}</span>
        {note && <span>{note}</span>}
      </div>
      {projects.length === 0 ? (
        <p className="projects-empty">{t.studio.projectsEmpty}</p>
      ) : (
        <div className="projects-grid">
          {projects.map((project) => (
            <article key={project.key} className="project-card">
              {project.thumbnail ? (
                <img src={project.thumbnail} alt="" />
              ) : (
                <div className="project-thumb-fallback">Video</div>
              )}
              <div className="project-card-body">
                <h3>{project.title}</h3>
                <p>{t.studio.projectsStatus} · {project.clipCount}</p>
                <div className="project-scores">
                  {(project.scores.slice(0, 6).length ? project.scores.slice(0, 6) : [0]).map((score, index) => (
                    <span key={index}>{Math.round(score)}</span>
                  ))}
                </div>
                {onOpenVideo && (
                  <button type="button" className="pill-btn" onClick={() => onOpenVideo(project.videoId)}>
                    {t.studio.projectsOpen}
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
};
