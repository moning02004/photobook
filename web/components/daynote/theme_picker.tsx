"use client";

// 알림장 꾸미기 고르기 (작은 종이 그림 + 이름)
import {LuCheck} from "react-icons/lu";
import {DAYNOTE_THEMES, setDaynoteTheme, useDaynoteTheme} from "./themes";

export function DaynoteThemePicker() {
    const current = useDaynoteTheme();
    return (
        <div role="radiogroup" aria-label="알림장 꾸미기" className="grid grid-cols-3 gap-2.5">
            {DAYNOTE_THEMES.map((t) => {
                const on = current.key === t.key;
                return (
                    <button key={t.key} type="button" role="radio" aria-checked={on} onClick={() => setDaynoteTheme(t.key)}
                            className={`rounded-2xl p-2 pb-2.5 border-2 bg-surface cursor-pointer transition-colors ${on ? "border-accent" : "border-line"}`}>
                        <span aria-hidden className="block h-[68px] rounded-xl p-2 text-left" style={{background: t.paper, boxShadow: "inset 0 0 0 1px rgba(0,0,0,.06)"}}>
                            <span className="block h-1.5 w-8 rounded" style={{background: t.ink}}/>
                            <span className="mt-1.5 flex gap-1">
                                {t.order.map((k) => (
                                    <span key={k} className="h-9 flex-1 rounded-md" style={{background: k === "photos" ? t.bg : k === "records" ? `${t.ink}22` : `${t.ink}10`}}/>
                                ))}
                            </span>
                        </span>
                        <span className="mt-2 flex items-center justify-center gap-1 text-[13px] font-bold text-ink">
                            {on ? <LuCheck size={14} className="text-accent-text"/> : null}{t.label}
                        </span>
                        <span className="block text-[11.5px] text-ink3">{t.desc}</span>
                    </button>
                );
            })}
        </div>
    );
}
