// 휴대폰 사진(수 MB)을 긴 변 1600px JPEG 로 줄여 올린다 (서버도 1600px webp 로 다시 그린다).
const MAX_EDGE = 1600;

export async function resizeToJpeg(file: Blob): Promise<Blob> {
    try {
        const bitmap = await createImageBitmap(file, {imageOrientation: "from-image"});
        try {
            const scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height));
            const w = Math.max(1, Math.round(bitmap.width * scale));
            const h = Math.max(1, Math.round(bitmap.height * scale));
            const canvas = document.createElement("canvas");
            canvas.width = w;
            canvas.height = h;
            const ctx = canvas.getContext("2d");
            if (!ctx) return file;
            ctx.fillStyle = "#fff";
            ctx.fillRect(0, 0, w, h);
            ctx.imageSmoothingQuality = "high";
            ctx.drawImage(bitmap, 0, 0, w, h);
            return await new Promise<Blob>((resolve) => canvas.toBlob((b) => resolve(b ?? file), "image/jpeg", 0.86));
        } finally {
            bitmap.close();
        }
    } catch {
        return file; // HEIC 처럼 브라우저가 못 여는 사진은 그대로 올려 서버에 맡긴다
    }
}
