"""Основная точка запуска: настройка областей или оверлей поверх игры."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
PROJECT_PYTHON = PROJECT_ROOT / ".venv-yolo/Scripts/python.exe"
DEFAULT_MODEL = PROJECT_ROOT / "models/wow-enemies-v3.pt"


def run_mode(mode: str, application) -> int:
    if mode == "setup":
        from features.mobFarm.CalibrationWindow import run_calibration

        return run_calibration(application=application)
    if mode == "overlay":
        from features.playerStatus.StatusOverlay import main as run_overlay

        return run_overlay(
            ["--model", str(DEFAULT_MODEL), "--device", "0"],
            application=application,
        )
    raise ValueError(f"Неизвестный режим: {mode}")


def main() -> int:
    # Запуск из IDE/ассоциации .py тоже использует окружение проекта.
    if not PROJECT_PYTHON.is_file():
        raise RuntimeError("Не найдено окружение .venv-yolo. См. README.md")
    if Path(sys.executable).resolve() != PROJECT_PYTHON.resolve():
        return subprocess.run(
            [str(PROJECT_PYTHON), str(Path(__file__).resolve())],
            cwd=PROJECT_ROOT,
            check=False,
        ).returncode

    from PyQt6.QtWidgets import QApplication, QInputDialog, QMessageBox

    app = QApplication(sys.argv)
    choices = {"Настройка областей": "setup", "Оверлей поверх игры": "overlay"}
    choice, accepted = QInputDialog.getItem(
        None, "WoW Vision", "Что открыть?", list(choices), 0, False,
    )
    if not accepted:
        return 0
    try:
        return run_mode(choices[choice], app)
    except Exception as error:
        QMessageBox.critical(None, "Не удалось запустить WoW Vision", str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
