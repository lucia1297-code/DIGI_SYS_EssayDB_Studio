# -*- coding: utf-8 -*-
"""_ocr 결과에서 서술형 문항을 찾아 마스터DB(items[].descriptive_items)와 CSV에 반영한다.
OCR이 진행 중일 때도 몇 번이든 다시 실행해도 된다(매번 처음부터 다시 계산). 기존 마스터DB는 _backup 에 보관."""
import csv, datetime, glob, json, os, re, shutil

BASE = r"D:\DIGI_SYS_학교별_서술형DB"
OCR = os.path.join(BASE, "_ocr")
MASTER = os.path.join(BASE, "DIGI_SYS_전체학교_서술형_마스터DB.json")

# OCR 이 '서술형'을 '서술협·서출형·서*홀' 등으로 잘못 읽는 경우까지 잡는다
START = re.compile(r"(\[?\s*(?:서\s*[술출솔][형협헝혐]?|서\s*답\s*형|주\s*관\s*식)\s*[^\]\n]{0,6}\]?)")
ASK = re.compile(r"(쓰시오|쓰시호|쓰시모|답하시오|답하시호|영작하|완성하|배열하|고쳐 쓰|요약하|서술하)")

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
    for r in master["items"]:  # 매번 처음 상태에서 다시 계산
        r.update(descriptive_items=[], ocr_status="대기(스캔본)", ocr_pages=[], title=r["file_name"])
    done = found = 0
    for f in glob.glob(os.path.join(OCR, "HS-*.json")):
        try:
            rec = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        r = by_id.get(rec.get("exam_id"))
        if not r:
            continue
        done += 1
        items = []
        for p, t in sorted(rec.get("pages", {}).items(), key=lambda kv: int(kv[0])):
            items += split_items(int(p), t)
        for i, it in enumerate(items, 1):
            it["item_id"] = f'{r["exam_id"]}-D{i:02d}'
            it["quality"] = "OCR 초벌(검수 필요)"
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

    bdir = os.path.join(BASE, "_backup", "ocr_merge_latest")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(MASTER, bdir)
    tmp = MASTER + ".tmp"
    json.dump(master, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, MASTER)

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
