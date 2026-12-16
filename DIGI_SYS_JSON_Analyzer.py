import csv, json, os, sys
from collections import Counter

def load_json_auto(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return json.loads(raw.decode(enc)), enc
        except Exception:
            pass
    raise ValueError(f"Cannot decode JSON: {path}")

def extract_records(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("items", "data", "records", "questions", "list", "db", "files"):
            if isinstance(data.get(k), list):
                return data[k]
        out = []
        for k, v in data.items():
            if isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and not item.get("school"):
                        item = {"school": k, **item}
                    out.append(item)
        return out if out else [data]
    return []

def analyze_file(path):
    data, enc = load_json_auto(path)
    recs = extract_records(data)
    schools, types = Counter(), Counter()
    seen, dupes, missing = set(), 0, 0
    for r in recs:
        if isinstance(r, str):
            key = r.lower().strip()
            ext = os.path.splitext(r)[1].lower() or "path"
            types[ext] += 1
        elif isinstance(r, dict):
            s = r.get("school") or r.get("학교") or r.get("학교명") or ""
            t = r.get("type") or r.get("유형") or r.get("문항유형") or ""
            fp = r.get("file_path") or r.get("filePath") or r.get("path") or r.get("file") or ""
            key = (str(fp) or f"{s}|{r.get('question') or r.get('title') or ''}").lower().strip()
            if s: schools[s] += 1
            if t: types[t] += 1
            if not s or not t: missing += 1
        else:
            key = ""
        if key:
            if key in seen: dupes += 1
            else: seen.add(key)

    print("=" * 60)
    print(f"File: {os.path.basename(path)} ({enc})")
    print(f"Total records: {len(recs):,} | Schools: {len(schools):,} | Types: {len(types):,}")
    print(f"Duplicates: {dupes:,} | Missing school/type: {missing:,}")
    if schools:
        print("Top 5 Schools:", schools.most_common(5))
    if types:
        print("Top 5 Types:", types.most_common(5))

if __name__ == "__main__":
    targets = sys.argv[1:] if len(sys.argv) > 1 else [r"D:\DIGI_SYS_학교별_서술형DB"]
    for t in targets:
        if os.path.isdir(t):
            for fn in sorted(os.listdir(t)):
                if fn.lower().endswith(".json"):
                    analyze_file(os.path.join(t, fn))
        elif os.path.isfile(t):
            analyze_file(t)
        else:
            print("Not found:", t)
    input("\nPress Enter to exit...")
