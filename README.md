# DIGI_SYS EssayDB Studio

서술형 DB 분류 · 스캔목록 대조 · JSON 정밀 분석 · 디스크 자동 저장(체크포인트) 통합 스튜디오

## 실행 방법
- **GitHub Pages (웹):** `Settings -> Pages -> Source: GitHub Actions` 활성화 시 브라우저 주소로 바로 실행됩니다.
- **로컬 디스크 연동 실행:** 바탕화면 `DIGI_SYS EssayDB Studio` 아이콘(또는 `Start_DIGI_SYS_Studio_Local.bat`). 구버전 서버가 떠 있으면 자동으로 끄고 최신 서버(`http://127.0.0.1:8765`)를 켭니다. 작업 폴더는 `D:\DIGI_SYS_학교별_서술형DB`.
- **업데이트:** 앱을 열 때 GitHub `main`의 `VERSION`과 비교해 새 버전이 있으면 화면 위쪽에 **[지금 업데이트]** 버튼이 뜹니다. 누르면 `update_manifest.json`에 적힌 파일을 받아 덮어쓰고(이전본은 `_old_version`), 서버를 다시 켜고 화면을 새로 고칩니다.
- **새 버전 배포(개발):** 파일 수정 → `VERSION` 숫자 올리기 → `main`에 push.
