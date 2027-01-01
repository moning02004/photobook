"use client";

import {useQuery} from "@tanstack/react-query";
import {useState} from "react";
import {LuLogOut} from "react-icons/lu";
import {NameField, PasswordSheet} from "@/components/settings_account";
import {Button, PageHeader} from "@/components/ui";
import {api, logout} from "@/lib/api";
import type {Me} from "@/lib/types";

export default function AccountPage() {
    const {data: me} = useQuery({queryKey: ["me"], queryFn: () => api<Me>("/users/me")});
    const [pwOpen, setPwOpen] = useState(false);
    return (
        <div>
            <PageHeader back="/settings" title="내 정보"/>
            <div className="px-5 pt-3 pb-6">
                <div className="rounded-3xl bg-surface border border-line p-5 flex flex-col gap-3">
                    {me ? <NameField key={me.name} me={me}/> : null}
                    {me?.has_password ? (
                        <Button variant="secondary" onClick={() => setPwOpen(true)}>비밀번호 바꾸기</Button>
                    ) : null}
                </div>
                <Button variant="ghost" onClick={logout} className="w-full mt-6 text-bad"><LuLogOut size={18}/>로그아웃</Button>
            </div>
            <PasswordSheet open={pwOpen} onClose={() => setPwOpen(false)}/>
        </div>
    );
}
