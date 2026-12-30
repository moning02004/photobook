/**
 * 술고래 앱 — 집에서 띄운 술고래 웹을 앱으로 감싼다 (웹이 곧 화면, 앱은 겉껍질).
 *  - 주소: 빌드 때 EXPO_PUBLIC_WEB_URL, 없으면 처음 켤 때 묻는다(기기에 저장, '주소 바꾸기'로 다시).
 *  - 술고래 웹 안에서만 다니고, 다른 사이트·지도·전화는 바깥 앱으로 (src/links.ts routeRequest).
 *    통합 로그인(API /auth/oidc/start → IdP)은 술고래로 돌아올 때까지 앱 안에서 (로그인 쿠키가 앱에 남게).
 *  - 앱 주소 photobook://open(그냥 열기)·photobook://<경로> → 그 화면 (투게더 홈 '연결 앱'이 이것으로 연다).
 *  - 새 버전: src/updater.tsx 가 GitHub 릴리스의 version.json 을 보고 받아서 설치 화면을 띄운다.
 *    웹 내정보의 '앱 버전 · 업데이트 확인'은 웹 ↔ 앱 메시지로 (window.PhotobookApp, 'photobook-app' 이벤트 — web/lib/native_app.ts).
 *  - 아래: 웹뷰를 화면 끝(시스템 바 뒤)까지 그리고, 시스템 바 높이를 CSS 변수 --app-safe-bottom 으로 넣어 준다.
 *    웹은 브라우저의 env(safe-area-inset-bottom) 와 같은 규칙으로 하단 메뉴·시트를 놓는다 (웹과 같은 간격).
 *  - 안드로이드 뒤로: 웹 안에서 뒤로 → 탭 첫 화면(홈·뽑기·음식점·내정보, 하단 메뉴가 보이는 곳)이면 '한 번 더 누르면 앱이 닫혀요' → 2초 안에 한 번 더면 닫기 (투게더와 같음).
 */
import * as Linking from 'expo-linking';
import * as SecureStore from 'expo-secure-store';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, BackHandler, Platform, Pressable, StyleSheet, Text, TextInput, ToastAndroid, View,
} from 'react-native';
import { SafeAreaProvider, initialWindowMetrics, useSafeAreaInsets } from 'react-native-safe-area-context';
import { WebView, type WebViewNavigation } from 'react-native-webview';

import { deepLinkPath, isAuthStart, isTabRoot, normalizeAddress, routeRequest, sameOrigin, START_PATH } from './src/links';
import { APP_VERSION, UpdateBanner, useAppUpdate, type AppUpdate } from './src/updater';

void SplashScreen.preventAutoHideAsync().catch(() => undefined);
const hideSplash = () => { void SplashScreen.hideAsync().catch(() => undefined); };

const STORE_KEY = 'web_url';
const BUILT_IN = normalizeAddress(process.env.EXPO_PUBLIC_WEB_URL ?? '');
const BACK_EXIT_MS = 2000;
const SPLASH_MAX_MS = 4000;

// 술고래 웹(globals.css)과 같은 색. 웹 설정의 테마(라이트 기본 · 다크)를 웹이 알려 주면 따라간다
const THEME_KEY = 'theme';
type Theme = 'light' | 'dark';
const PALETTE = {
  light: { bg: '#F3EEE7', surface: '#FFFDFA', fill: '#ECE5DB', line: '#E2D9CC', ink: '#141A33', ink3: '#67667E', accent: '#8E1F3A', onAccent: '#FFF2F4', danger: '#C42F38' },
  dark: { bg: '#0A0E1C', surface: '#121935', fill: '#1E2647', line: '#252E52', ink: '#F4EDE6', ink3: '#9A92AE', accent: '#8E1F3A', onAccent: '#FFF2F4', danger: '#F2828C' },
} as const;
type Colors = (typeof PALETTE)[Theme];

export default function App() {
  return (
    // initialWindowMetrics: 첫 화면부터 시스템 바 높이를 안다 (0 으로 시작하면 웹의 하단 메뉴가 소프트 버튼 밑으로 들어간다)
    <SafeAreaProvider initialMetrics={initialWindowMetrics}>
      <Root />
    </SafeAreaProvider>
  );
}

