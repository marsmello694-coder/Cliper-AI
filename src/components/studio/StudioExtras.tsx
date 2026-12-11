import React, { useEffect, useRef, useState } from 'react';
import { useLanguage } from '../../locales';
import type {
  AspectRatioOption,
  CaptionAnimation,
  CaptionEffect,
  ClipLayout,
  FacecamBox,
  FacecamCorner,
  SfxCue,
} from '../../types';
import { autoSfxCues } from '../../services/studioFeatures';

const COLORS = ['#FFE600', '#A855F7', '#38BDF8', '#FF2E2E', '#22C55E', '#F97316', '#FFFFFF'];

const SFX = [
  { id: 'punch', label: 'Punch' },
  { id: 'bell', label: 'Bell' },
  { id: 'cash', label: 'Cash' },
  { id: 'whoosh', label: 'Whoosh' },
  { id: 'notification', label: 'Notifikasi' },
  { id: 'pop', label: 'Pop' },
];

interface StudioExtrasProps {
  aspectRatio: AspectRatioOption;
  onAspect: (ratio: AspectRatioOption) => void;
  clipLayout: ClipLayout;
  onLayout: (layout: ClipLayout) => void;
  facecamPortion: number;
  onPortion: (value: number) => void;
  facecamBox: FacecamBox | null;
  onBox: (box: FacecamBox | null) => void;
  facecamCorner: FacecamCorner;
  onCorner: (corner: FacecamCorner) => void;
  frameUrl?: string;
  captionAnimation: CaptionAnimation;
  onAnimation: (value: CaptionAnimation) => void;
  captionEffect: CaptionEffect;
  onEffect: (value: CaptionEffect) => void;
  textColor: string;
  activeColor: string;
  onTextColor: (value: string) => void;
  onActiveColor: (value: string) => void;
  singleColor: boolean;
  onSingle: (value: boolean) => void;
  captionLanguage: 'original' | 'en';
  onLanguage: (value: 'original' | 'en') => void;
  sfxMode: 'off' | 'auto' | 'manual';
  onSfxMode: (value: 'off' | 'auto' | 'manual') => void;
  sfxCues: SfxCue[];
  onCues: (cues: SfxCue[]) => void;
  playhead: number;
  clipDuration: number;
  sfxVolume: number;
  onSfxVolume: (value: number) => void;
  musicVolume: number;
  onMusicVolume: (value: number) => void;
  voiceVolume: number;
  onVoiceVolume: (value: number) => void;
  onUseSoftPad: (path: string) => void;
}

