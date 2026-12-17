import datetime
import http.server
import shutil
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from urllib.parse import parse_qs, quote, urlparse

PORT = 8765
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Auto-detect work directory: prefer D:\DIGI_SYS_학교별_서술형DB if exists, else BASE_DIR
RAW_BASE = "https://raw.githubusercontent.com/lucia1297-code/DIGI_SYS_EssayDB_Studio/main/"

def read_local_version():
    try:
        return open(os.path.join(BASE_DIR, "VERSION"), encoding="utf-8").read().strip()
    except Exception:
        return "0"

RUNNING_VERSION = read_local_version()

def fetch_remote(name, timeout=8):
    url = RAW_BASE + name + "?t=" + str(int(time.time()))
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "DIGI-SYS-Studio"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def version_key(v):
    return [int(x) if x.isdigit() else 0 for x in str(v).split(".")]

def self_update():
    """GitHub main 의 최신 파일을 받아 앱 폴더를 덮어쓴다. 이전 파일은 _old_version 에 보관."""
    manifest = json.loads(fetch_remote("update_manifest.json").decode("utf-8"))
    # 하위 폴더(vendor/ 등)는 허용, 앱 폴더 밖(.. 또는 절대경로)은 거부
    names = [n.replace("\\", "/") for n in manifest.get("files", []) if n]
    names = [n for n in names if not n.startswith("/") and ":" not in n and ".." not in n.split("/")]
    downloaded = {n: fetch_remote(n, timeout=30) for n in names}   # 전부 받은 뒤에만 덮어쓴다
    old_dir = os.path.join(BASE_DIR, "_old_version")
    os.makedirs(old_dir, exist_ok=True)
    order = sorted(downloaded, key=lambda n: n == "VERSION")  # VERSION 은 맨 마지막에
    for n in order:  # 먼저 전부 .new 로 써 둔다
        dest = os.path.join(BASE_DIR, *n.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest + ".new", "wb") as f:
            f.write(downloaded[n])
    done = []
    try:
        for n in order:
            dest = os.path.join(BASE_DIR, *n.split("/"))
            backup = os.path.join(old_dir, n.replace("/", "_"))
            if os.path.isfile(dest):
                shutil.copy2(dest, backup)
            for i in range(20):
                try:
                    os.replace(dest + ".new", dest); break
                except PermissionError:
                    if i == 19: raise
                    time.sleep(0.25)
            done.append((dest, backup))
    except Exception:
        for dest, backup in done:  # 하나라도 실패하면 바꾼 파일을 되돌린다
            if os.path.isfile(backup):
                shutil.copy2(backup, dest)
        raise
    if "index.html" in downloaded:
        shutil.copy2(os.path.join(BASE_DIR, "index.html"), os.path.join(BASE_DIR, "DIGI_SYS_EssayDB_Studio.html"))
    return sorted(downloaded), read_local_version()

def restart_server(httpd):
    """새 서버 프로세스를 띄우고 현재 서버는 포트를 비운다."""
    exe = sys.executable
    if exe.lower().endswith("python.exe") and os.path.isfile(exe[:-10] + "pythonw.exe"):
        exe = exe[:-10] + "pythonw.exe"
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0   # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen([exe, os.path.join(BASE_DIR, "DIGI_SYS_Local_Server.py"), "--no-browser", "--wait-port"],
                     cwd=BASE_DIR, creationflags=flags, close_fds=True)
    threading.Thread(target=httpd.shutdown, daemon=True).start()

DEFAULT_WORK_DIR = r"D:\DIGI_SYS_학교별_서술형DB"
WORK_DIR = DEFAULT_WORK_DIR if os.path.isdir(DEFAULT_WORK_DIR) else BASE_DIR
CHECKPOINT_FILE = os.path.join(WORK_DIR, "DIGI_SYS_checkpoint.json")

TARGET_JSONS = {
    "scan": "_DIGI_SYS_스캔대상_파일목록.json",
    "unclassified": "DIGI_SYS_미분류학교_서술형DB.json",
    "mock": "DIGI_SYS_유형별모의고_서술형DB.json",
    "master": "DIGI_SYS_전체학교_서술형_마스터DB.json",
}

