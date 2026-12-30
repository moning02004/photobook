"use client";

import {useQueryClient} from "@tanstack/react-query";
import {type FormEvent, useState} from "react";
import toast from "react-hot-toast";
import {Button, Field, inputClass} from "@/components/ui";
import {api, toastError} from "@/lib/api";
import {switchGroup} from "@/lib/group";
import type {Group} from "@/lib/types";

/** 그룹 만들기 / 초대 코드로 들어가기 — 처음 화면과 설정에서 같이 쓴다 */
export function GroupForms({onDone}: {onDone?: (g: Group) => void}) {
    const qc = useQueryClient();
    const [name, setName] = useState("");
    const [code, setCode] = useState("");
    const [busy, setBusy] = useState<"create" | "join" | null>(null);

    const finish = async (g: Group, message: string) => {
        await switchGroup(g.id);
        await qc.invalidateQueries({queryKey: ["groups"]});
        toast.success(message);
        onDone?.(g);
    };

    const create = async (e: FormEvent) => {
        e.preventDefault();
        setBusy("create");
        try {
            const g = await api<Group>("/groups", {method: "POST", body: {name}});
            await finish(g, `'${g.name}' 그룹을 만들었어요`);
        } catch (err) {
            toastError(err);
        } finally {
            setBusy(null);
        }
    };

    const join = async (e: FormEvent) => {
        e.preventDefault();
        setBusy("join");
        try {
            const g = await api<Group>("/groups/join", {method: "POST", body: {code}});
            await finish(g, `'${g.name}' 그룹에 들어왔어요`);
        } catch (err) {
            toastError(err);
        } finally {
            setBusy(null);
        }
    };

    return (
        <div className="flex flex-col">
            <form onSubmit={create} className="pb-6 flex flex-col gap-3">
                <div>
                    <h3 className="text-[16px] font-bold text-ink">새 그룹 만들기</h3>
                    <p className="text-[13px] text-ink3 mt-1">만든 사람이 관리자가 되고, 초대 코드로 가족을 부를 수 있어요.</p>
                </div>
                <Field label="그룹 이름">
                    <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} maxLength={40}
                           placeholder="예: 우리 가족 앨범" required/>
                </Field>
                <Button type="submit" busy={busy === "create"}>만들기</Button>
            </form>

            <form onSubmit={join} className="pt-6 border-t border-line flex flex-col gap-3">
                <div>
                    <h3 className="text-[16px] font-bold text-ink">초대 코드로 들어가기</h3>
                    <p className="text-[13px] text-ink3 mt-1">가족에게 받은 8자리 코드를 넣어 주세요.</p>
                </div>
                <Field label="초대 코드">
                    <input className={`${inputClass} uppercase tracking-[0.3em] font-mono`} value={code} maxLength={12}
                           onChange={(e) => setCode(e.target.value)} placeholder="ABCD2345" autoCapitalize="characters" required/>
                </Field>
                <Button type="submit" variant="secondary" busy={busy === "join"}>들어가기</Button>
            </form>
        </div>
    );
}
