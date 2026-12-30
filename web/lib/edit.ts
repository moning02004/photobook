// 사진 보정: 브라우저 캔버스에서 직접 픽셀을 고친다 (ctx.filter 가 없는 사파리에서도 같게).
// 미리보기는 작게(1080px), 저장은 크게(4096px) 같은 함수로 그린다 → 보이는 대로 저장된다.
import type {EditParams} from "@/lib/types";

export const DEFAULT_EDIT: EditParams = {
    exposure: 0, contrast: 0, highlights: 0, shadows: 0, saturation: 0, warmth: 0, tint: 0, vignette: 0, fade: 0,
    rotate: 0, flip: false, ratio: "original", zoom: 1, panX: 0, panY: 0, preset: "none",
};

export const ADJUSTMENTS: {key: keyof EditParams; label: string; min: number; max: number}[] = [
    {key: "exposure", label: "노출", min: -100, max: 100},
    {key: "contrast", label: "대비", min: -100, max: 100},
    {key: "highlights", label: "밝은 영역", min: -100, max: 100},
    {key: "shadows", label: "어두운 영역", min: -100, max: 100},
    {key: "saturation", label: "채도", min: -100, max: 100},
    {key: "warmth", label: "색온도", min: -100, max: 100},
    {key: "tint", label: "색조", min: -100, max: 100},
    {key: "fade", label: "바랜 느낌", min: 0, max: 100},
    {key: "vignette", label: "비네팅", min: 0, max: 100},
];

type Look = Partial<Pick<EditParams, "exposure" | "contrast" | "highlights" | "shadows" | "saturation" | "warmth" | "tint" | "fade" | "vignette">>;
export const PRESETS: {key: string; label: string; look: Look}[] = [
    {key: "none", label: "원본", look: {}},
    {key: "vivid", label: "선명하게", look: {contrast: 18, saturation: 22, highlights: -10, shadows: 10}},
    {key: "warm", label: "따뜻하게", look: {warmth: 32, exposure: 6, saturation: 6}},
    {key: "cool", label: "시원하게", look: {warmth: -28, tint: -6, contrast: 6}},
    {key: "film", label: "필름", look: {fade: 32, contrast: -12, saturation: -16, warmth: 12}},
    {key: "vintage", label: "빈티지", look: {fade: 26, warmth: 24, vignette: 38, saturation: -24, contrast: 8}},
    {key: "mono", label: "흑백", look: {saturation: -100, contrast: 18}},
    {key: "noir", label: "느와르", look: {saturation: -100, contrast: 42, shadows: -20, vignette: 30}},
    {key: "bright", label: "화사하게", look: {exposure: 18, shadows: 22, highlights: -12, saturation: 8}},
];

export const RATIOS: {key: string; label: string; value: number | null}[] = [
    {key: "original", label: "원본", value: null},
    {key: "1:1", label: "1:1", value: 1},
    {key: "4:5", label: "4:5", value: 4 / 5},
    {key: "3:2", label: "3:2", value: 3 / 2},
    {key: "16:9", label: "16:9", value: 16 / 9},
];

export function applyPreset(p: EditParams, key: string): EditParams {
    const preset = PRESETS.find((x) => x.key === key) ?? PRESETS[0];
    const reset: Look = {exposure: 0, contrast: 0, highlights: 0, shadows: 0, saturation: 0, warmth: 0, tint: 0, fade: 0, vignette: 0};
    return {...p, ...reset, ...preset.look, preset: key};
}

const clamp = (x: number, a = 0, b = 1) => (x < a ? a : x > b ? b : x);

/** 밝기 곡선 (0~255 → 0~255): 노출 → 대비 → 밝은/어두운 영역 → 바랜 느낌 */
function toneLut(p: EditParams): Uint8ClampedArray {
    const lut = new Uint8ClampedArray(256);
    const gain = Math.pow(2, p.exposure / 100);
    const k = 1 + p.contrast / 100;
    for (let i = 0; i < 256; i++) {
        let x = (i / 255) * gain;
        x = (x - 0.5) * k + 0.5;
        x += (p.highlights / 100) * 0.22 * clamp((x - 0.5) * 2);
        x += (p.shadows / 100) * 0.22 * clamp((0.5 - x) * 2);
        x = x * (1 - (p.fade / 100) * 0.16) + (p.fade / 100) * 0.09;
        lut[i] = Math.round(clamp(x) * 255);
    }
    return lut;
}