function Root() {
  const [theme, setTheme] = useState<Theme>('light');
  const c = PALETTE[theme];
  const inset = useSafeAreaInsets();
  const [base, setBase] = useState<string | null | undefined>(undefined); // undefined = 읽는 중, null = 주소 없음
  const [editing, setEditing] = useState(false);
  const update = useAppUpdate();

  useEffect(() => {
    SecureStore.getItemAsync(STORE_KEY)
      .then((saved) => setBase(normalizeAddress(saved ?? '') ?? BUILT_IN))
      .catch(() => setBase(BUILT_IN));
    SecureStore.getItemAsync(THEME_KEY)
      .then((t) => { if (t === 'dark' || t === 'light') setTheme(t); })
      .catch(() => undefined);
  }, []);

  const onTheme = useCallback((t: Theme) => {
    setTheme(t);
    void SecureStore.setItemAsync(THEME_KEY, t).catch(() => undefined);
  }, []);

  const save = async (url: string) => {
    await SecureStore.setItemAsync(STORE_KEY, url).catch(() => undefined);
    setBase(url);
    setEditing(false);
  };

  useEffect(() => { if (base === null || editing) hideSplash(); }, [base, editing]);

  return (
    // 웹을 보일 때는 아래를 비우지 않는다 (웹이 --app-safe-bottom 으로 직접 피한다)
    <View style={{ flex: 1, backgroundColor: c.bg, paddingTop: inset.top, paddingBottom: base && !editing ? 0 : inset.bottom }}>
      <StatusBar style={theme === 'dark' ? 'light' : 'dark'} />
      {base === undefined ? null
        : base === null || editing ? <AddressScreen c={c} initial={base ?? ''} onSave={save} onCancel={base ? () => setEditing(false) : undefined} />
          : <Web key={base} base={base} c={c} bottom={inset.bottom} update={update} onTheme={onTheme} onChangeAddress={() => setEditing(true)} />}
      <UpdateBanner c={c} top={inset.top} update={update} />
    </View>
  );
}

/** 웹에 넣는 것: 앱 버전(window.PhotobookApp)과 시스템 바 높이(--app-safe-bottom). 페이지마다 처음에 */
function pageSetup(bottom: number): string {
  return `(function () {
    window.PhotobookApp = ${JSON.stringify(APP_VERSION)};
    var set = function () {
      var d = document.documentElement;
      if (!d) return false;
      d.style.setProperty('--app-safe-bottom', '${Math.round(bottom)}px');
      return true;
    };
    if (!set()) document.addEventListener('DOMContentLoaded', set, { once: true });
  })(); true;`;
}

/** 이미 열린 페이지의 시스템 바 높이를 고친다 (회전·내비게이션 방식이 바뀌거나 높이를 늦게 알았을 때) */
const setBottom = (bottom: number) =>
  `document.documentElement && document.documentElement.style.setProperty('--app-safe-bottom', '${Math.round(bottom)}px'); true;`;

/** 앱 → 웹: window 'photobook-app' 이벤트 */
const toWeb = (detail: object) => `window.dispatchEvent(new CustomEvent('photobook-app', { detail: ${JSON.stringify(detail)} })); true;`;

