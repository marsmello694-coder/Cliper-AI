import type { CSSProperties } from 'react';

export type CaptionAnim = 'pop' | 'fade' | 'slide_up' | 'slide_down' | 'zoom' | 'blur' | 'typewriter';
export type CaptionFx = 'classic' | 'outline' | 'glow' | 'shadow' | 'box';

export function captionLookIsCustom(input: {
  animation?: string;
  effect?: string;
  single?: boolean;
  textColor?: string;
  activeColor?: string;
}): boolean {
  return Boolean(
    (input.animation && input.animation !== 'pop')
    || (input.effect && input.effect !== 'classic')
    || input.single
    || input.textColor
    || input.activeColor
  );
}

export function captionWordStyle(input: {
  animation: string;
  effect: string;
  active: boolean;
  index: number;
  activeIndex: number;
  textColor?: string;
  activeColor?: string;
  single?: boolean;
  highlight: string;
}): CSSProperties {
  const base = input.textColor || '#ffffff';
  const hi = input.single ? base : (input.activeColor || input.highlight || '#FFE600');
  const color = input.active ? hi : base;
  const style: CSSProperties = {
    color,
    display: 'inline-block',
  };
  if (input.animation === 'typewriter' && input.index > input.activeIndex) {
    style.opacity = 0;
  }
  if (!input.active) {
    style.textShadow = effectShadow(input.effect, base);
    return style;
  }
  if (input.animation === 'pop') {
    style.transform = 'scale(1.08)';
    style.transition = 'transform 0.08s ease, color 0.08s ease';
  } else if (input.animation === 'fade' || input.animation === 'typewriter') {
    style.animation = 'capFade 0.18s ease-out';
  } else if (input.animation === 'zoom') {
    style.animation = 'capZoom 0.2s ease-out';
  } else if (input.animation === 'blur') {
    style.animation = 'capBlur 0.22s ease-out';
  } else if (input.animation === 'slide_up') {
    style.animation = 'capSlideUp 0.2s ease-out';
  } else if (input.animation === 'slide_down') {
    style.animation = 'capSlideDown 0.2s ease-out';
  }
  style.textShadow = effectShadow(input.effect, hi);
  if (input.effect === 'box') {
    style.background = 'rgba(0,0,0,0.72)';
    style.padding = '0 0.2em';
    style.borderRadius = '4px';
  }
  return style;
}

function effectShadow(effect: string, color: string): string {
  if (effect === 'outline') return `0 0 1px #000, 1px 1px 0 #000, -1px -1px 0 #000, 1px -1px 0 #000, -1px 1px 0 #000`;
  if (effect === 'glow') return `0 0 6px ${color}, 0 0 14px ${color}`;
  if (effect === 'shadow') return '3px 4px 0 rgba(0,0,0,0.85)';
  if (effect === 'box') return 'none';
  return '0 0 2px #000, 0 1px 3px rgba(0,0,0,0.95), 0 0 5px rgba(0,0,0,0.8)';
}
