# -*- coding: utf-8 -*-
"""스캔 시험지 문자인식(Windows 내장 OCR, 한국어).
- 서술형은 보통 뒤쪽에 있으므로 기본은 각 시험지의 마지막 2쪽만 읽는다 (--pages all 이면 전 쪽).
- 결과는 _ocr\\<시험ID>.json 으로 한 건씩 저장 → 끊겨도 다시 실행하면 이어서 한다.
- 컴퓨터가 느려지지 않도록 낮은 우선순위로 돈다.
사용: python DIGI_SYS_ocr_worker.py --worker 0 --workers 2 [--limit 20] [--pages 2|all]
"""
import argparse, asyncio, ctypes, json, os, sys, time
import fitz, numpy as np
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
from winrt.windows.storage.streams import DataWriter

BASE = r"D:\DIGI_SYS_학교별_서술형DB"
OUT = os.path.join(BASE, "_ocr")

ap = argparse.ArgumentParser()
ap.add_argument("--worker", type=int, default=0)
ap.add_argument("--workers", type=int, default=1)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--pages", default="3")
ap.add_argument("--dpi", type=int, default=72)
args = ap.parse_args()

if os.name == "nt":  # BELOW_NORMAL_PRIORITY_CLASS
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)

os.makedirs(OUT, exist_ok=True)
engine = OcrEngine.try_create_from_language(Language("ko"))

async def ocr_page(page):
    pix = page.get_pixmap(dpi=args.dpi, colorspace=fitz.csGRAY)
    g = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.stride)[:, :pix.w]
    bgra = np.dstack([g, g, g, np.full_like(g, 255)]).tobytes()
    w = DataWriter(); w.write_bytes(bgra)
    bmp = SoftwareBitmap.create_copy_from_buffer(w.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                 pix.width, pix.height, BitmapAlphaMode.PREMULTIPLIED)
    res = await engine.recognize_async(bmp)
    return "\n".join(l.text for l in res.lines)

async def main():
    master = json.load(open(os.path.join(BASE, "DIGI_SYS_전체학교_서술형_마스터DB.json"), encoding="utf-8"))
    items = sorted(master["items"], key=lambda r: (r["year"], r["exam_id"]), reverse=True)  # 최근 연도부터
    mine = [r for i, r in enumerate(items) if i % args.workers == args.worker]
    done = n = 0
    t_start = time.time()
    log = open(os.path.join(OUT, f"_worker{args.worker}.log"), "a", encoding="utf-8")
    for r in mine:
        dest = os.path.join(OUT, r["exam_id"] + ".json")
        if os.path.exists(dest):
            continue
        if args.limit and n >= args.limit:
            break
        t0 = time.time()
        if not os.path.exists(r["file_path"]):  # E: 드라이브가 빠지면 기록하지 않고 멈춤 (다시 꽂고 실행하면 이어감)
            log.write(f"{time.strftime('%H:%M:%S')} 원본 없음, 중단: {r['file_path']}\n"); break
        rec = dict(exam_id=r["exam_id"], file_path=r["file_path"], dpi=args.dpi, pages={})
        try:
            doc = fitz.open(r["file_path"])
            pc = doc.page_count
            rec["page_count"] = pc
            idx = range(pc) if args.pages == "all" else range(max(0, pc - int(args.pages)), pc)
            for p in idx:
                text = doc[p].get_text().strip()          # 글자가 들어 있는 PDF면 OCR 생략
                rec["pages"][str(p + 1)] = text if len(text) > 200 else await ocr_page(doc[p])
        except Exception as e:
            rec["error"] = str(e)
        tmp = dest + ".tmp"
        json.dump(rec, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, dest)
        n += 1
        log.write(f"{time.strftime('%H:%M:%S')} {r['exam_id']} {len(rec['pages'])}p {time.time()-t0:.1f}s\n"); log.flush()
    log.write(f"done {n} exams in {time.time()-t_start:.0f}s\n"); log.close()

asyncio.run(main())

