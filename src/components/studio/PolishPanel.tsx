import React, { useRef } from 'react';
import { useLanguage } from '../../locales';
import type { SpokenWord, PolishState } from '../../services/polish';
import { groupSentences } from '../../services/polish';

const DUB_LANGS = [
  { id: 'en', label: 'English' },
  { id: 'id', label: 'Indonesia' },
  { id: 'es', label: 'Español' },
  { id: 'ja', label: '日本語' },
  { id: 'ko', label: '한국어' },
  { id: 'pt', label: 'Português' },
  { id: 'fr', label: 'Français' },
  { id: 'de', label: 'Deutsch' },
  { id: 'zh', label: '中文' },
  { id: 'ar', label: 'العربية' },
];

interface PolishPanelProps {
  polish: PolishState;
  onChange: (next: PolishState) => void;
  words: SpokenWord[];
  struck: string[];
  onStruck: (keys: string[]) => void;
  onAskKeywords: () => void;
  onAddBroll: (file: File) => void;
  onMatchBroll: () => void;
  onCover: (format: 'png' | 'jpg', mode: 'now' | 'suggested') => void;
  coverTitle: string;
  onCoverTitle: (value: string) => void;
  brollNote: string;
}

function wordKey(word: SpokenWord): string {
  return `${word.start.toFixed(2)}|${word.text}`;
}

