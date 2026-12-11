import React, { useEffect, useState } from 'react';

interface SecondStripProps {
  start: number;
  end: number;
  current: number;
  videoSrc?: string;
  videoId?: string;
  videoUrl?: string;
  onJump: (time: number) => void;
}

/**
 * One cell per second. Clicking jumps the preview.
 * Pictures are filled in from a same-origin video, or from the server when the file is already on disk.
 */
export const SecondStrip: React.FC<SecondStripProps> = ({
  start,
  end,
  current,
  videoSrc,
  videoId,
  videoUrl,
  onJump,
}) => {
  const span = Math.max(1, end - start);
  const count = Math.min(60, Math.ceil(span));
  const [thumbs, setThumbs] = useState<string[]>([]);

  useEffect(() => {
    let cancel = false;
    setThumbs([]);
    const localSrc = videoSrc && !videoSrc.includes('youtube.com') && !videoSrc.includes('youtu.be') ? videoSrc : '';
    if (localSrc) {
      const vid = document.createElement('video');
      vid.muted = true;
      vid.preload = 'auto';
      vid.crossOrigin = 'anonymous';
      vid.src = localSrc;
      const canvas = document.createElement('canvas');
      canvas.width = 72;
      canvas.height = 96;
      const ctx = canvas.getContext('2d');
      const shots: string[] = [];
      let index = 0;
      const finish = () => {
        if (!cancel) setThumbs([...shots]);
        vid.src = '';
      };
      const grab = () => {
        if (cancel || index >= count) {
          finish();
          return;
        }
        const onSeeked = () => {
          vid.removeEventListener('seeked', onSeeked);
          try {
            if (ctx) {
              ctx.drawImage(vid, 0, 0, canvas.width, canvas.height);
              shots.push(canvas.toDataURL('image/jpeg', 0.55));
            } else {
              shots.push('');
            }
          } catch {
            shots.push('');
          }
          index += 1;
          if (!cancel && index % 3 === 0) setThumbs([...shots]);
          grab();
        };
        vid.addEventListener('seeked', onSeeked);
        const target = Math.min(end - 0.05, start + index + 0.15);
        try {
          vid.currentTime = Math.max(0, target);
        } catch {
          finish();
        }
      };
      vid.addEventListener('loadeddata', () => grab(), { once: true });
      vid.addEventListener('error', () => finish(), { once: true });
      return () => {
        cancel = true;
        vid.src = '';
      };
    }
    if (!videoId) return undefined;
    const params = new URLSearchParams({
      video_id: videoId,
      start: String(start),
      end: String(end),
    });
    if (videoUrl) params.set('video_url', videoUrl);
    fetch(`/api/clip-strip?${params.toString()}`)
      .then((res) => (res.ok ? res.json() : { frames: [] }))
      .then((data) => {
        if (cancel) return;
        const frames = Array.isArray(data?.frames) ? data.frames : [];
        setThumbs(frames.map((frame: { url?: string }) => frame.url || ''));
      })
      .catch(() => {
        if (!cancel) setThumbs([]);
      });
    return () => {
      cancel = true;
    };
  }, [videoSrc, videoId, videoUrl, start, end, count]);

  const active = Math.min(count - 1, Math.max(0, Math.floor(current - start)));

  return (
    <div className="second-strip" translate="no">
      {Array.from({ length: count }, (_, index) => {
        const time = start + index;
        return (
          <button
            key={index}
            type="button"
            className={`second-strip-cell ${index === active ? 'is-active' : ''}`}
            onClick={() => onJump(time)}
            title={`${index}s`}
          >
            {thumbs[index] ? <img src={thumbs[index]} alt="" /> : <span>{index}</span>}
          </button>
        );
      })}
    </div>
  );
};