SKIP_DIRS = {
    "$recycle.bin", "system volume information", "recovery", "$winreagent",
    "config.msi", "msocache", "windows", "program files", "program files (x86)",
    "programdata", "appdata", "node_modules", ".git", ".vscode"
}

LOCAL_BRIDGE_JS = r"""
<script>
(function() {
  let _conn = null;
  function openStudioIdb() {
    if (_conn) return _conn;
    return (_conn = new Promise((resolve, reject) => {
      const req = indexedDB.open('DIGI_SYS_Studio_DB', 1);
      req.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains('kv_store')) db.createObjectStore('kv_store');
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => { _conn = null; reject(req.error); };
    }));
  }
  async function idbGetKey(k) {
    const db = await openStudioIdb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('kv_store', 'readonly');
      const r = tx.objectStore('kv_store').get(k);
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  }
  async function idbPutKey(k, v) {
    const db = await openStudioIdb();
    return new Promise((resolve, reject) => {
      const tx = db.transaction('kv_store', 'readwrite');
      tx.objectStore('kv_store').put(v, k);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  }

  window.addEventListener('DOMContentLoaded', async () => {
    // 저장해 둔 진행 상태: 이 창의 저장본과 디스크 체크포인트 중 최근 것
    let cp = null;
    try {
      const info = await (await fetch('/api/init')).json();
      const hint = document.getElementById('workflow-hint-text');
      if (hint) hint.textContent = `로컬 작업 폴더 연결됨: ${info.work_dir} (DB 불러오는 중...)`;
      const local = await idbGetKey('latest_state').catch(() => null);
      let disk = null;
      if (info.has_checkpoint) { const r = await fetch('/api/load_checkpoint'); if (r.ok) disk = await r.json(); }
      cp = [local, disk].filter((x) => x && typeof x === 'object')
        .sort((x, y) => String(y.lastSavedAt || '').localeCompare(String(x.lastSavedAt || '')))[0] || null;
    } catch (e) {}

    // 서술형 추출(문자인식) 진행 창: 오른쪽 아래, 10초마다 새로 고침
    try {
      const box = document.createElement('div');
      box.style.cssText = 'position:fixed;right:12px;bottom:30px;z-index:9998;width:330px;background:#111827;color:#e5e7eb;border:1px solid #10b981;border-radius:12px;padding:12px;font:13px Malgun Gothic,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.4)';
      box.innerHTML = `<div style="display:flex;justify-content:space-between;font-weight:700;color:#fbbf24">서술형 추출 진행 <span id="ocr-mini" style="color:#a7f3d0;font-weight:400"></span><span id="ocr-x" style="cursor:pointer;color:#9ca3af">접기</span></div>
        <div id="ocr-body"><div id="ocr-state" style="margin:6px 0"></div>
        <div style="background:#374151;border-radius:6px;height:10px"><div id="ocr-bar" style="background:#10b981;height:10px;border-radius:6px;width:0"></div></div>
        <div id="ocr-merged" style="margin:6px 0;color:#a7f3d0"></div>
        <pre id="ocr-recent" style="font-size:11px;color:#9ca3af;white-space:pre-wrap;margin:4px 0;max-height:90px;overflow:auto"></pre>
        <button id="ocr-merge" style="background:#10b981;color:#fff;border:0;border-radius:6px;padding:6px 10px;font-weight:700;cursor:pointer">결과 반영</button>
        <a href="/essay_view" target="_blank" style="margin-left:8px;color:#fbbf24;font-weight:700">서술형 문항 보기 ↗</a></div>`;
      document.body.appendChild(box);
      const fold = (hide) => { document.getElementById('ocr-body').style.display = hide ? 'none' : ''; document.getElementById('ocr-x').textContent = hide ? '펼치기' : '접기'; box.style.width = hide ? 'auto' : '330px'; localStorage.setItem('digi_ocr_fold', hide ? '1' : '0'); };
      document.getElementById('ocr-x').onclick = () => fold(document.getElementById('ocr-body').style.display !== 'none');
      fold(localStorage.getItem('digi_ocr_fold') === '1');
      const refresh = async () => {
        try {
          const s = await (await fetch('/api/ocr_status', { cache: 'no-store' })).json();
          // 서버가 새 버전으로 바뀌었으면 화면도 새 버전으로 다시 연다
          if (window.__digiVer && s.version !== window.__digiVer) { location.reload(); return; }
          window.__digiVer = s.version;
          document.getElementById('ocr-state').textContent = `${s.running ? '● 작업 중' : '○ 멈춤'} · 읽은 시험지 ${s.read.toLocaleString()} / ${s.total.toLocaleString()}건`;
          document.getElementById('ocr-mini').textContent = `${s.read.toLocaleString()}/${s.total.toLocaleString()}`;
          document.getElementById('ocr-bar').style.width = (100 * s.read / s.total).toFixed(1) + '%';
          const m = s.merged || {};
          document.getElementById('ocr-merged').textContent = m.descriptive_items_extracted ? `앱 반영: 서술형 ${Number(m.descriptive_items_extracted).toLocaleString()}문항 (${m.ocr_merged_at || ''})` : '';
          document.getElementById('ocr-recent').textContent = (s.recent || []).join('\n');
        } catch (e) {}
      };
      document.getElementById('ocr-merge').onclick = async () => {
        const b = document.getElementById('ocr-merge'); b.disabled = true; b.textContent = '반영 중...';
        try { const r = await (await fetch('/api/ocr_merge', { method: 'POST', headers: { 'X-DIGI': '1' } })).json(); b.textContent = r.ok ? '반영 완료 → 새로 고침' : '실패'; if (r.ok) setTimeout(() => location.reload(), 800); }
        catch (e) { b.textContent = '실패'; }
        setTimeout(() => { b.disabled = false; b.textContent = '결과 반영'; }, 4000);
      };
      refresh(); setInterval(refresh, 10000);
    } catch (e) {}

    // 작업 폴더 DB(진본)를 하나씩 끝까지 불러온 뒤, 분류 진행 상태만 다시 입힌다.
    // (예전 체크포인트의 마스터DB로 OCR 결과를 덮어쓰지 않기 위함)
    try {
      const r = await fetch('/api/load_work_files');
      if (r.ok && typeof window.__digiLoadFile === 'function') {
        const wf = await r.json();
        for (const f of wf.files) {
          await window.__digiLoadFile(new File([f.text], f.name, { type: 'application/json' }), null, { silent: true });
        }
        const n = window.__digiApplyProgress ? window.__digiApplyProgress(cp) : 0; cp = null;
        const banner = document.getElementById('resume-banner');
        if (banner) banner.classList.add('hidden');
        const hint = document.getElementById('workflow-hint-text');
        if (hint) hint.textContent = `작업 폴더(${wf.work_dir})의 최신 DB ${wf.files.length}개를 불러왔습니다` + (n ? ` · 분류 진행 ${n}건 이어서 표시` : '') + '.';
      }
    } catch (e) {}

    // GitHub 최신 버전 확인 → 새 버전이 있으면 화면 위쪽에 업데이트 버튼 표시
    try {
      const vr = await fetch('/api/version');
      if (vr.ok) {
        const v = await vr.json();
        const tag = document.createElement('div');
        tag.style.cssText = 'position:fixed;right:10px;bottom:8px;z-index:9999;font:12px sans-serif;opacity:.65;color:#888';
        tag.textContent = '버전 ' + v.running + (v.error ? ' (업데이트 확인 불가)' : '');
        tag.title = v.error || '';
        document.body.appendChild(tag);
        if (v.update_available) {
          const bar = document.createElement('div');
          bar.id = 'digi-update-bar';
          bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:10000;background:#065f46;color:#fff;padding:10px 16px;font:600 14px sans-serif;display:flex;gap:12px;align-items:center;justify-content:center';
          bar.innerHTML = `새 버전이 있습니다 (현재 ${v.running} → 최신 ${v.remote}) <button id="digi-update-btn" style="background:#fbbf24;color:#111;border:0;border-radius:6px;padding:6px 14px;font-weight:700;cursor:pointer">지금 업데이트</button>`;
          document.body.appendChild(bar);
          document.getElementById('digi-update-btn').onclick = async () => {
            const btn = document.getElementById('digi-update-btn');
            btn.disabled = true; btn.textContent = '업데이트 중...';
            try {
              const ur = await fetch('/api/self_update', { method: 'POST', headers: { 'X-DIGI': '1' } });
              const uj = await ur.json();
              if (!uj.ok) throw new Error(uj.error || '실패');
              bar.firstChild.textContent = `업데이트 완료 (${uj.version}). 잠시 후 새로 고칩니다... `;
              for (let i = 0; i < 20; i++) {
                await new Promise((ok) => setTimeout(ok, 1000));
                try { const t = await fetch('/api/version', { cache: 'no-store' }); if (t.ok && (await t.json()).running === uj.version) break; } catch (e) {}
              }
              location.reload();
            } catch (e) {
              btn.disabled = false; btn.textContent = '다시 시도';
              bar.firstChild.textContent = '업데이트 실패: ' + e.message + ' (인터넷 연결 확인 후 다시 시도) ';
            }
          };
        }
      }
    } catch (e) {}

    let lastSyncedTime = await idbGetKey('latest_saved_at').catch(() => '') || '';
    let syncing = false;
    setInterval(async () => {
      if (syncing) return;
      try {
        const t = await idbGetKey('latest_saved_at');
        if (!t || t === lastSyncedTime) return;
        syncing = true;
        const latest = await idbGetKey('latest_state');
        const resp = await fetch('/api/save_checkpoint', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-DIGI': '1' },
          body: JSON.stringify(latest)
        });
        if (resp.ok) lastSyncedTime = t;
      } catch (e) {} finally { syncing = false; }
    }, 4000);
  });
})();
</script>
"""

