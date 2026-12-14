import type { RenderSettings, SfxCue } from '../types';

/** Client-GPU renders skip these. The Python FFmpeg path is what matches the preview. */
export function needsServerStudio(settings: RenderSettings): boolean {
  if (settings.clipLayout && settings.clipLayout !== 'auto') return true;
  if (settings.aspectRatio === '4:5' || settings.aspectRatio === '1:1_native') return true;
  if (settings.captionAnimation && settings.captionAnimation !== 'pop') return true;
  if (settings.captionEffect && settings.captionEffect !== 'classic') return true;
  if (settings.captionSingleColor) return true;
  if (settings.captionTextColor || settings.captionActiveColor) return true;
  if (settings.captionLanguage === 'en') return true;
  if (settings.sfxMode === 'auto') return true;
  if (settings.sfxCues && settings.sfxCues.length > 0) return true;
  if (settings.removeSilence || settings.removeFillers || settings.keywordHighlight || settings.emojiCaptions) return true;
  if (settings.zoomPunch || settings.progressBar || settings.voiceDenoise || settings.voiceLoudnorm) return true;
  if (settings.brollEnabled || settings.dubEnabled) return true;
  if (settings.facecamBox) return true;
  if (settings.bgmEnabled || settings.hookSfxEnabled) return true;
  return false;
}

/** Same placement as backend.video.sfx_library.auto_cues. */
export function autoSfxCues(duration: number): SfxCue[] {
  const dur = Math.max(0, duration || 0);
  const cues: SfxCue[] = [{ id: 'punch', time: 0.2 }];
  if (dur >= 6) cues.push({ id: 'whoosh', time: Math.round(dur * 0.35 * 10) / 10 });
  if (dur >= 10) cues.push({ id: 'notification', time: Math.round(Math.max(0.4, dur - 1.5) * 10) / 10 });
  return cues;
}
