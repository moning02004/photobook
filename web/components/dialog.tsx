"use client";

/**
 * 앱 안 확인·입력 창 (브라우저 기본 confirm/prompt 대신 — 웹뷰에서 앱 주소가 찍힌 회색 창이 뜨지 않게).
 *   if (!(await ask({title: "지울까요?", confirm: "지우기", danger: true}))) return;
 *   const name = await askText({title: "포토북 이름", value: b.title});  // 취소하면 null
 * <DialogHost/> 를 화면에 한 번 둔다 (app/layout.tsx).
 */
import {useEffect, useRef, useState} from "react";
import {create} from "zustand";
import {Button, inputClass} from "@/components/ui";

type Req = {
    title: string; body?: string; confirm?: string; cancel?: string; danger?: boolean
    input?: {value: string; placeholder?: string; maxLength?: number}
    resolve: (v: string | boolean | null) => void
}

const useDialogStore = create<{req: Req | null; set: (r: Req | null) => void}>((set) => ({
    req: null, set: (req) => set({req}),
}));

function open(r: Omit<Req, "resolve">): Promise<string | boolean | null> {
    return new Promise((resolve) => {
        useDialogStore.getState().req?.resolve(r.input ? null : false);  // 열려 있던 창은 취소로
        useDialogStore.getState().set({...r, resolve});
    });
}

export async function ask(r: {title: string; body?: string; confirm?: string; cancel?: string; danger?: boolean}): Promise<boolean> {
    return (await open(r)) === true;
}

export async function askText(r: {title: string; body?: string; value?: string; placeholder?: string; confirm?: string;
                                  maxLength?: number}): Promise<string | null> {
    const v = await open({title: r.title, body: r.body, confirm: r.confirm ?? "저장",
                          input: {value: r.value ?? "", placeholder: r.placeholder, maxLength: r.maxLength}});
    return typeof v === "string" ? v : null;
}

export function DialogHost() {
    const req = useDialogStore((s) => s.req);
    return req ? <Dialog key={req.title + (req.input?.value ?? "")} req={req}/> : null;
}

function Dialog({req}: {req: Req}) {
    const [text, setText] = useState(req.input?.value ?? "");
    const inputRef = useRef<HTMLInputElement>(null);
    const close = (v: string | boolean | null) => {
        useDialogStore.getState().set(null);
        req.resolve(v);
    };
    const cancelValue = req.input ? null : false;

    useEffect(() => {
        const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(cancelValue); };
        window.addEventListener("keydown", onKey);
        if (req.input) inputRef.current?.select();
        return () => window.removeEventListener("keydown", onKey);
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const ok = () => {
        if (!req.input) return close(true);
        const v = text.trim();
        if (v) close(v);
    };

    return (
        // 입력 창은 위쪽에: 키보드가 올라오면 화면이 줄어 가운데 창이 키보드에 붙는다
        <div className={`fixed inset-0 z-[60] flex justify-center px-6 ${req.input ? "items-start pt-[calc(var(--safe-top)+14dvh)]" : "items-center"}`}
             role="alertdialog" aria-modal aria-label={req.title}>
            <button aria-label="닫기" className="absolute inset-0 bg-black/50 cursor-default animate-[fade_.15s_ease-out]"
                    onClick={() => close(cancelValue)}/>
            <form onSubmit={(e) => { e.preventDefault(); ok(); }}
                  className="relative w-full max-w-[340px] rounded-[26px] bg-surface border border-line p-5 pt-6
                             shadow-[0_24px_60px_-20px_rgba(0,0,0,.5)] animate-[pop_.18s_ease-out]">
                <h2 className="text-[17px] font-extrabold text-ink text-center">{req.title}</h2>
                {req.body ? <p className="mt-2 text-[13.5px] leading-relaxed text-ink3 text-center whitespace-pre-line">{req.body}</p> : null}
                {req.input ? (
                    <input ref={inputRef} className={`${inputClass} mt-4`} value={text} autoFocus
                           placeholder={req.input.placeholder} maxLength={req.input.maxLength ?? 80}
                           onChange={(e) => setText(e.target.value)}/>
                ) : null}
                <div className="mt-5 grid grid-cols-2 gap-2">
                    <Button type="button" variant="secondary" className="h-12" onClick={() => close(cancelValue)}>{req.cancel ?? "취소"}</Button>
                    <Button type="submit" variant={req.danger ? "danger" : "primary"} className="h-12"
                            disabled={!!req.input && !text.trim()}>{req.confirm ?? "확인"}</Button>
                </div>
            </form>
        </div>
    );
}
