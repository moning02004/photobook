// 사진 배치: 잘라내지 않는다. 두 장을 나란히 둘 때는 비율만큼 폭을 나눠 높이를 맞춘다 (들쭉날쭉하지 않게).
// 너무 길거나 넓은 사진, 비율 차이가 큰 두 장은 한 줄에 한 장씩.
import type {DaynoteThemeKey} from "./themes";

export type PhotoLike = {id: number; width: number; height: number}
export type PhotoRow<T extends PhotoLike> = {items: {photo: T; index: number; ratio: number}[]}

export function ratioOf(p: PhotoLike): number {
    const r = p.width > 0 && p.height > 0 ? p.width / p.height : 4 / 3;
    return Math.min(Math.max(r, 0.2), 5);
}

const pairable = (a: number, b: number) => a >= 0.5 && a <= 2 && b >= 0.5 && b <= 2 && Math.max(a, b) / Math.min(a, b) <= 2.2;

/** 민트: 첫 장은 크게, 나머지는 둘씩 · 라일락: 홀수면 첫 장만 크게, 나머지 둘씩 · 살구: 한 줄에 한 장 (일기처럼) */
export function photoRows<T extends PhotoLike>(photos: T[], theme: DaynoteThemeKey): PhotoRow<T>[] {
    const all = photos.map((photo, index) => ({photo, index, ratio: ratioOf(photo)}));
    const rows: PhotoRow<T>[] = [];
    let i = 0;
    while (i < all.length) {
        const left = all.length - i;
        const firstAlone = i === 0 && (theme === "mint" || left % 2 === 1);
        if (theme !== "apricot" && left > 1 && !firstAlone && pairable(all[i].ratio, all[i + 1].ratio)) {
            rows.push({items: [all[i], all[i + 1]]});
            i += 2;
        } else {
            rows.push({items: [all[i]]});
            i += 1;
        }
    }
    return rows;
}