function pixels(ctx: CanvasRenderingContext2D, w: number, h: number, p: EditParams) {
    const plain = p.exposure === 0 && p.contrast === 0 && p.highlights === 0 && p.shadows === 0 && p.fade === 0 &&
        p.saturation === 0 && p.warmth === 0 && p.tint === 0 && p.vignette === 0;
    if (plain) return;
    const img = ctx.getImageData(0, 0, w, h);
    const d = img.data;
    const lut = toneLut(p);
    const sat = 1 + p.saturation / 100;
    const warm = (p.warmth / 100) * 28;
    const tint = (p.tint / 100) * 20;
    const vig = p.vignette / 100;
    const cx = w / 2, cy = h / 2, rr = cx * cx + cy * cy;
    for (let y = 0; y < h; y++) {
        const dy = (y - cy) * (y - cy);
        for (let x = 0; x < w; x++) {
            const i = (y * w + x) * 4;
            let r = lut[d[i]], g = lut[d[i + 1]], b = lut[d[i + 2]];
            if (sat !== 1) {
                const gray = 0.299 * r + 0.587 * g + 0.114 * b;
                r = gray + (r - gray) * sat; g = gray + (g - gray) * sat; b = gray + (b - gray) * sat;
            }
            r += warm; b -= warm; g -= tint;
            if (vig) {
                const t = ((x - cx) * (x - cx) + dy) / rr; // 가운데 0 → 모서리 1
                const f = 1 - vig * 0.65 * t * t;
                r *= f; g *= f; b *= f;
            }
            d[i] = r; d[i + 1] = g; d[i + 2] = b; // Uint8ClampedArray 가 0~255 로 자른다
        }
    }
    ctx.putImageData(img, 0, 0);
}

/** 자르기 상자 (돌린 뒤 사진 좌표): 비율·확대·이동 */
export function cropBox(srcW: number, srcH: number, p: EditParams) {
    const ratio = RATIOS.find((r) => r.key === p.ratio)?.value ?? srcW / srcH;
    let cw = srcW, ch = srcW / ratio;
    if (ch > srcH) { ch = srcH; cw = srcH * ratio; }
    cw /= p.zoom; ch /= p.zoom;
    const x = (srcW - cw) / 2 + (p.panX * (srcW - cw)) / 2;
    const y = (srcH - ch) / 2 + (p.panY * (srcH - ch)) / 2;
    return {x, y, w: cw, h: ch};
}

/** 사진 + 보정 값 → 긴 변 maxEdge 의 캔버스 */
export function render(src: CanvasImageSource & {width: number; height: number}, p: EditParams, maxEdge: number,
                       target?: HTMLCanvasElement): HTMLCanvasElement {
    const turned = p.rotate === 90 || p.rotate === 270;
    const rw = turned ? src.height : src.width;
    const rh = turned ? src.width : src.height;
    const box = cropBox(rw, rh, p);
    const scale = Math.min(1, maxEdge / Math.max(box.w, box.h));
    const out = target ?? document.createElement("canvas");
    out.width = Math.max(1, Math.round(box.w * scale));
    out.height = Math.max(1, Math.round(box.h * scale));
    const ctx = out.getContext("2d", {willReadFrequently: true})!;
    ctx.imageSmoothingQuality = "high";
    ctx.save();
    ctx.scale(scale, scale);
    ctx.translate(-box.x, -box.y);
    // 돌린 사진 좌표계로: 가운데 기준으로 돌리고 뒤집는다
    ctx.translate(rw / 2, rh / 2);
    ctx.rotate((p.rotate * Math.PI) / 180);
    if (p.flip) ctx.scale(-1, 1);
    ctx.drawImage(src, -src.width / 2, -src.height / 2);
    ctx.restore();
    pixels(ctx, out.width, out.height, p);
    return out;
}

export const isDefault = (p: EditParams) => JSON.stringify({...p, preset: "none"}) === JSON.stringify(DEFAULT_EDIT);
