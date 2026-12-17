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
from urllib.parse import parse_qs, urlparse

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
    names = [os.path.basename(n) for n in manifest.get("files", []) if n]
    downloaded = {n: fetch_remote(n, timeout=30) for n in names}   # 전부 받은 뒤에만 덮어쓴다
    old_dir = os.path.join(BASE_DIR, "_old_version")
    os.makedirs(old_dir, exist_ok=True)
    for n, data in downloaded.items():
        dest = os.path.join(BASE_DIR, n)
        if os.path.isfile(dest):
            shutil.copy2(dest, os.path.join(old_dir, n))
        tmp = dest + ".new"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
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
  function openStudioIdb() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open('DIGI_SYS_Studio_DB', 1);
      req.onupgradeneeded = (e) => {
        const db = e.target.result;
        if (!db.objectStoreNames.contains('kv_store')) db.createObjectStore('kv_store');
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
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
    try {
      const res = await fetch('/api/init');
      if (res.ok) {
        const info = await res.json();
        const hint = document.getElementById('workflow-hint-text');
        if (hint) hint.textContent = `로컬 작업 폴더 연결됨: ${info.work_dir} (디스크 자동 저장 · 언제든 이어하기)`;
        if (info.has_checkpoint) {
          const existing = await idbGetKey('latest_state').catch(() => null);
          const cpRes = await fetch('/api/load_checkpoint');
          if (cpRes.ok) {
            const cp = await cpRes.json();
            if (cp && typeof cp === 'object' && (!existing || (cp.lastSavedAt || '') >= (existing.lastSavedAt || ''))) {
              await idbPutKey('latest_state', cp);
              const banner = document.getElementById('resume-banner');
              const rText = document.getElementById('resume-info-text');
              if (banner && rText) {
                const totalUn = (cp.unclassified || []).length;
                const doneUn = (cp.unclassified || []).filter((x) => x._status !== 'pending').length;
                rText.textContent = `디스크 체크포인트(${cp.lastSavedAt || '저장됨'}) · 미분류 ${doneUn}/${totalUn}건 · 마스터 ${(cp.masterDb || []).length}건`;
                banner.classList.remove('hidden');
              }
            }
          }
        }
      }
    } catch (e) {}

    // 작업폴더 JSON이 체크포인트보다 새로우면 파일창 없이 바로 불러온다
    try {
      const r = await fetch('/api/load_work_files');
      if (r.ok && typeof window.__digiLoadFile === 'function') {
        const wf = await r.json();
        // 창(브라우저)마다 마지막으로 불러온 파일 시각을 기억해, 파일이 바뀌었으면 다시 불러온다
        if (String(wf.newest_mtime) !== localStorage.getItem('digi_work_mtime')) {
          for (const f of wf.files) {
            window.__digiLoadFile(new File([f.text], f.name, { type: 'application/json' }));
            await new Promise((ok) => setTimeout(ok, 700));
          }
          localStorage.setItem('digi_work_mtime', String(wf.newest_mtime));
          const hint = document.getElementById('workflow-hint-text');
          if (hint) hint.textContent = `작업 폴더(${wf.work_dir})의 최신 DB ${wf.files.length}개를 자동으로 불러왔습니다.`;
        }
      }
    } catch (e) {}

    // GitHub 최신 버전 확인 → 새 버전이 있으면 화면 위쪽에 업데이트 버튼 표시
    try {
      const vr = await fetch('/api/version');
      if (vr.ok) {
        const v = await vr.json();
        const tag = document.createElement('div');
        tag.style.cssText = 'position:fixed;right:10px;bottom:8px;z-index:9999;font:12px sans-serif;opacity:.65;color:#888';
        tag.textContent = '버전 ' + v.running;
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
              const ur = await fetch('/api/self_update', { method: 'POST' });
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

    let lastSyncedTime = '';
    setInterval(async () => {
      try {
        const latest = await idbGetKey('latest_state');
        if (latest && latest.lastSavedAt && latest.lastSavedAt !== lastSyncedTime) {
          const resp = await fetch('/api/save_checkpoint', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(latest)
          });
          if (resp.ok) lastSyncedTime = latest.lastSavedAt;
        }
      } catch (e) {}
    }, 4000);
  });
})();
</script>
"""

def read_json_auto(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return json.loads(raw.decode(enc))
        except Exception:
            pass
    return None

class StudioHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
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
        if parsed.path == "/api/save_checkpoint":
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                os.makedirs(WORK_DIR, exist_ok=True)
                with open(CHECKPOINT_FILE, "wb") as f:
                    f.write(body)
                self.send_json({"ok": True, "path": CHECKPOINT_FILE})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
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
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                bdir = os.path.join(WORK_DIR, "_backup", stamp)
                saved = []
                for f in payload.get("files", []):
                    name = os.path.basename(str(f.get("name", "")))
                    if not name or os.path.splitext(name)[1].lower() not in (".json", ".csv"):
                        continue
                    dest = os.path.join(WORK_DIR, name)
                    if os.path.isfile(dest):
                        os.makedirs(bdir, exist_ok=True)
                        shutil.copy2(dest, os.path.join(bdir, name))
                    with open(dest, "w", encoding="utf-8-sig" if name.lower().endswith(".csv") else "utf-8", newline="") as out:
                        out.write(str(f.get("text", "")).lstrip("\ufeff"))
                    saved.append(dest)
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
    with http.server.ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler) as httpd:
        if "--no-browser" not in sys.argv:
            threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
