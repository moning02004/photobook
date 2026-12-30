// 술고래 표시: 물 뿜는 대신 거품이 오르는 고래 + 잔에 담긴 술빛(버건디)
export function WhaleMark({size = 28, className = ""}: {size?: number; className?: string}) {
    return (
        <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden className={className}>
            <circle cx="22" cy="9" r="2.4" fill="currentColor" opacity=".55"/>
            <circle cx="27" cy="5" r="1.7" fill="currentColor" opacity=".4"/>
            <circle cx="18" cy="4.5" r="1.3" fill="currentColor" opacity=".3"/>
            <path fill="currentColor"
                  d="M6 34c0-10.5 9.2-18 20.5-18C38 16 46 23 49 31l6.6-6.2c1.4-1.3 3.6.1 3 1.9L56 35l2.6 8.3c.6 1.8-1.6 3.2-3 1.9L49.4 39C45.6 46.5 37 51 27 51 14.8 51 6 44 6 34Z"/>
            <path fill="var(--accent)" d="M9.2 38.5C12.5 44.6 19.5 48 27 48c7.6 0 14-3 17.6-8.2-11.3 2.6-24 2.2-35.4-1.3Z"/>
            <circle cx="18" cy="30" r="2.2" fill="var(--bg)"/>
        </svg>
    );
}

export function Wordmark() {
    return (
        <div className="inline-flex items-center gap-2 text-ink">
            <WhaleMark size={26} className="text-ink"/>
            <span className="text-[17px] font-extrabold tracking-tight">술고래</span>
        </div>
    );
}