function Web({ base, c, bottom, update, onTheme, onChangeAddress }: {
  base: string; c: Colors; bottom: number; update: AppUpdate; onTheme: (t: Theme) => void; onChangeAddress: () => void;
}) {
  const web = useRef<WebView<object>>(null); // <object>: 라이브러리 타입이 기본값이면 props 가 never 가 된다
  const canBack = useRef(false);
  const lastBack = useRef(0);
  const loaded = useRef(false);
  const current = useRef(base);
  const signingIn = useRef(false); // 통합 로그인 중 (IdP 화면도 앱 안에서)
  const [uri, setUri] = useState(base + START_PATH);
  const [failed, setFailed] = useState<string | null>(null);

  // 앱 주소로 켜졌거나(처음) 켜져 있는 동안 들어온 경우 → 그 화면으로
  const openPath = useCallback((url: string | null) => {
    const path = url ? deepLinkPath(url) : null;
    if (!path) return;
    const target = base + (path === '/' ? START_PATH : path);
    if (path === '/' && loaded.current) return; // photobook://open = 그냥 앱 열기 (보던 화면 그대로)
    if (loaded.current) web.current?.injectJavaScript(`location.assign(${JSON.stringify(target)}); true;`);
    else setUri(target);
  }, [base]);
  useEffect(() => {
    void Linking.getInitialURL().then(openPath);
    const sub = Linking.addEventListener('url', (e) => openPath(e.url));
    return () => sub.remove();
  }, [openPath]);

  useEffect(() => {
    const t = setTimeout(hideSplash, SPLASH_MAX_MS); // 느린 연결에서도 스플래시에 갇히지 않게
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    if (Platform.OS !== 'android') return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      if (!failed && canBack.current && !isTabRoot(current.current, base)) { web.current?.goBack(); return true; }
      const now = Date.now();
      if (now - lastBack.current <= BACK_EXIT_MS) return false; // 닫기
      lastBack.current = now;
      ToastAndroid.show('한 번 더 누르면 앱이 닫혀요', ToastAndroid.SHORT);
      return true;
    });
    return () => sub.remove();
  }, [failed, base]);

  // 화면을 돌리거나 내비게이션 방식을 바꿔 시스템 바 높이가 달라지면
  useEffect(() => { if (loaded.current) web.current?.injectJavaScript(pageSetup(bottom)); }, [bottom]);

  // 웹 → 앱 (술고래 웹 페이지가 보낸 것만)
  const { checkNow } = update;
  const bottomRef = useRef(bottom);
  useEffect(() => {
    bottomRef.current = bottom;
    web.current?.injectJavaScript(setBottom(bottom));
  }, [bottom]);
  const onMessage = useCallback((e: { nativeEvent: { data: string; url: string } }) => {
    if (!sameOrigin(e.nativeEvent.url, base)) return;
    let msg: { type?: unknown; theme?: unknown };
    try { msg = JSON.parse(e.nativeEvent.data) as { type?: unknown; theme?: unknown }; } catch { return; }
    if (msg?.type === 'theme' && (msg.theme === 'light' || msg.theme === 'dark')) { onTheme(msg.theme); return; }
    if (msg?.type === 'update-check') {
      void checkNow().then((result) => web.current?.injectJavaScript(toWeb({ type: 'update-check', result })));
    }
  }, [base, checkNow, onTheme]);

  const retry = () => { setFailed(null); web.current?.reload(); };

  return (
    <View style={{ flex: 1 }}>
      <WebView<object>
        ref={web}
        source={{ uri }}
        style={{ flex: 1, backgroundColor: c.bg }}
        originWhitelist={['*']}
        injectedJavaScriptBeforeContentLoaded={pageSetup(bottom)}
        onMessage={onMessage}
        onShouldStartLoadWithRequest={(req: WebViewNavigation & { isTopFrame?: boolean }) => {
          if (req.isTopFrame === false) return true; // 페이지 안 작은 창(iframe)은 그대로
          if (isAuthStart(req.url)) signingIn.current = true;
          else if (sameOrigin(req.url, base)) signingIn.current = false; // 술고래로 돌아옴
          const where = routeRequest(req.url, base, signingIn.current);
          if (where === 'inside') return true;
          if (where === 'outside') void Linking.openURL(req.url).catch(() => undefined);
          return false;
        }}
        onNavigationStateChange={(s: WebViewNavigation) => { canBack.current = s.canGoBack; current.current = s.url; }}
        onLoadEnd={() => { loaded.current = true; web.current?.injectJavaScript(setBottom(bottomRef.current)); hideSplash(); }}
        onError={(e) => { hideSplash(); setFailed(e.nativeEvent.description || '연결하지 못했어요'); }}
        onHttpError={(e) => { if (e.nativeEvent.statusCode >= 500 && sameUrl(e.nativeEvent.url, uri)) setFailed(`서버 오류 (${e.nativeEvent.statusCode})`); }}
        onContentProcessDidTerminate={() => web.current?.reload()}
        onRenderProcessGone={() => { web.current?.reload(); return true; }}
        applicationNameForUserAgent="PhotobookApp/1.0"
        setSupportMultipleWindows={false}
        allowsBackForwardNavigationGestures
        domStorageEnabled
        sharedCookiesEnabled
        allowFileAccess={false}
        textZoom={100}
        overScrollMode="never"
        bounces={false}
        webviewDebuggingEnabled={__DEV__}
        startInLoadingState
        renderLoading={() => <View style={[StyleSheet.absoluteFill, st.center, { backgroundColor: c.bg }]}><ActivityIndicator color={c.ink3} /></View>}
      />
      {failed ? (
        <View style={[StyleSheet.absoluteFill, st.center, { backgroundColor: c.bg, padding: 32, gap: 10 }]}>
          <Text style={[st.title, { color: c.ink }]}>술고래에 연결하지 못했어요</Text>
          <Text style={[st.body, { color: c.ink3 }]}>인터넷 연결을 확인하고 다시 시도해 주세요.</Text>
          <Text style={[st.small, { color: c.ink3 }]} numberOfLines={2}>{base} · {failed}</Text>
          <Pressable onPress={retry} accessibilityRole="button" style={({ pressed }) => [st.button, { backgroundColor: c.accent, marginTop: 14 }, pressed && st.pressed]}>
            <Text style={[st.buttonText, { color: c.onAccent }]}>다시 시도</Text>
          </Pressable>
          <Pressable onPress={onChangeAddress} accessibilityRole="button" style={({ pressed }) => [st.button, { backgroundColor: c.fill }, pressed && st.pressed]}>
            <Text style={[st.buttonText, { color: c.ink }]}>주소 바꾸기</Text>
          </Pressable>
        </View>
      ) : null}
    </View>
  );
}