export const PolishPanel: React.FC<PolishPanelProps> = ({
  polish, onChange, words, struck, onStruck, onAskKeywords, onAddBroll, onMatchBroll, onCover, coverTitle, onCoverTitle, brollNote,
}) => {
  const { t } = useLanguage();
  const fileRef = useRef<HTMLInputElement | null>(null);
  const set = (patch: Partial<PolishState>) => onChange({ ...polish, ...patch });
  const struckSet = new Set(struck);
  const sentences = groupSentences(words);

  const toggleWord = (word: SpokenWord) => {
    const key = wordKey(word);
    onStruck(struckSet.has(key) ? struck.filter((item) => item !== key) : [...struck, key]);
  };

  const strikeSentence = (sentence: SpokenWord[]) => {
    const keys = new Set(struck);
    sentence.forEach((word) => keys.add(wordKey(word)));
    onStruck([...keys]);
  };

  return (
    <div className="studio-extra-block polish-panel">
      <div className="group-header">
        <span className="group-title">{t.studio.polishTitle}</span>
      </div>
      <p className="studio-extra-note">{t.studio.polishNote}</p>

      <label className="polish-check">
        <input type="checkbox" checked={polish.removeSilence} onChange={(e) => set({ removeSilence: e.target.checked })} />
        <span>{t.studio.polishSilence}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishSilenceHint}</p>

      <label className="polish-check">
        <input type="checkbox" checked={polish.removeFillers} onChange={(e) => set({ removeFillers: e.target.checked })} />
        <span>{t.studio.polishFillers}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishFillersHint}</p>

      <label className="polish-check">
        <input type="checkbox" checked={polish.keywordHighlight} onChange={(e) => set({ keywordHighlight: e.target.checked })} />
        <span>{t.studio.polishKeyword}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishKeywordHint}</p>
      {polish.keywordHighlight && (
        <div className="color-row">
          <span>{t.studio.polishKeywordColor}</span>
          <input type="color" value={polish.keywordColor} onChange={(e) => set({ keywordColor: e.target.value })} />
          <span>{t.studio.polishKeywordSize}</span>
          <input type="range" min={110} max={150} value={polish.keywordScale} onChange={(e) => set({ keywordScale: Number(e.target.value) })} />
          <button type="button" className="pill-btn" onClick={onAskKeywords}>{t.studio.polishAskAi}</button>
        </div>
      )}

      <label className="polish-check">
        <input type="checkbox" checked={polish.emojiCaptions} onChange={(e) => set({ emojiCaptions: e.target.checked })} />
        <span>{t.studio.polishEmoji}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishEmojiHint}</p>

      <label className="polish-check">
        <input type="checkbox" checked={polish.zoomPunch} onChange={(e) => set({ zoomPunch: e.target.checked })} />
        <span>{t.studio.polishZoom}</span>
      </label>
      {polish.zoomPunch && (
        <div className="color-row">
          <span>{t.studio.polishZoomLevel}</span>
          {[1, 2, 3].map((level) => (
            <button key={level} type="button" className={`pill-btn ${polish.zoomIntensity === level ? 'active' : ''}`} onClick={() => set({ zoomIntensity: level })}>
              {level === 1 ? t.studio.polishZoomSoft : level === 2 ? t.studio.polishZoomMid : t.studio.polishZoomHard}
            </button>
          ))}
        </div>
      )}

      <label className="polish-check">
        <input type="checkbox" checked={polish.progressBar} onChange={(e) => set({ progressBar: e.target.checked })} />
        <span>{t.studio.polishBar}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishBarHint}</p>
      {polish.progressBar && (
        <div className="color-row">
          <button type="button" className={`pill-btn ${polish.progressPosition === 'bottom' ? 'active' : ''}`} onClick={() => set({ progressPosition: 'bottom' })}>{t.studio.polishBarBottom}</button>
          <button type="button" className={`pill-btn ${polish.progressPosition === 'top' ? 'active' : ''}`} onClick={() => set({ progressPosition: 'top' })}>{t.studio.polishBarTop}</button>
          <span>{t.studio.polishBarColor}</span>
          <input type="color" value={polish.progressColor} onChange={(e) => set({ progressColor: e.target.value })} />
          <span>{t.studio.polishBarThick}</span>
          <input type="range" min={4} max={28} value={polish.progressThickness} onChange={(e) => set({ progressThickness: Number(e.target.value) })} />
        </div>
      )}

      <label className="polish-check">
        <input type="checkbox" checked={polish.voiceDenoise} onChange={(e) => set({ voiceDenoise: e.target.checked })} />
        <span>{t.studio.polishDenoise}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishDenoiseHint}</p>
      <label className="polish-check">
        <input type="checkbox" checked={polish.voiceLoudnorm} onChange={(e) => set({ voiceLoudnorm: e.target.checked })} />
        <span>{t.studio.polishLoud}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishLoudHint}</p>

      <div className="group-header">
        <span className="group-title">{t.studio.polishStrike}</span>
      </div>
      <p className="studio-extra-note">{t.studio.polishStrikeHint}</p>
      <button type="button" className="pill-btn" onClick={() => onStruck([])}>{t.studio.polishStrikeClear}</button>
      <div className="strike-list">
        {sentences.map((sentence, index) => (
          <div key={index} className="strike-sentence">
            <button type="button" className="pill-btn" onClick={() => strikeSentence(sentence)}>{t.studio.polishStrikeSentence}</button>
            {sentence.map((word) => {
              const key = wordKey(word);
              return (
                <button key={key} type="button" className={`strike-word ${struckSet.has(key) ? 'is-struck' : ''}`} onClick={() => toggleWord(word)}>
                  {word.text}
                </button>
              );
            })}
          </div>
        ))}
      </div>

      <label className="polish-check">
        <input type="checkbox" checked={polish.brollEnabled} onChange={(e) => set({ brollEnabled: e.target.checked })} />
        <span>{t.studio.polishBroll}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishBrollHint}</p>
      {polish.brollEnabled && (
        <div className="color-row">
          {(['uploads', 'openverse', 'pexels'] as const).map((source) => (
            <button key={source} type="button" className={`pill-btn ${polish.brollSource === source ? 'active' : ''}`} onClick={() => set({ brollSource: source })}>
              {source === 'uploads' ? t.studio.polishBrollUploads : source === 'openverse' ? t.studio.polishBrollOpenverse : t.studio.polishBrollPexels}
            </button>
          ))}
          {polish.brollSource === 'pexels' && (
            <input className="form-input" placeholder={t.studio.polishBrollKey} value={polish.pexelsKey} onChange={(e) => set({ pexelsKey: e.target.value })} />
          )}
          {polish.brollSource === 'uploads' && (
            <>
              <button type="button" className="pill-btn" onClick={() => fileRef.current?.click()}>{t.studio.polishBrollAdd}</button>
              <input ref={fileRef} type="file" accept="image/*,video/mp4,video/webm" hidden onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onAddBroll(file);
                e.target.value = '';
              }} />
            </>
          )}
          <button type="button" className="pill-btn" onClick={onMatchBroll}>{t.studio.polishBrollMatch}</button>
        </div>
      )}
      {polish.brollEnabled && <p className="studio-extra-note">{brollNote || t.studio.polishBrollEmpty}</p>}
      {polish.brollAssets.length > 0 && (
        <p className="studio-extra-note">{polish.brollAssets.map((asset) => asset.name).join(', ')}</p>
      )}

      <div className="group-header">
        <span className="group-title">{t.studio.polishCover}</span>
      </div>
      <p className="studio-extra-note">{t.studio.polishCoverHint}</p>
      <input className="form-input" value={coverTitle} onChange={(e) => onCoverTitle(e.target.value)} placeholder={t.studio.polishCoverTitle} />
      <div className="color-row">
        <button type="button" className="pill-btn" onClick={() => onCover('png', 'now')}>{t.studio.polishCoverNow}</button>
        <button type="button" className="pill-btn" onClick={() => onCover('png', 'suggested')}>{t.studio.polishCoverSuggested}</button>
        <button type="button" className="pill-btn" onClick={() => onCover('jpg', 'now')}>{t.studio.polishCoverJpg}</button>
        <button type="button" className="pill-btn" onClick={() => onCover('png', 'now')}>{t.studio.polishCoverPng}</button>
      </div>

      <label className="polish-check">
        <input type="checkbox" checked={polish.dubEnabled} onChange={(e) => set({ dubEnabled: e.target.checked })} />
        <span>{t.studio.polishDub}</span>
      </label>
      <p className="studio-extra-note">{t.studio.polishDubHint}</p>
      {polish.dubEnabled && (
        <div className="color-row">
          <span>{t.studio.polishDubLang}</span>
          <select value={polish.dubLanguage} onChange={(e) => set({ dubLanguage: e.target.value })}>
            {DUB_LANGS.map((lang) => <option key={lang.id} value={lang.id}>{lang.label}</option>)}
          </select>
          <button type="button" className={`pill-btn ${polish.dubMix === 'duck' ? 'active' : ''}`} onClick={() => set({ dubMix: 'duck' })}>{t.studio.polishDubDuck}</button>
          <button type="button" className={`pill-btn ${polish.dubMix === 'replace' ? 'active' : ''}`} onClick={() => set({ dubMix: 'replace' })}>{t.studio.polishDubReplace}</button>
        </div>
      )}
    </div>
  );
};
