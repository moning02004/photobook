// 테마 상수와 첫 스크립트 — 서버(layout.tsx)에서도 부르는 곳이라 React 훅을 넣지 않는다. 고르기·바꾸기는 lib/theme.ts
export type Theme = "light" | "dark";

export const THEME_KEY = "photobook-theme";
export const THEME_COLOR: Record<Theme, string> = {light: "#F3EEE7", dark: "#0A0E1C"}; // globals.css 의 --bg

/** layout.tsx <head> 에 그대로 들어가는 스크립트 (lib/theme.ts applyTheme 과 같은 규칙). 그리기 전에 html[data-theme] 을 정한다 */
export const THEME_BOOT = `(function(){try{var c=localStorage.getItem("${THEME_KEY}");` +
    `var d=c==="dark"||(c==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);` +
    `var t=d?"dark":"light";document.documentElement.dataset.theme=t;` +
    `var m=document.querySelector('meta[name="theme-color"]');if(m)m.setAttribute("content",t==="dark"?"${THEME_COLOR.dark}":"${THEME_COLOR.light}");` +
    `}catch(e){document.documentElement.dataset.theme="light";}` +
    // 앱(술고래·투게더) 웹뷰 안: 앱이 상태바만큼 이미 내려 두므로 웹은 위 안전 영역을 또 비우지 않는다 (globals.css --safe-top)
    `if(/\\b(PhotobookApp|TogetherApp)\\//.test(navigator.userAgent))document.documentElement.dataset.host="app";})();`;
