# -*- coding: utf-8 -*-
"""스캔 파일목록(파일명)으로 학교별 시험지 마스터 카탈로그를 만든다. 원본 JSON은 _backup 에 보관."""
import json, os, re, csv, shutil, collections, datetime, sys

BASE = r"D:\DIGI_SYS_학교별_서술형DB"
NOW = datetime.datetime.now()
STAMP = NOW.strftime("%Y%m%d_%H%M%S")

def load(name):
    with open(os.path.join(BASE, name), encoding="utf-8-sig") as f:
        return json.load(f)

files = [p.replace("\\\\", "\\") for p in load("_DIGI_SYS_스캔대상_파일목록.json")["files"]]

SCHOOL = r"([가-힣A-Za-z0-9]+?(?:고등학교|여자고|여고|고교))"
P1 = re.compile(r"^(?:\[(\d{4})년\s*(기출|예상)\]\s*)?" + SCHOOL + r"\s*(?:\(([^)]*)\))?\s*(\d)-(\d)\s*(중간|기말)\s*(.*?)\s*족보")
P2 = re.compile(r"^\[([가-힣]+)\]\s*" + SCHOOL + r"_(.+?)_(\d{4})_(?:(\d)학년|학년(\d))_(\d)학기\s*(중간|기말)")
P3 = re.compile(r"^(?:\[\d+\])?" + SCHOOL + r"_(\d{4})년_(\d)학년_(\d)학기\s*(중간|기말)_(.+?)_")
GEN = re.compile(SCHOOL)

def parse(name):
    from urllib.parse import unquote
    name = unquote(name)
    m = P1.search(name)
    if m:
        y, kind, sch, reg, g, s, t, rest = m.groups()
        reg = reg or ""; y = y or "연도미상"
        if kind == "예상": return None
        track = ""
        for tr in ("인문계", "자연계", "공통"):
            if rest.startswith(tr):
                track, rest = tr, rest[len(tr):].strip()
        return dict(year=y, school=sch, region=reg.strip(), grade="고" + g, semester=s + "학기",
                    term=t, track=track, subject=rest.strip() or "영어")
    m = P2.search(name)
    if m:
        reg, sch, subj, y, g1, g2, s, t = m.groups()
        return dict(year=y, school=sch, region=reg, grade="고" + (g1 or g2), semester=s + "학기",
                    term=t, track="", subject=subj)
    m = P3.search(name)
    if m:
        sch, y, g, s, t, subj = m.groups()
        return dict(year=y, school=sch, region="", grade="고" + g, semester=s + "학기",
                    term=t, track="", subject=subj)
    return None

def category(path, name):
    low = path.lower()
    if re.search(r"공무원|경찰|소방|9급|7급|형사소송|행정법", path): return "공무원·경찰"
    if "편입" in path: return "편입"
    if re.search(r"토익|toeic|토플|toefl|텝스|teps", low): return "토익·토플·텝스"
    if re.search(r"중학교|중[123]", name): return "중학교"
    if re.search(r"모의고사|학력평가|모평|모의", name): return "모의고사"
    if re.search(r"수능|EBS|수특|수완", name): return "수능·EBS"
    if re.search(r"중간|기말", name) and GEN.search(name): return "고교내신(파일명 형식 다름)"
    return "기타"

import unicodedata
PROV = [("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"), ("광주", "광주"), ("대전", "대전"),
        ("울산", "울산"), ("세종", "세종"), ("경기", "경기"), ("강원", "강원"), ("충북", "충북"), ("충청북", "충북"),
        ("충남", "충남"), ("충청남", "충남"), ("전북", "전북"), ("전라북", "전북"), ("전남", "전남"), ("전라남", "전남"),
        ("경북", "경북"), ("경상북", "경북"), ("경남", "경남"), ("경상남", "경남"), ("제주", "제주")]
def prov(region):
    r = (region or "").strip()
    for k, v in PROV:
        if r.startswith(k): return v
    return ""
def subj_key(s):
    s = re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or ""))
    return re.sub(r"(?<=[가-힣])2$", "II", re.sub(r"(?<=[가-힣])1$", "I", s))