WRITE_LOCK = threading.Lock()   # 체크포인트·작업 파일 쓰기는 한 번에 하나씩
MERGE_LOCK = threading.Lock()
PRIVATE_PREFIXES = ("/_chrome_profile", "/_old_version", "/_old_shortcuts", "/.git")

def atomic_write(dest, data):
    """임시 파일에 다 쓴 뒤 바꿔 끼운다: 도중에 꺼져도 원본이 반쪽이 되지 않는다."""
    tmp = dest + ".%d.tmp" % threading.get_ident()
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush(); os.fsync(f.fileno())
    for i in range(20):  # 다른 쪽이 읽는 중이면 잠깐 기다림
        try:
            os.replace(tmp, dest); return
        except PermissionError:
            if i == 19: raise
            time.sleep(0.25)

def prune_backups(root, keep=10):
    try:
        ds = sorted(d for d in os.listdir(root) if d[:2] == "20" and os.path.isdir(os.path.join(root, d)))
        for d in ds[1:-keep]:  # 맨 처음 원본 백업은 늘 남긴다
            shutil.rmtree(os.path.join(root, d), ignore_errors=True)
    except OSError:
        pass

def tail_lines(path, n=4):
    with open(path, "rb") as f:
        f.seek(0, 2); f.seek(max(0, f.tell() - 4096))
        return f.read().decode("utf-8", "replace").splitlines()[-n:]

