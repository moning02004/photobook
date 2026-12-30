import {create} from "zustand";
import {createJSONStorage, persist} from "zustand/middleware";
import type {User} from "@/lib/types";

// access 토큰은 탭 안(sessionStorage)에만, 로그인 유지는 httpOnly refresh 쿠키(/api/auth/)가 맡는다.
type AuthState = {
    token: string | null
    user: User | null
    setAuth: (token: string, user: User) => void
    clear: () => void
}

export const useAuth = create<AuthState>()(persist(
    (set) => ({
        token: null,
        user: null,
        setAuth: (token, user) => set({token, user}),
        clear: () => set({token: null, user: null}),
    }),
    {name: "photobook-auth", storage: createJSONStorage(() => sessionStorage)},
));