# 1차: 학교 이름별로 나온 지역(도)을 모은다 → 지역 없는 파일은 그 학교 지역이 하나뿐일 때만 그 지역으로 본다
parsed = []
school_provs = collections.defaultdict(set)
for p in files:
    name = os.path.basename(p)
    info = parse(name)
    if info and not re.search(r"공무원|편입", p):
        if prov(info["region"]): school_provs[info["school"]].add(prov(info["region"]))
    parsed.append((p, name, info))

exams = {}            # key -> record
others = []
for p, name, info in parsed:
    if info and not re.search(r"공무원|편입", p):
        pv = prov(info["region"])
        if not pv and len(school_provs[info["school"]]) == 1:
            pv = next(iter(school_provs[info["school"]]))
        info["province"] = pv
        key = (info["school"], pv, info["year"], info["grade"], info["semester"], info["term"],
               info["track"] or "공통", subj_key(info["subject"]))
        rec = exams.get(key)
        if rec is None:
            rec = dict(info, exam_id="", file_name=name, file_path=p, ext=os.path.splitext(name)[1].lower(),
                       duplicate_paths=[])
            exams[key] = rec
        else:
            rec["duplicate_paths"].append(p)
            if not rec["region"] and info["region"]: rec["region"] = info["region"]
    else:
        others.append(dict(category=category(p, name), file_name=name, file_path=p,
                           ext=os.path.splitext(name)[1].lower()))

# 기타 자료 중 같은 파일명·크기 중복 표시
seen = {}
for o in others:
    try: sz = os.path.getsize(o["file_path"])
    except OSError: sz = -1
    k = (o["file_name"].lower(), sz)
    o["size"] = sz
    o["duplicate_of"] = seen.get(k, "")
    seen.setdefault(k, o["file_path"])

ex_list = sorted(exams.values(), key=lambda r: (r["school"], r.get("province", ""), r["year"], r["grade"], r["semester"], r["term"] == "기말", r["subject"]))
# 시험ID 유지: 예전 목록에서 같은 대표 파일을 쓰던 시험지는 그 번호를 그대로 쓴다 (문자인식 결과가 번호로 저장되어 있음)
old_ids = {}
try:
    for r in load("DIGI_SYS_전체학교_서술형_마스터DB.json").get("items", []):
        old_ids[os.path.normcase(r["file_path"])] = r["exam_id"]
except Exception:
    pass
used = set()
for r in ex_list:
    oid = old_ids.get(os.path.normcase(r["file_path"]))
    if oid and oid not in used:
        r["exam_id"] = oid; used.add(oid)
next_no = max([int(i[3:]) for i in used] + [0]) + 1
for r in ex_list:
    if not r["exam_id"]:
        r["exam_id"] = "HS-%05d" % next_no; next_no += 1
for r in ex_list:
    r["duplicate_count"] = len(r["duplicate_paths"])
    try:
        a = os.path.getsize(r["file_path"])
        r["variant_files"] = [d for d in r["duplicate_paths"] if os.path.getsize(d) != a]
    except OSError:
        r["variant_files"] = []
    r["ocr_status"] = "대기(스캔본)" if r["ext"] == ".pdf" else "대기"
    r["descriptive_items"] = []

schools = collections.OrderedDict()
multi = {k for k, v in school_provs.items() if len(v) > 1}
for r in ex_list:
    skey = r["school"] + (" (%s)" % r["province"] if r["school"] in multi and r["province"] else "")
    s = schools.setdefault(skey, dict(school_name=r["school"], region=r["region"], exam_count=0, years=set(), exams=[]))
    s["exam_count"] += 1
    if not s["region"]: s["region"] = r["region"]
    s["years"].add(r["year"])
    s["exams"].append(r)
for s in schools.values():
    s["years"] = sorted(s["years"])

# 기존 DB 의 비고교·중복 문항 분리
old_items = []
for fn in ("DIGI_SYS_미분류학교_서술형DB.json", "DIGI_SYS_유형별모의고_서술형DB.json"):
    d = load(fn)
    if "items" not in d:  # 이미 재구성된 파일이면 최초 백업본에서 원래 문항을 읽는다
        bk = sorted(os.listdir(os.path.join(BASE, "_backup")))[0]
        with open(os.path.join(BASE, "_backup", bk, fn), encoding="utf-8-sig") as f: d = json.load(f)
    old_items += d["items"]
