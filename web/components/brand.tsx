// 포토북 표시: 펼친 앨범 위에 사진 한 장 (해와 산)
export function BookMark({size = 28, className = ""}: {size?: number; className?: string}) {
    return (
        <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden className={className}>
            <path fill="currentColor" opacity=".9"
                  d="M6 14c9-3 18-3 26 2 8-5 17-5 26-2v38c-9-3-18-3-26 2-8-5-17-5-26-2V14Z"/>
            <rect x="15" y="20" width="34" height="24" rx="3" fill="var(--surface)" transform="rotate(-4 32 32)"/>
            <circle cx="25" cy="28" r="3.2" fill="var(--gold)" transform="rotate(-4 32 32)"/>
            <path fill="var(--accent)" d="M17 41l9-9 6 6 5-5 10 9v1H17Z" transform="rotate(-4 32 32)"/>
        </svg>
    );
}

export function Wordmark() {
    return (
        <div className="inline-flex items-center gap-2 text-ink">
            <BookMark size={26} className="text-ink"/>
            <span className="text-[17px] font-extrabold tracking-tight">포토북</span>
        </div>
    );
}
