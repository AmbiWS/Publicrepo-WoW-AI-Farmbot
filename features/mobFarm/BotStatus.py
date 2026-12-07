"""Подтверждённые состояния цели и файл текущего состояния бота."""

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import IntEnum
from pathlib import Path

DEFAULT_STATUS_PATH = Path(__file__).resolve().parents[2] / "runtime/bot-status.json"


class TargetStatus(IntEnum):
    NO_TARGET = 1
    TARGET_ALIVE = 2
    TARGET_DEAD = 3
    TARGET_OUT_OF_RANGE = 4

    @property
    def description(self) -> str:
        return {
            self.NO_TARGET: "Нет цели",
            self.TARGET_ALIVE: "Есть цель, она живая",
            self.TARGET_DEAD: "Есть цель, она мёртвая",
            self.TARGET_OUT_OF_RANGE: "Есть живая цель, но она слишком далеко",
        }[self]


class BotStage(IntEnum):
    SELECT_TARGET = 1
    AIM = 2
    APPROACH = 3
    READY = 4


@dataclass(frozen=True)
class TargetObservation:
    """Результат анализа интерфейса; captured_at — время time.monotonic()."""

    status: TargetStatus
    captured_at: float
    out_of_range: bool | None = None
    behind_target: bool | None = None


@dataclass(frozen=True)
class BotState:
    # None означает отсутствие достоверного наблюдения, а не пятую игровую ситуацию.
    status: TargetStatus | None = None
    selection_pending: bool = False
    reason: str = "target_observation_unavailable"
    stage: BotStage = BotStage.SELECT_TARGET


class BotStatusFile:
    """Атомарно записывает JSON при изменении состояния, не на каждом кадре."""

    def __init__(self, path: Path = DEFAULT_STATUS_PATH) -> None:
        self.path = Path(path)
        self._last_state: BotState | None = None

    def write(self, state: BotState) -> None:
        if state == self._last_state and self.path.is_file():
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "status": int(state.status) if state.status is not None else None,
            "name": state.status.name if state.status is not None else None,
            "description": state.status.description if state.status is not None else "Нет достоверных данных о цели",
            "selection_pending": state.selection_pending,
            "reason": state.reason,
            "stage": int(state.stage),
            "stage_name": state.stage.name,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=self.path.name + ".", suffix=".tmp", delete=False,
            ) as output:
                temporary = Path(output.name)
                json.dump(payload, output, ensure_ascii=False, indent=2)
                output.write("\n")
            os.replace(temporary, self.path)
            self._last_state = state
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
