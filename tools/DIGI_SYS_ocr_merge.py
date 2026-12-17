# -*- coding: utf-8 -*-
"""_ocr 결과에서 서술형 문항을 찾아 마스터DB(items[].descriptive_items)와 CSV에 반영한다.
OCR이 진행 중일 때도 몇 번이든 다시 실행해도 된다(매번 처음부터 다시 계산). 기존 마스터DB는 _backup 에 보관."""
import csv, datetime, glob, json, os, re, shutil, time

BASE = r"D:\DIGI_SYS_학교별_서술형DB"
OCR = os.path.join(BASE, "_ocr")
MASTER = os.path.join(BASE, "DIGI_SYS_전체학교_서술형_마스터DB.json")

# OCR 이 '서술형'을 '서술협·서출형·서*홀' 등으로 잘못 읽는 경우까지 잡는다
# 문항 표시로 인정하려면 대괄호 안이거나 뒤에 번호가 있어야 한다 (본문 속 '서술하시오' 오인 방지)
_K = r"(?:서\s*[술출솔답]\s*[형협헝혐험원월젤팅]?|주\s*관\s*식)"
START = re.compile(r"(\[\s*" + _K + r"\s*\d{0,2}\s*[^\]\n]{0,4}\]|" + _K + r"\s*\d{1,2}\s*[\.\)번]?)")
ASK = re.compile(r"(쓰\s*시\s*\S|(?:답|서술|완성|요약|배열|영작)\s*하\s*시\s*\S|영작하|고쳐\s*쓰)")
USER_EDITED = lambda it: it.get("quality") not in (None, "", "OCR 초벌(검수 필요)")

def split_items(page_no, text):
    """'[서술형 n]' 표시를 기준으로 자르고, 표시가 없으면 '~쓰시오' 문장으로 자른다."""
    out = []
    marks = list(START.finditer(text))
    if marks:
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            block = text[m.start():end].strip()
            if len(block) > 15:
                out.append(dict(page=page_no, marker=m.group(1).strip(), text=block[:2500]))
    else:
        last = -10**9
        for m in ASK.finditer(text):
            if m.start() - last < 400:   # 한 문항 안의 지시어 여러 개는 하나로
                continue
            last = m.start()
            s = max(0, text.rfind("\n", 0, max(0, m.start() - 120)))
            out.append(dict(page=page_no, marker="(지시문: " + m.group(1) + ")", text=text[s:m.end() + 600].strip()[:2500]))
    return out

def main():
    master = json.load(open(MASTER, encoding="utf-8"))
    by_id = {r["exam_id"]: r for r in master["items"]}
    norm = lambda x: os.path.normcase(os.path.normpath(x or ""))
    by_path = {}
    for r in master["items"]:
        for x in [r["file_path"]] + r.get("duplicate_paths", []):
            by_path.setdefault(norm(x), r)
    kept = {}  # 사람이 고친 문항이 있는 시험지는 OCR 로 덮어쓰지 않는다
    for r in master["items"]:  # 매번 처음 상태에서 다시 계산
        if any(USER_EDITED(it) for it in r.get("descriptive_items", [])):
            kept[r["exam_id"]] = r["descriptive_items"]
        r.update(descriptive_items=[], ocr_status="대기(스캔본)", ocr_pages=[], title=r["file_name"])
    done = found = 0
    for f in glob.glob(os.path.join(OCR, "HS-*.json")):
        try:
            rec = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        # 시험ID 는 목록을 다시 만들면 바뀔 수 있으므로 원본 경로로 맞춘다
        r = by_path.get(norm(rec.get("file_path")))
        if not r:
            continue
        done += 1
        items = []
        for p, t in sorted(rec.get("pages", {}).items(), key=lambda kv: int(kv[0])):
            items += split_items(int(p), t)
        for i, it in enumerate(items, 1):
            it["item_id"] = f'{r["exam_id"]}-D{i:02d}'
            it["quality"] = "OCR 초벌(검수 필요)"
        if r["exam_id"] in kept:
            items = kept[r["exam_id"]]
        r["descriptive_items"] = items
        r["ocr_status"] = "오류: " + rec["error"] if rec.get("error") else ("완료(서술형 %d)" % len(items) if items else "완료(서술형 못 찾음)")
        r["ocr_pages"] = sorted(int(p) for p in rec.get("pages", {}))
        r["title"] = ("[서술형 %d] " % len(items) if items else "[서술형 없음] ") + r["file_name"]  # 앱 목록에 바로 보이게
        found += 1 if items else 0
    s = master["summary"]
    s["ocr_done_exams"] = done
    s["ocr_exams_with_descriptive"] = found
    s["descriptive_items_extracted"] = sum(len(r.get("descriptive_items", [])) for r in master["items"])
    s["ocr_merged_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    broot = os.path.join(BASE, "_backup")
    bdir = os.path.join(broot, "ocr_merge_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(MASTER, bdir)
    for old in sorted(d for d in os.listdir(broot) if d.startswith("ocr_merge_"))[:-10]:  # 최근 10개만 보관
        shutil.rmtree(os.path.join(broot, old), ignore_errors=True)
    tmp = MASTER + ".%d.tmp" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as fo:
        json.dump(master, fo, ensure_ascii=False, indent=1)
    for i in range(20):  # 앱이 파일을 읽는 중이면 잠깐 기다렸다 다시 시도
        try:
            os.replace(tmp, MASTER); break
        except PermissionError:
            if i == 19: raise
            time.sleep(0.5)

    with open(os.path.join(BASE, "DIGI_SYS_서술형문항_목록.csv"), "w", encoding="utf-8-sig", newline="") as fo:
        w = csv.writer(fo)
        w.writerow(["문항ID", "학교", "지역", "연도", "학년", "학기", "고사", "과목", "쪽", "표시", "OCR 본문(초벌)", "파일경로"])
        for r in master["items"]:
            for it in r.get("descriptive_items", []):
                w.writerow([it["item_id"], r["school"], r["region"], r["year"], r["grade"], r["semester"], r["term"],
                            r["subject"], it["page"], it["marker"], it["text"].replace("\n", " "), r["file_path"]])
    print(json.dumps({k: s[k] for k in ("hs_unique_exams", "ocr_done_exams", "ocr_exams_with_descriptive", "descriptive_items_extracted")}, ensure_ascii=False))

if __name__ == "__main__":
    main()
