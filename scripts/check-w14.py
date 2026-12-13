"""Recalculate the recorded W14 intervals offline."""
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]
record = (root / "evidence/w14-db-recovery.txt").read_text(encoding="utf-8")
fields = dict(line.split(": ", 1) for line in record.splitlines() if ": " in line)
backup = datetime.fromisoformat(fields["백업 파일 최종 쓰기"])
start = datetime.fromisoformat(fields["T0"])
end = datetime.fromisoformat(fields["T1"])
if not backup <= start <= end:
    raise ValueError("Unexpected timeline")
print(f"RPO (backup age): {(start - backup).total_seconds():.3f} s")
print(f"RTO: {(end - start).total_seconds():.3f} s")
