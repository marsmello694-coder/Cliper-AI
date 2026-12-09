export type BurnedCaptionMode = 'off' | 'blur' | 'cover' | 'zoom';

export interface BurnedCaptionSpec {
  mode: BurnedCaptionMode;
  yPercent: number;
  heightPercent: number;
  fullWidth: boolean;
  widthPercent: number;
}

const MODES: BurnedCaptionMode[] = ['off', 'blur', 'cover', 'zoom'];

function even(value: number): number {
  let rounded = Math.round(value);
  if (rounded % 2) rounded -= 1;
  return Math.max(2, rounded);
}

export function normalizeBurnedCaption(input: Partial<BurnedCaptionSpec> | null | undefined): BurnedCaptionSpec {
  const raw = String(input?.mode || 'off').trim().toLowerCase();
  const mode = (MODES as string[]).includes(raw) ? (raw as BurnedCaptionMode) : 'off';
  let y = Number(input?.yPercent);
  let height = Number(input?.heightPercent);
  let width = Number(input?.widthPercent);
  if (!Number.isFinite(y)) y = 70;
  if (!Number.isFinite(height)) height = 18;
  if (!Number.isFinite(width)) width = 100;
  y = Math.max(0, Math.min(95, y));
  height = Math.max(4, Math.min(60, height));
  if (y + height > 100) height = Math.max(4, 100 - y);
  width = Math.max(10, Math.min(100, width));
  const fullWidth = input?.fullWidth !== false;
  return {
    mode,
    yPercent: y,
    heightPercent: height,
    fullWidth,
    widthPercent: fullWidth ? 100 : width,
  };
}

export function burnedCaptionPixels(
  canvasW: number,
  canvasH: number,
  spec: BurnedCaptionSpec,
): { x: number; y: number; w: number; h: number; keepH: number } {
  const widthPct = spec.fullWidth ? 100 : spec.widthPercent;
  let w = even(canvasW * (widthPct / 100));
  let h = even(canvasH * (spec.heightPercent / 100));
  let x = spec.fullWidth ? 0 : even((canvasW - w) / 2);
  let y = even(canvasH * (spec.yPercent / 100));
  if (x + w > canvasW) w = even(canvasW - x);
  if (y + h > canvasH) h = even(canvasH - y);
  x = Math.max(0, Math.min(x, canvasW - 2));
  y = Math.max(0, Math.min(y, canvasH - 2));
  let keepH = even(canvasH * (spec.yPercent / 100));
  keepH = Math.max(even(canvasH * 0.45), Math.min(keepH, canvasH - 2));
  return { x, y, w, h, keepH };
}

/** Append the same mask the server builds, onto a filter that ends in [v]. */
export function appendBurnedCaptionFilter(
  filterStr: string,
  canvasW: number,
  canvasH: number,
  spec: BurnedCaptionSpec,
): string {
  if (!filterStr || spec.mode === 'off' || !filterStr.includes('[v]')) return filterStr;
  const { x, y, w, h, keepH } = burnedCaptionPixels(canvasW, canvasH, spec);
  const base = filterStr.replace(/\[v\](?![\s\S]*\[v\])/, '[v_layout]');
  if (spec.mode === 'blur') {
    const radius = Math.max(2, Math.min(18, Math.floor(Math.min(w, h) / 2) - 1));
    return (
      `${base};[v_layout]split[bc_main][bc_src];` +
      `[bc_src]crop=${w}:${h}:${x}:${y},boxblur=${radius}:2[bc_blur];` +
      `[bc_main][bc_blur]overlay=${x}:${y}[v]`
    );
  }
  if (spec.mode === 'cover') {
    return `${base};[v_layout]drawbox=x=${x}:y=${y}:w=${w}:h=${h}:color=black@0.92:t=fill[v]`;
  }
  return `${base};[v_layout]crop=${canvasW}:${keepH}:0:0,scale=${canvasW}:${canvasH}:flags=lanczos[v]`;
}

export function paintBurnedCaption(
  ctx: CanvasRenderingContext2D,
  canvas: HTMLCanvasElement,
  spec: BurnedCaptionSpec,
): void {
  if (spec.mode === 'off') return;
  const { x, y, w, h, keepH } = burnedCaptionPixels(canvas.width, canvas.height, spec);
  if (spec.mode === 'cover') {
    ctx.save();
    ctx.fillStyle = 'rgba(0,0,0,0.92)';
    ctx.fillRect(x, y, w, h);
    ctx.restore();
    return;
  }
  if (spec.mode === 'zoom') {
    const copy = document.createElement('canvas');
    copy.width = canvas.width;
    copy.height = canvas.height;
    const copyCtx = copy.getContext('2d');
    if (!copyCtx) return;
    copyCtx.drawImage(canvas, 0, 0, canvas.width, keepH, 0, 0, canvas.width, canvas.height);
    ctx.drawImage(copy, 0, 0);
    return;
  }
  const tile = document.createElement('canvas');
  tile.width = Math.max(2, w);
  tile.height = Math.max(2, h);
  const tileCtx = tile.getContext('2d');
  if (!tileCtx) return;
  tileCtx.filter = 'blur(14px)';
  tileCtx.drawImage(canvas, x, y, w, h, -8, -8, w + 16, h + 16);
  ctx.drawImage(tile, x, y);
}