export const StudioExtras: React.FC<StudioExtrasProps> = (props) => {
  const { t } = useLanguage();
  const layouts: { id: ClipLayout; label: string; hint: string }[] = [
    { id: 'auto', label: t.studio.layoutAuto, hint: t.studio.layoutAutoHint },
    { id: 'auto_stack', label: t.studio.layoutStack, hint: t.studio.layoutStackHint },
    { id: 'full_person', label: t.studio.layoutFullPerson, hint: t.studio.layoutFullPersonHint },
    { id: 'gaming_pip', label: t.studio.layoutGamingPip, hint: t.studio.layoutGamingPipHint },
    { id: 'gaming_split', label: t.studio.layoutGamingSplit, hint: t.studio.layoutGamingSplitHint },
    { id: 'podcast', label: t.studio.layoutPodcast, hint: t.studio.layoutPodcastHint },
    { id: 'full_frame', label: t.studio.layoutFullFrame, hint: t.studio.layoutFullFrameHint },
  ];
  const anims: { id: CaptionAnimation; label: string }[] = [
    { id: 'pop', label: t.studio.animPop },
    { id: 'fade', label: t.studio.animFade },
    { id: 'slide_up', label: t.studio.animSlideUp },
    { id: 'slide_down', label: t.studio.animSlideDown },
    { id: 'zoom', label: t.studio.animZoom },
    { id: 'blur', label: t.studio.animBlur },
    { id: 'typewriter', label: t.studio.animType },
  ];
  const effects: { id: CaptionEffect; label: string }[] = [
    { id: 'classic', label: t.studio.effectClassic },
    { id: 'outline', label: t.studio.effectOutline },
    { id: 'glow', label: t.studio.effectGlow },
    { id: 'shadow', label: t.studio.effectShadow },
    { id: 'box', label: t.studio.effectBox },
  ];
  const showCam = props.clipLayout === 'gaming_pip' || props.clipLayout === 'gaming_split' || props.clipLayout === 'podcast';
  const cues = props.sfxMode === 'auto' ? autoSfxCues(props.clipDuration) : props.sfxCues;
  const [padPath, setPadPath] = useState('');

  useEffect(() => {
    fetch('/api/sfx')
      .then((res) => (res.ok ? res.json() : { sounds: [] }))
      .then((data) => {
        const pad = (data.sounds || []).find((sound: { id: string }) => sound.id === 'soft_pad');
        if (pad?.path) setPadPath(pad.path);
      })
      .catch(() => setPadPath(''));
  }, []);

  const play = (id: string) => {
    const audio = new Audio(`/api/sfx/${id}.wav`);
    audio.volume = Math.max(0, Math.min(1, props.sfxVolume / 100));
    audio.play().catch(() => {});
  };

  const addHere = (id: string) => {
    const time = Math.round(Math.max(0, props.playhead) * 10) / 10;
    props.onSfxMode('manual');
    props.onCues([...props.sfxCues, { id, time }]);
  };

  return (
    <div className="studio-extra-block" translate="no">
      <div className="group-header">
        <span className="group-title">{t.studio.outputRatioTitle}</span>
      </div>
      <div className="aspect-options-grid">
        <button type="button" className={`aspect-card-btn ${props.aspectRatio === '9:16' ? 'active' : ''}`} onClick={() => props.onAspect('9:16')}>
          <span className="aspect-name">{t.studio.ratioFile916}</span>
          <span className="aspect-sub">{t.studio.ratioFile916Sub}</span>
        </button>
        <button type="button" className={`aspect-card-btn ${props.aspectRatio === '1:1_native' ? 'active' : ''}`} onClick={() => props.onAspect('1:1_native')}>
          <span className="aspect-name">{t.studio.ratioFile11}</span>
          <span className="aspect-sub">{t.studio.ratioFile11Sub}</span>
        </button>
        <button type="button" className={`aspect-card-btn ${props.aspectRatio === '4:5' ? 'active' : ''}`} onClick={() => props.onAspect('4:5')}>
          <span className="aspect-name">{t.studio.ratioFile45}</span>
          <span className="aspect-sub">{t.studio.ratioFile45Sub}</span>
        </button>
        <button type="button" className={`aspect-card-btn ${props.aspectRatio === '16:9_landscape' ? 'active' : ''}`} onClick={() => props.onAspect('16:9_landscape')}>
          <span className="aspect-name">{t.studio.ratioFile169}</span>
          <span className="aspect-sub">{t.studio.ratioFile169Sub}</span>
        </button>
      </div>
      <p className="studio-extra-note">{t.studio.ratioFileNote}</p>

      <div className="group-header">
        <span className="group-title">{t.studio.layoutTitle}</span>
      </div>
      <div className="layout-chip-grid">
        {layouts.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`pill-btn ${props.clipLayout === item.id ? 'active' : ''}`}
            title={item.hint}
            onClick={() => props.onLayout(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <p className="studio-extra-note">{layouts.find((item) => item.id === props.clipLayout)?.hint}</p>

      {showCam && (
        <div className="facecam-tools">
          <label>
            {t.studio.facecamPortion} {Math.round(props.facecamPortion * 100)}%
            <input
              type="range"
              min={18}
              max={50}
              value={Math.round(props.facecamPortion * 100)}
              onChange={(event) => props.onPortion(Number(event.target.value) / 100)}
            />
          </label>
          {props.clipLayout === 'gaming_pip' && (
            <div className="layout-chip-grid">
              {(['top_left', 'top_right', 'bottom_left', 'bottom_right'] as FacecamCorner[]).map((corner) => (
                <button key={corner} type="button" className={`pill-btn ${props.facecamCorner === corner ? 'active' : ''}`} onClick={() => props.onCorner(corner)}>
                  {corner.replace('_', ' ')}
                </button>
              ))}
            </div>
          )}
          <FacecamMarker box={props.facecamBox} onChange={props.onBox} frameUrl={props.frameUrl} />
        </div>
      )}

      <div className="group-header">
        <span className="group-title">{t.studio.captionMotionTitle}</span>
      </div>
      <div className="layout-chip-grid">
        {anims.map((item) => (
          <button key={item.id} type="button" className={`pill-btn ${props.captionAnimation === item.id ? 'active' : ''}`} onClick={() => props.onAnimation(item.id)}>
            {item.label}
          </button>
        ))}
      </div>
      <div className="layout-chip-grid">
        {effects.map((item) => (
          <button key={item.id} type="button" className={`pill-btn ${props.captionEffect === item.id ? 'active' : ''}`} onClick={() => props.onEffect(item.id)}>
            {item.label}
          </button>
        ))}
      </div>
      <div className="color-row">
        <span>{t.studio.colorText}</span>
        {COLORS.map((color) => (
          <button key={`t-${color}`} type="button" className={props.textColor === color ? 'swatch on' : 'swatch'} style={{ background: color }} onClick={() => props.onTextColor(props.textColor === color ? '' : color)} />
        ))}
      </div>
      <div className="color-row">
        <span>{t.studio.colorActive}</span>
        {COLORS.map((color) => (
          <button key={`a-${color}`} type="button" className={props.activeColor === color ? 'swatch on' : 'swatch'} style={{ background: color }} onClick={() => props.onActiveColor(props.activeColor === color ? '' : color)} />
        ))}
        <button type="button" className={`pill-btn ${props.singleColor ? 'active' : ''}`} onClick={() => props.onSingle(!props.singleColor)}>
          {t.studio.colorSingle}
        </button>
      </div>
      <p className="studio-extra-note">{t.studio.dragCaptionHint}</p>
      <div className="layout-chip-grid">
        <button type="button" className={`pill-btn ${props.captionLanguage === 'original' ? 'active' : ''}`} onClick={() => props.onLanguage('original')}>{t.studio.langOriginal}</button>
        <button type="button" className={`pill-btn ${props.captionLanguage === 'en' ? 'active' : ''}`} onClick={() => props.onLanguage('en')}>{t.studio.langEnglish}</button>
      </div>

      <div className="group-header">
        <span className="group-title">{t.studio.audioTitle}</span>
      </div>
      <label className="vol-line">{t.studio.volVoice} {props.voiceVolume}%
        <input type="range" min={0} max={200} value={props.voiceVolume} onChange={(event) => props.onVoiceVolume(Number(event.target.value))} />
      </label>
      <label className="vol-line">{t.studio.volSfx} {props.sfxVolume}%
        <input type="range" min={0} max={150} value={props.sfxVolume} onChange={(event) => props.onSfxVolume(Number(event.target.value))} />
      </label>
      <label className="vol-line">{t.studio.volMusic} {props.musicVolume}%
        <input type="range" min={0} max={100} value={props.musicVolume} onChange={(event) => props.onMusicVolume(Number(event.target.value))} />
      </label>
      {padPath && (
        <button type="button" className="pill-btn" onClick={() => props.onUseSoftPad(padPath)}>{t.studio.useSoftPad}</button>
      )}
      <div className="layout-chip-grid">
        <button type="button" className={`pill-btn ${props.sfxMode === 'off' ? 'active' : ''}`} onClick={() => props.onSfxMode('off')}>{t.studio.sfxOff}</button>
        <button type="button" className={`pill-btn ${props.sfxMode === 'auto' ? 'active' : ''}`} onClick={() => props.onSfxMode('auto')}>{t.studio.sfxAuto}</button>
        <button type="button" className={`pill-btn ${props.sfxMode === 'manual' ? 'active' : ''}`} onClick={() => props.onSfxMode('manual')}>{t.studio.sfxManual}</button>
      </div>
      <div className="layout-chip-grid">
        {SFX.map((item) => (
          <span key={item.id} className="sfx-pair">
            <button type="button" className="pill-btn" onClick={() => play(item.id)}>▶ {item.label}</button>
            <button type="button" className="pill-btn" onClick={() => addHere(item.id)}>+ {item.label}</button>
          </span>
        ))}
      </div>
      {props.sfxMode !== 'off' && (
        <ul className="sfx-cue-list">
          {cues.map((cue, index) => (
            <li key={`${cue.id}-${index}`}>
              {cue.id} · {cue.time.toFixed(1)}s
              {props.sfxMode === 'manual' && (
                <>
                  <input
                    type="number"
                    step={0.1}
                    min={0}
                    value={cue.time}
                    onChange={(event) => {
                      const next = props.sfxCues.slice();
                      next[index] = { ...cue, time: Math.round(Number(event.target.value) * 10) / 10 };
                      props.onCues(next);
                    }}
                  />
                  <button type="button" onClick={() => props.onCues(props.sfxCues.filter((_, i) => i !== index))}>Hapus</button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="studio-extra-note">{t.studio.sfxNote}</p>
    </div>
  );
};

export const LayoutPreview: React.FC<{
  layout: ClipLayout;
  src: string;
  time: number;
  portion: number;
  corner: FacecamCorner;
  box: FacecamBox | null;
}> = ({ layout, src, time, portion, corner, box }) => {
  const topRef = useRef<HTMLVideoElement>(null);
  const botRef = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    [topRef.current, botRef.current].forEach((node) => {
      if (!node) return;
      if (Math.abs(node.currentTime - time) > 0.45) node.currentTime = time;
    });
  }, [time]);
  const focus = box
    ? `${(box.x + box.w / 2) * 100}% ${(box.y + box.h / 2) * 100}%`
    : '70% 25%';
  if (layout === 'gaming_pip') {
    const size = `${Math.round(portion * 100)}%`;
    const edge = '4%';
    const place: React.CSSProperties = {
      width: size,
      aspectRatio: '4 / 3',
      objectFit: 'cover',
      objectPosition: focus,
    };
    if (corner === 'top_left') { place.top = edge; place.left = edge; }
    else if (corner === 'bottom_left') { place.bottom = edge; place.left = edge; }
    else if (corner === 'bottom_right') { place.bottom = edge; place.right = edge; }
    else { place.top = edge; place.right = edge; }
    return <video ref={topRef} className="layout-pip-video" src={src} muted playsInline style={place} />;
  }
  const topHeight = layout === 'podcast' ? '50%' : `${Math.round(portion * 100)}%`;
  return (
    <>
      <video ref={topRef} className="layout-half top" src={src} muted playsInline style={{ height: topHeight, objectPosition: focus }} />
      <video ref={botRef} className="layout-half bot" src={src} muted playsInline style={{ top: topHeight, height: `calc(100% - ${topHeight})`, objectPosition: 'center 60%' }} />
    </>
  );
};

const FacecamMarker: React.FC<{
  box: FacecamBox | null;
  onChange: (box: FacecamBox | null) => void;
  frameUrl?: string;
}> = ({ box, onChange, frameUrl }) => {
  const { t } = useLanguage();
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);

  const point = (event: React.PointerEvent) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return { x: 0, y: 0 };
    return {
      x: Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width)),
      y: Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height)),
    };
  };

  return (
    <div>
      <div className="facecam-marker-head">
        <span>{t.studio.markFacecam}</span>
        <button type="button" className="pill-btn" onClick={() => onChange(null)}>{t.studio.markFacecamAuto}</button>
      </div>
      <div
        ref={ref}
        className="facecam-marker"
        onPointerDown={(event) => {
          drag.current = point(event);
          (event.target as HTMLElement).setPointerCapture?.(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (!drag.current) return;
          const now = point(event);
          const x = Math.min(drag.current.x, now.x);
          const y = Math.min(drag.current.y, now.y);
          const w = Math.max(0.08, Math.abs(now.x - drag.current.x));
          const h = Math.max(0.08, Math.abs(now.y - drag.current.y));
          onChange({ x, y, w: Math.min(w, 1 - x), h: Math.min(h, 1 - y) });
        }}
        onPointerUp={() => {
          drag.current = null;
        }}
      >
        {frameUrl && <img src={frameUrl} alt="" />}
        {box && (
          <div
            className="facecam-marker-box"
            style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.w * 100}%`, height: `${box.h * 100}%` }}
          />
        )}
      </div>
    </div>
  );
};
