"use client";

// 하루의 알림장: 화면과 PDF(인쇄)가 같은 컴포넌트를 쓴다. 없는 항목은 칸째 빠진다 (빈 제목·빈 상자 없음).
// 순서·색·글꼴은 테마(themes.ts)가 정하고, 모양은 app/daynote.css 의 .dn 규칙이 맡는다.
import type {CSSProperties, ReactNode} from "react";
import type {DayNote, Photo} from "@/lib/types";
import {photoRows} from "./layout";
import {byline, longDate, paragraphs} from "./text";
import type {DaynoteTheme, SectionKey} from "./themes";

type Props = {
    note: DayNote
    theme: DaynoteTheme
    /** print: 사진을 바로 받고(지연 없음) 누를 수 없게 */
    print?: boolean
    onPhoto?: (index: number) => void
}

export function Daynote({note, theme, print = false, onPhoto}: Props) {
    const sections: Record<SectionKey, ReactNode> = {
        photos: <PhotoSection note={note} theme={theme} print={print} onPhoto={onPhoto}/>,
        letter: <Letter note={note}/>,
        records: <Records note={note}/>,
    };
    const style = {"--dn-ink": theme.ink, "--dn-bg": theme.bg, "--dn-paper": theme.paper} as CSSProperties;
    return (
        <article className="dn" data-theme={theme.key} style={style} aria-label={`${longDate(note.date)} 알림장`}>
            <Header note={note}/>
            {theme.order.map((k) => <Slot key={k}>{sections[k]}</Slot>)}
            <Footer note={note}/>
        </article>
    );
}

const Slot = ({children}: {children: ReactNode}) => <>{children}</>;

function Header({note}: {note: DayNote}) {
    const title = note.title.trim() || (note.kind === "album" ? "오늘의 앨범" : "하루의 알림장");
    const by = byline([note.child, note.class_name, note.author]);
    return (
        <header className="dn-head">
            <small>{longDate(note.date)}</small>
            <h1>{title}</h1>
            {by ? <span className="dn-by">{by}</span> : null}
            <Bear/>
        </header>
    );
}

function Section({title, count, children}: {title: string; count?: string; children: ReactNode}) {
    return (
        <section className="dn-sec">
            <h2>{title}{count ? <small>{count}</small> : null}</h2>
            {children}
        </section>
    );
}

function PhotoSection({note, theme, print, onPhoto}: {note: DayNote; theme: DaynoteTheme; print: boolean; onPhoto?: (i: number) => void}) {
    if (!note.photos.length) return null;
    return (
        <Section title="오늘의 사진" count={`${note.photos.length}장`}>
            {photoRows(note.photos, theme.key).map((row) => (
                <figure key={row.items[0].photo.id} className={row.items.length > 1 ? "dn-row dn-pair" : "dn-row dn-single"}
                        style={row.items.length === 1 ? ({"--r": row.items[0].ratio} as CSSProperties) : undefined}>
                    {row.items.map(({photo, index, ratio}) => (
                        <PhotoBox key={photo.id} photo={photo} ratio={ratio} print={print}
                                  label={`사진 ${index + 1}`} onClick={onPhoto && !print ? () => onPhoto(index) : undefined}/>
                    ))}
                </figure>
            ))}
        </Section>
    );
}

function PhotoBox({photo, ratio, print, label, onClick}: {photo: Photo; ratio: number; print: boolean; label: string; onClick?: () => void}) {
    const img = (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={photo.url} alt={label} width={photo.width || undefined} height={photo.height || undefined}
             loading={print ? "eager" : "lazy"} decoding="async"/>
    );
    const style = {flexGrow: ratio, aspectRatio: String(ratio)} as CSSProperties;
    return onClick ? (
        <button type="button" className="dn-photo" style={style} onClick={onClick} aria-label={`${label} 크게 보기`}>{img}</button>
    ) : (
        <span className="dn-photo" style={style}>{img}</span>
    );
}

function Letter({note}: {note: DayNote}) {
    const paras = paragraphs(note.content);
    if (!paras.length) return null;
    return (
        <Section title={note.kind === "album" ? "앨범 이야기" : "선생님 이야기"}>
            <div className="dn-letter">{paras.map((p, i) => <p key={i}>{p}</p>)}</div>
        </Section>
    );
}

function Records({note}: {note: DayNote}) {
    const rows = note.records.filter((r) => r.label && r.value);
    if (!rows.length) return null;
    return (
        <Section title="생활 기록">
            <dl className="dn-log">
                {rows.map((r, i) => (
                    <div key={i} className="dn-entry"><dt>{r.label}</dt><dd>{r.value}</dd></div>
                ))}
            </dl>
        </Section>
    );
}

function Footer({note}: {note: DayNote}) {
    const parts = [note.likes ? `♥ ${note.likes}` : "", note.comments ? `댓글 ${note.comments}` : ""].filter(Boolean);
    if (!parts.length) return null;
    return <footer className="dn-foot"><b>{parts.join("  ·  ")}</b></footer>;
}

/** 시안의 곰 그림 (민트 테마 머리에만 보인다) */
function Bear() {
    return (
        <svg className="dn-bear" viewBox="0 0 100 90" aria-hidden>
            <path fill="var(--dn-bg)" d="M5 66Q-7 34 27 19T85 35T79 77T5 66"/>
            <g fill="#efbf86" stroke="#7e5740" strokeWidth="2">
                <circle cx="27" cy="34" r="11"/><circle cx="72" cy="34" r="11"/><rect x="18" y="28" width="63" height="49" rx="24"/>
            </g>
            <ellipse cx="50" cy="60" rx="14" ry="10" fill="#fff3df"/>
            <path d="M36 49v2m28-2v2m-16 5h4" stroke="#543b2d" strokeWidth="4" strokeLinecap="round"/>
            <path d="M44 61q3 5 6-2q3 7 6 2" fill="none" stroke="#543b2d" strokeWidth="1.5"/>
            <path fill="#ffac89" d="M30 57h8v4h-8zm32 0h8v4h-8z"/>
            <path fill="#f8be40" d="M85 2l3 10 10 3-10 3-3 10-3-10-10-3 10-3z"/>
        </svg>
    );
}