def read_json_auto(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return json.loads(raw.decode(enc))
        except Exception:
            pass
    return None

class StudioHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=BASE_DIR, **kw)

    def log_message(self, format, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def host_ok(self):
        # 다른 웹사이트가 이 서버를 조작하지 못하게: 주소·출처가 이 앱일 때만 허용
        host = (self.headers.get("Host") or "").lower()
        if host not in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT):
            return False
        origin = self.headers.get("Origin")
        return origin in (None, "null", "http://127.0.0.1:%d" % PORT, "http://localhost:%d" % PORT)

    def do_GET(self):
        parsed = urlparse(self.path)
        if not self.host_ok():
            self.send_error(403); return
        low = parsed.path.lower()
        if low.startswith(PRIVATE_PREFIXES) or low.endswith((".py", ".bat", ".vbs", ".ps1", ".tmp", ".new")):
            self.send_error(404); return
        if parsed.path in ("/", "/DIGI_SYS_EssayDB_Studio.html"):
            html_path = os.path.join(BASE_DIR, "index.html")
            html = open(html_path, "r", encoding="utf-8").read()
            html = html.replace("</body>", LOCAL_BRIDGE_JS + "\n</body>")
            data = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path == "/api/init":
            found_files = {k: os.path.isfile(os.path.join(WORK_DIR, fn)) for k, fn in TARGET_JSONS.items()}
            self.send_json({
                "work_dir": WORK_DIR,
                "has_checkpoint": os.path.isfile(CHECKPOINT_FILE),
                "found_files": found_files
            })
            return

        if parsed.path == "/api/ocr_status":
            ocr_dir = os.path.join(WORK_DIR, "_ocr")
            done = len([f for f in os.listdir(ocr_dir) if f.startswith("HS-") and f.endswith(".json")]) if os.path.isdir(ocr_dir) else 0
            recent = []
            for w in ("_worker0.log", "_worker1.log"):
                lp = os.path.join(ocr_dir, w)
                if os.path.isfile(lp):
                    recent += tail_lines(lp)
            # 작업 기록이 3분 안에 바뀌었으면 작업 중으로 본다 (스캔 1건이 1분 넘게 걸리기도 함)
            logs = [os.path.join(ocr_dir, w) for w in ("_worker0.log", "_worker1.log") if os.path.isfile(os.path.join(ocr_dir, w))]
            running = any(time.time() - os.path.getmtime(l) < 180 for l in logs)
            summary = {}
            try:
                with open(os.path.join(WORK_DIR, TARGET_JSONS["master"]), encoding="utf-8") as mf:
                    head = mf.read(4000)
                import re as _re
                for k in ("hs_unique_exams", "ocr_done_exams", "ocr_exams_with_descriptive", "descriptive_items_extracted", "ocr_merged_at"):
                    m = _re.search(r'"%s":\s*"?([^",\n]+)' % k, head)
                    if m: summary[k] = m.group(1)
            except Exception:
                pass
            total = int(summary.get("hs_unique_exams") or 5708)
            self.send_json({"version": RUNNING_VERSION, "read": done, "total": total, "running": running, "recent": recent, "merged": summary})
            return

        if parsed.path == "/essay_view":
            master = read_json_auto(os.path.join(WORK_DIR, TARGET_JSONS["master"])) or {}
            if not isinstance(master, dict): master = {}
            import html as _h
            rows = []
            for r in master.get("items", []):
                for it in r.get("descriptive_items", []):
                    rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s %s</td><td>%s</td><td>%s쪽</td><td class=t>%s</td><td><a href='/open_pdf?id=%s' target=_blank>원본</a></td></tr>" % tuple(
                        _h.escape(str(x)) for x in (r.get("school", ""), r.get("year", ""), r.get("grade", ""), r.get("semester", ""), r.get("term", ""),
                                                     r.get("subject", ""), it.get("page", ""), str(it.get("text") or "")[:600], quote(str(r.get("exam_id", ""))))))
            page = """<!doctype html><meta charset=utf-8><title>서술형 문항 보기</title>
<style>body{font:14px 'Malgun Gothic',sans-serif;margin:16px;background:#0f1115;color:#e5e7eb}input{padding:8px;width:340px;border-radius:8px;border:1px solid #444;background:#1a1d24;color:#fff}
table{border-collapse:collapse;width:100%%;margin-top:10px}td,th{border-bottom:1px solid #2a2e37;padding:6px;vertical-align:top}th{position:sticky;top:0;background:#1a1d24;text-align:left}
td.t{font-size:12px;color:#cbd5e1;max-width:700px}a{color:#fbbf24}</style>
<h2>서술형 문항 (%d문항, OCR 초벌 · 검수 필요)</h2>
<input id=q placeholder="학교·연도·학년 검색 (예: 배재 2019 고2)" oninput="f()"> <span id=n></span>
<table><thead><tr><th>학교</th><th>연도</th><th>학년</th><th>고사</th><th>과목</th><th>쪽</th><th>문항(OCR)</th><th></th></tr></thead><tbody id=b>%s</tbody></table>
<script>const R=[...document.querySelectorAll('#b tr')];function f(){const w=q.value.trim().split(/ +/).filter(Boolean);let c=0;R.forEach(r=>{const ok=w.every(x=>r.textContent.includes(x));r.style.display=ok?'':'none';if(ok)c++});n.textContent=c+'문항'}f()</script>""" % (len(rows), "".join(rows))
            data = page.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            return

        if parsed.path == "/open_pdf":
            # 시험지 원본 PDF를 기본 프로그램으로 연다 (마스터DB에 있는 경로만)
            eid = parse_qs(parsed.query).get("id", [""])[0]
            master = read_json_auto(os.path.join(WORK_DIR, TARGET_JSONS["master"])) or {}
            if not isinstance(master, dict): master = {}
            path = next((r["file_path"] for r in master.get("items", []) if r.get("exam_id") == eid), None)
            if path and os.path.isfile(path):
                os.startfile(path)
                self.send_json({"ok": True, "opened": path})
            else:
                self.send_json({"ok": False, "error": "원본 파일 없음 (E: 드라이브 연결 확인)"}, 404)
            return

        if parsed.path == "/api/version":
            remote, err = None, None
            try:
                remote = fetch_remote("VERSION", timeout=5).decode("utf-8").strip()
            except Exception as e:
                err = str(e)
            self.send_json({"running": RUNNING_VERSION, "on_disk": read_local_version(), "remote": remote,
                            "update_available": bool(remote) and version_key(remote) > version_key(RUNNING_VERSION),
                            "error": err})
            return

        if parsed.path == "/api/load_work_files":
            # 마지막으로 자동 불러온 시각보다 작업폴더 JSON이 새로우면 다시 불러오게 한다
            stamp_file = os.path.join(WORK_DIR, "_DIGI_SYS_last_autoload.txt")
            try:
                cp_mtime = float(open(stamp_file, encoding="utf-8").read().strip())
            except Exception:
                cp_mtime = 0
            files, newest = [], 0
            for key, fn in TARGET_JSONS.items():
                path = os.path.join(WORK_DIR, fn)
                if os.path.isfile(path):
                    newest = max(newest, os.path.getmtime(path))
                    raw = open(path, "rb").read()
                    text = None
                    for enc in ("utf-8-sig", "cp949"):
                        try:
                            text = raw.decode(enc); break
                        except Exception:
                            pass
                    if text is not None:
                        files.append({"slot": key, "name": fn, "text": text})
            newer = newest > cp_mtime
            if newer and parse_qs(parsed.query).get("mark", ["1"])[0] == "1":
                with open(stamp_file, "w", encoding="utf-8") as sf:
                    sf.write(str(newest))
            self.send_json({"work_dir": WORK_DIR, "files": files,
                            "newer_than_checkpoint": newer, "newest_mtime": newest})
            return

        if parsed.path == "/api/load_checkpoint":
            if os.path.isfile(CHECKPOINT_FILE):
                cp = read_json_auto(CHECKPOINT_FILE)
                if cp is not None:
                    self.send_json(cp)
                    return
            self.send_json({"error": "not_found"}, 404)
            return

        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        # 앱 화면만 보내는 머리글(X-DIGI)이 있어야 함: 다른 사이트의 몰래 보내기 차단
        if not self.host_ok() or (self.headers.get("X-DIGI") != "1" and parsed.path != "/api/shutdown"):
            self.send_error(403); return
        if parsed.path == "/api/save_checkpoint":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                os.makedirs(WORK_DIR, exist_ok=True)
                json.loads(body.decode("utf-8"))  # 깨진 내용은 저장하지 않음
                with WRITE_LOCK:
                    if not getattr(StudioHandler, "_cp_backed_up", False) and os.path.isfile(CHECKPOINT_FILE):
                        shutil.copy2(CHECKPOINT_FILE, CHECKPOINT_FILE[:-5] + ".prev.json")  # 실행마다 첫 저장 전 한 번 보관
                        StudioHandler._cp_backed_up = True
                    atomic_write(CHECKPOINT_FILE, body)
                self.send_json({"ok": True, "path": CHECKPOINT_FILE})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return
        if parsed.path == "/api/ocr_merge":
            if not MERGE_LOCK.acquire(blocking=False):
                self.send_json({"ok": False, "error": "이미 반영 중입니다"}); return
            try:
                r = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), os.path.join(WORK_DIR, "DIGI_SYS_ocr_merge.py")],
                                   capture_output=True, text=True, encoding="utf-8", timeout=600,
                                   env=dict(os.environ, PYTHONIOENCODING="utf-8"), creationflags=0x08000000 if os.name == "nt" else 0)
                self.send_json({"ok": r.returncode == 0, "out": (r.stdout or r.stderr)[-800:]})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            finally:
                MERGE_LOCK.release()
            return

        if parsed.path == "/api/self_update":
            try:
                files, ver = self_update()
                self.send_json({"ok": True, "version": ver, "files": files})
                restart_server(self.server)
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if parsed.path == "/api/shutdown":
            # 런처가 구버전 서버를 끌 때 사용 (127.0.0.1 전용)
            self.send_json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if parsed.path == "/api/save_work_files":
            # body: {"files": [{"name": "...json|csv", "text": "..."}]} -> WORK_DIR 에 덮어쓰기, 기존본은 _backup\시각 폴더로
            try:
                length = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                bdir = os.path.join(WORK_DIR, "_backup", stamp)
                saved = []
                with WRITE_LOCK:
                    for f in payload.get("files", []):
                        name = os.path.basename(str(f.get("name", "")))
                        text = f.get("text")
                        if not name or os.path.splitext(name)[1].lower() not in (".json", ".csv") or not isinstance(text, str):
                            continue
                        text = text.lstrip("\ufeff")
                        if name.lower().endswith(".json"):
                            json.loads(text)  # 깨진 JSON 은 저장 거부
                        dest = os.path.join(WORK_DIR, name)
                        if os.path.isfile(dest):
                            os.makedirs(bdir, exist_ok=True)
                            shutil.copy2(dest, os.path.join(bdir, name))
                        data = (("\ufeff" + text) if name.lower().endswith(".csv") else text).encode("utf-8")
                        atomic_write(dest, data)
                        saved.append(dest)
                    prune_backups(os.path.join(WORK_DIR, "_backup"))
                self.send_json({"ok": True, "saved": saved, "backup_dir": bdir if os.path.isdir(bdir) else None})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return
        self.send_json({"error": "unknown"}, 404)

