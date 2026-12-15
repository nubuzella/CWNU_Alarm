"""이미 처리한 공지사항 ID를 저장해 중복 전송을 방지하는 모듈."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from src.config import STATE_FILE

MAX_STORED_ENTRIES = 1000


class NoticeStateStore:
    """JSON 파일 기반 처리 완료 공지 ID 저장소."""

    def __init__(self, path: Path = STATE_FILE) -> None:
        self.path = path
        self.processed: dict[str, dict[str, str]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.processed = {}
            return
        with self.path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        raw_processed = data.get("processed", {})
        if isinstance(raw_processed, dict):
            self.processed = {str(k): dict(v) for k, v in raw_processed.items()}
        else:
            self.processed = {}

    def is_processed(self, ntt_sn: str) -> bool:
        return ntt_sn in self.processed

    def mark_processed(
        self,
        ntt_sn: str,
        board_name: str,
        title: str,
        status: str,
    ) -> None:
        self.processed[ntt_sn] = {
            "board": board_name,
            "title": title,
            "status": status,
            "processed_at": datetime.now(timezone.utc).isoformat(),
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 파일 크기가 무한정 커지지 않도록 최근 항목만 유지 (ntt_sn 기준 정렬)
        if len(self.processed) > MAX_STORED_ENTRIES:
            sorted_keys = sorted(
                self.processed.keys(),
                key=lambda k: int(k) if k.isdigit() else 0,
            )
            trimmed_keys = sorted_keys[-MAX_STORED_ENTRIES:]
            self.processed = {k: self.processed[k] for k in trimmed_keys}

        payload = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "count": len(self.processed),
            "processed": self.processed,
        }
        tmp_path = self.path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)
