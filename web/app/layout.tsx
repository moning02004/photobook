import type {Metadata, Viewport} from "next";
import {Toaster} from "react-hot-toast";
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "./globals.css";
import "./daynote.css";
import {DialogHost} from "@/components/dialog";
import {Providers} from "@/components/providers";
import {AppPrompt} from "@/components/app_prompt";
import {WebUpdate} from "@/components/web_update";
import {THEME_BOOT, THEME_COLOR} from "@/lib/theme_boot";

export const metadata: Metadata = {
    title: "포토북 — 우리 가족 베스트 사진",
    description: "시놀로지 NAS 사진에서 AI 가 베스트를 골라 포토북을 만들어요",
    manifest: "/manifest.webmanifest",
    icons: {icon: "/icon.svg", apple: "/icon.svg"},
    appleWebApp: {title: "포토북", statusBarStyle: "default"},
};

export const viewport: Viewport = {
    themeColor: THEME_COLOR.light, // 투게더 연결 앱 웹뷰가 이 색으로 상태바를 칠한다 (테마를 바꾸면 THEME_BOOT·applyTheme 이 고친다)
    width: "device-width",
    initialScale: 1,
    viewportFit: "cover",
};

export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
    return (
        // data-theme 은 그리기 전에 THEME_BOOT 가 넣는다 (서버 HTML 과 달라도 괜찮다)
        <html lang="ko" className="h-full antialiased" data-theme="light" suppressHydrationWarning>
        <head>
            <script dangerouslySetInnerHTML={{__html: THEME_BOOT}}/>
        </head>
        <body className="min-h-full flex flex-col font-sans">
        <Providers>
            {children}
            <DialogHost/>
            <AppPrompt/>
            <WebUpdate/>
        </Providers>
        <Toaster position="bottom-center" containerStyle={{bottom: 96}} toastOptions={{
            style: {background: "#141A33", color: "#F4EDE6", borderRadius: 14, fontSize: 14, fontWeight: 600},
        }}/>
        </body>
        </html>
    );
}
