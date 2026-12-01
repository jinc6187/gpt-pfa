# PFA Closed-Loop Workbench v4.0

## 실행
1. 압축 해제
2. Windows에서 `run_pfa_workbench_v4.bat` 실행
3. 첫 실행 시 PySide6가 설치됩니다.
4. 데이터베이스 `pfa_workbench_v4.db`와 보고서 폴더 `reports`가 생성됩니다.

직접 실행:
```bash
python -m pip install PySide6
python pfa_workbench_v4.py --db pfa_workbench_v4.db --kb pfa_kb_expanded.json --out-dir reports
```

## UI 흐름
시작 → 케이스 → 앞단 증거 → 가설/예측 → TEM 계획 → TEM 실측/검증 → 역추적/인과 → 보고서

## 이번 버전에서 반영한 핵심 설계
- GAA / FinFET / SRAM / Logic / DCIM 제품 구조군 지원
- 공통 스키마와 구조별 파라미터 입력 분리
- 관측 사실과 해석 분리
- 증거 독립성 그룹 기록 (그룹 개수로 신뢰도 자동 가산하지 않음)
- Gemini 제공 KB 8개 규칙을 초기 규칙 라이브러리로 가져옴
- 6개 TEM 예측 관점 및 부재 예측 저장
- TEM 분석 전 예측 고정 후에만 검증 등록 가능
- 정상 Reference 분포는 초안(DRAFT)으로 저장하고 자동 판정에 임의 적용하지 않음
- TEM 분석 필요성과 수행 가능성을 분리
- 실제 FIB/TEM 조건, 관찰값, 검출한계, 원본 파일 경로 기록
- Match / Partial Match / Mismatch / Unverifiable 분리
- 핵심 예측 게이트 필드 지원 (초기 KB 예측은 기본 비핵심; 케이스 검토 후 지정 필요)
- Mismatch 원인 태그와 역추적 단계 기록
- 4계층 인과 및 전기 환산식/입력/가정/한계 기록
- JSON / Markdown 보고서 내보내기
- 외부 LLM/API 자동 호출 없음

## 중요 제한 및 검토 항목
- 제공된 Gemini 지식베이스는 8개 규칙으로, 초기 후보 라이브러리입니다. 전 제품/전 불량을 포괄하지 않습니다.
- 초기 규칙의 base_confidence는 규칙 작성자의 시작 적합도 값입니다. 확률이나 통계적 posterior가 아닙니다.
- 예측 상세 편집에서 Fail/Normal 예상값, 비교 기준, 허용오차, Reference 정의, 검출 요구조건, 반증 조건과 핵심 게이트를 TEM 전 지정할 수 있습니다.
- 핵심 게이트 예측에서 Mismatch가 등록되면 해당 가설 상태를 `REVIEW_REQUIRED`로 전환합니다. 자동 기각이 아니라 엔지니어 검토를 강제하는 상태입니다.
- 가설의 판별 조건을 TEM 계획 초안으로 가져올 수 있습니다. 분석군/실제 조건은 담당 엔지니어가 검토해 확정해야 합니다.
- Reference 등록은 DRAFT입니다. 승인 워크플로우와 분포 기반 자동 판정은 다음 단계에서 구현해야 합니다.
- 이번 버전은 케이스 운영 가능한 초기 워크벤치입니다. LLM 기반 하이브리드 추천, 모델 버전 승인, 전기 환산 계산기, 통계 KPI 및 Reference 승인/분포 기반 자동 판정은 후속 개발 항목입니다.
- 실제 사내 데이터 투입 전 DB/파일 저장 위치와 백업 정책을 사내 보안 기준에 맞춰 확인하세요.