const sameUrl = (a: string, b: string) => a.replace(/\/$/, '') === b.replace(/\/$/, '');

function AddressScreen({ c, initial, onSave, onCancel }: { c: Colors; initial: string; onSave: (url: string) => void; onCancel?: () => void }) {
  const [text, setText] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const submit = () => {
    const url = normalizeAddress(text);
    if (!url) { setError('주소를 확인해 주세요 (예: photobook.example.com)'); return; }
    onSave(url);
  };
  return (
    <View style={{ flex: 1, padding: 24, paddingTop: 48, gap: 10 }}>
      <Text style={[st.big, { color: c.ink }]}>술고래 주소</Text>
      <Text style={[st.body, { color: c.ink3 }]}>집에서 띄운 술고래 웹 주소를 넣어 주세요. 다음부터는 바로 열려요.</Text>
      <TextInput
        value={text}
        onChangeText={(t) => { setText(t); setError(null); }}
        placeholder="photobook.example.com"
        placeholderTextColor={c.ink3}
        autoCapitalize="none"
        autoCorrect={false}
        keyboardType="url"
        inputMode="url"
        returnKeyType="go"
        onSubmitEditing={submit}
        accessibilityLabel="술고래 웹 주소"
        style={[st.input, { color: c.ink, backgroundColor: c.surface, borderColor: error ? c.danger : c.line }]}
      />
      {error ? <Text style={[st.small, { color: c.danger }]}>{error}</Text> : null}
      <Pressable onPress={submit} accessibilityRole="button" style={({ pressed }) => [st.button, { backgroundColor: c.accent, marginTop: 8 }, pressed && st.pressed]}>
        <Text style={[st.buttonText, { color: c.onAccent }]}>열기</Text>
      </Pressable>
      {onCancel ? (
        <Pressable onPress={onCancel} accessibilityRole="button" style={({ pressed }) => [st.button, { backgroundColor: c.fill }, pressed && st.pressed]}>
          <Text style={[st.buttonText, { color: c.ink }]}>취소</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

const st = StyleSheet.create({
  center: { alignItems: 'center', justifyContent: 'center' },
  big: { fontSize: 24, fontWeight: '800', letterSpacing: -0.5 },
  title: { fontSize: 18, fontWeight: '700', textAlign: 'center' },
  body: { fontSize: 15, lineHeight: 22, textAlign: 'left' },
  small: { fontSize: 13, textAlign: 'center' },
  input: { height: 52, borderRadius: 14, borderWidth: 1, paddingHorizontal: 16, fontSize: 16, marginTop: 12 },
  button: { height: 52, alignSelf: 'stretch', borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  buttonText: { fontSize: 16, fontWeight: '700' },
  pressed: { opacity: 0.8, transform: [{ scale: 0.99 }] },
});
