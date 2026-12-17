import datetime
import http.server
import shutil
import json
import os
import socketserver
import threading
import webbrowser
from urllib.parse import parse_qs, urlparse

PORT = 8765
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Auto-detect work directory: prefer D:\DIGI_SYS_학교별_서술형DB if exists, else BASE_DIR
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
        if (wf.newer_than_checkpoint) {
          for (const f of wf.files) {
            window.__digiLoadFile(new File([f.text], f.name, { type: 'application/json' }));
            await new Promise((ok) => setTimeout(ok, 700));
          }
          const hint = document.getElementById('workflow-hint-text');
          if (hint) hint.textContent = `작업 폴더(${wf.work_dir})의 최신 DB ${wf.files.length}개를 자동으로 불러왔습니다.`;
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
                            "newer_than_checkpoint": newer})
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

if __name__ == "__main__":
    print(f"DIGI_SYS EssayDB Studio Local Server (save_work_files 지원)")
    print(f"Work folder: {WORK_DIR}")
    print(f"URL: http://127.0.0.1:{PORT}")
    # 다중 접속 서버: 브라우저가 연결을 붙잡고 있어도 다른 요청이 막히지 않는다
    http.server.ThreadingHTTPServer.daemon_threads = True
    with http.server.ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler) as httpd:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
