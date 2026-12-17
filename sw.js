// Network only. When the local server is off, show a clear message instead of an empty (cached) app.
const OFFLINE_HTML = '<!doctype html><meta charset="utf-8"><title>DIGI_SYS EssayDB Studio</title>' +
  '<body style="background:#0b0d12;color:#e5e7eb;font:16px Malgun Gothic,sans-serif;padding:40px">' +
  '<h2 style="color:#ecc978">앱 서버가 꺼져 있습니다</h2>' +
  '<p>이 창을 닫고 바탕화면의 <b>DIGI_SYS EssayDB Studio</b> 아이콘을 다시 눌러 주세요.</p>' +
  '<p>작업 데이터는 D:\\DIGI_SYS_학교별_서술형DB 에 그대로 있습니다.</p></body>';

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => {
  event.waitUntil(caches.keys().then((ks) => Promise.all(ks.map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', (event) => {
  if (event.request.mode !== 'navigate') return;
  event.respondWith(fetch(event.request).catch(() =>
    new Response(OFFLINE_HTML, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })));
});