def wait_for_free_port(seconds=15):
    import socket
    for _ in range(seconds * 4):
        with socket.socket() as sk:
            try:
                sk.bind(("127.0.0.1", PORT)); return
            except OSError:
                time.sleep(0.25)

if __name__ == "__main__":
    if "--wait-port" in sys.argv:
        wait_for_free_port()
    print(f"DIGI_SYS EssayDB Studio Local Server v{RUNNING_VERSION}")
    print(f"Work folder: {WORK_DIR}")
    print(f"URL: http://127.0.0.1:{PORT}")
    # 다중 접속 서버: 브라우저가 연결을 붙잡고 있어도 다른 요청이 막히지 않는다
    http.server.ThreadingHTTPServer.daemon_threads = True
    # Windows에서 주소 재사용을 켜면 구버전 서버와 새 서버가 같은 포트를 동시에 잡을 수 있어 끈다
    http.server.ThreadingHTTPServer.allow_reuse_address = (os.name != "nt")
    try:
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler)
    except OSError as e:
        # pythonw 는 화면이 없으므로 실패 이유를 파일에 남긴다
        with open(os.path.join(BASE_DIR, "_server_error.log"), "a", encoding="utf-8") as lf:
            lf.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} 포트 {PORT} 사용 불가: {e}\n")
        sys.exit(1)
    with httpd:
        if "--no-browser" not in sys.argv:
            threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