excluded_old = []
for it in old_items:
    excluded_old.append(dict(source_file=it.get("source_file"), source_path=it.get("source_path"),
                             reason=category(it.get("source_path", ""), it.get("source_file", "")) + " 자료(고교 내신 아님)",
                             item=it))

# ---------- 백업 ----------
bdir = os.path.join(BASE, "_backup", STAMP)
os.makedirs(bdir, exist_ok=True)
for fn in os.listdir(BASE):  # 큰 체크포인트·스캔 목록은 백업 생략 (원본은 그대로 남음)
    if (fn.endswith(".json") or fn.endswith(".csv")) and "checkpoint" not in fn and "스캔대상" not in fn:
        shutil.copy2(os.path.join(BASE, fn), bdir)

cat_counts = collections.Counter(o["category"] for o in others)
summary = dict(
    generated_at=NOW.strftime("%Y-%m-%d %H:%M:%S"),
    scanned_files=len(files),
    hs_exam_files=sum(1 + len(r["duplicate_paths"]) for r in ex_list),
    hs_unique_exams=len(ex_list),
    hs_duplicate_files=sum(len(r["duplicate_paths"]) for r in ex_list),
    hs_schools=len(schools),
    by_year=dict(sorted(collections.Counter(r["year"] for r in ex_list).items())),
    by_grade=dict(sorted(collections.Counter(r["grade"] for r in ex_list).items())),
    other_files_by_category=dict(cat_counts.most_common()),
    descriptive_items_extracted=0,
    note="고교 내신 족보 PDF는 스캔 이미지라 서술형 문항 본문은 OCR 단계에서 채워진다.",
)

for r in ex_list:  # 웹 스튜디오가 바로 읽는 공통 필드
    r["exam"] = r["semester"] + " " + r["term"]
    r["type"] = r["subject"]
    r["title"] = r["file_name"]
school_index = {k: dict(school_name=v["school_name"], region=v["region"], exam_count=v["exam_count"],
                        years=v["years"], exam_ids=[e["exam_id"] for e in v["exams"]]) for k, v in schools.items()}
master = dict(schema_version="DIGI-SYS-V5.0", summary=summary, schools=school_index, items=ex_list)
def dump(name, obj):
    dest = os.path.join(BASE, name); tmp = dest + ".build.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, dest)

dump("DIGI_SYS_전체학교_서술형_마스터DB.json", master)
dump("DIGI_SYS_미분류학교_서술형DB.json", dict(schema_version="DIGI-SYS-V5.0", generated_at=summary["generated_at"],
     note="고교 내신이 아닌 자료와 형식이 다른 파일", files=others,
     excluded_old_items=excluded_old))
dump("DIGI_SYS_유형별모의고_서술형DB.json", dict(schema_version="DIGI-SYS-V5.0", generated_at=summary["generated_at"],
     files=[o for o in others if o["category"] in ("모의고사", "수능·EBS")]))

for r in ex_list: r["variant_count"] = len(r["variant_files"])
cols = ["exam_id", "school", "region", "year", "grade", "semester", "term", "track", "subject",
        "duplicate_count", "variant_count", "ocr_status", "file_name", "file_path"]
with open(os.path.join(BASE, "DIGI_SYS_학교별_시험지목록.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["시험ID", "학교", "지역", "연도", "학년", "학기", "고사", "계열", "과목", "중복파일수", "다른판본수", "OCR상태", "파일명", "경로"])
    for r in ex_list: w.writerow([r[c] for c in cols])
with open(os.path.join(BASE, "DIGI_SYS_학교별_요약.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["학교", "지역", "시험지수", "연도"])
    for s in schools.values(): w.writerow([s["school_name"], s["region"], s["exam_count"], ",".join(s["years"])])
with open(os.path.join(BASE, "DIGI_SYS_고교외_자료목록.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f); w.writerow(["분류", "파일명", "중복원본", "경로"])
    for o in sorted(others, key=lambda o: o["category"]): w.writerow([o["category"], o["file_name"], o["duplicate_of"], o["file_path"]])

print(json.dumps(summary, ensure_ascii=False, indent=1))
print("backup:", bdir)
