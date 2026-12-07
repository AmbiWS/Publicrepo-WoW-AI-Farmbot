# WoW AI Farmbot

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![YOLO](https://img.shields.io/badge/YOLO_(Ultralytics)-111F68?style=flat-square&logo=yolo&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=flat-square&logo=opencv&logoColor=white)
![PyQt6](https://img.shields.io/badge/PyQt6-41CD52?style=flat-square&logo=qt&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-0078D6?style=flat-square&logo=windows&logoColor=white)

> [!IMPORTANT]
> **This is a public partial version of the project.**
> More than half of the source files — including **the trained YOLO models, the training pipeline, the bot decision logic, combat, movement and navigation, game input and window capture** — are intentionally **not included**.
> The repository does **not** run as-is and is published only to present the project. The full source is kept private. If you are interested in the full version, contact me on Telegram: [@ambiexc](https://t.me/ambiexc).

### About

This was mostly a just-for-fun project: using **YOLO** to automate mob farming in **World of Warcraft**.

The most interesting part was building the dataset — taking screenshots of mobs from different angles and distances, labeling them and training my own neural network to recognize them in the game world.

The bot itself works through the game interface by analyzing the screen:

* A custom-trained YOLO model finds mobs in the game frame, with live detection boxes drawn in an overlay
* Target state is read from the UI: target frame, monster HP and the skill-range indicator on the action bar
* The bot picks a target, turns the camera, approaches, attacks and resets dead targets
* Facing correction, mob search and recovery when the bot gets stuck
* Overlay with player HP/MP and bot status on top of the game
* Calibration window for all screen regions — no code changes needed

> [!NOTE]
> In its current state the project is most likely **DETECTABLE**, but this is fixable.
> That said, the purpose of the project is purely entertainment and learning.

Tools: Python, YOLO (Ultralytics), PyTorch, OpenCV, NumPy, PyQt6, Win32 API, Windows Graphics Capture.

---

### Public partial version

**Not included:**

| Part | Files |
|---|---|
| Trained YOLO models and training pipeline | `models/*.pt`, `scripts/train_enemy_detector.py` |
| Mob detection | `features/mobFarm/EnemyDetector.py` |
| Bot decision logic | `features/mobFarm/BotController.py`, `TargetLock.py`, `TargetEngagement.py`, `PendingTarget.py` |
| UI analysis | `features/mobFarm/TargetAnalyzer.py`, `MonsterHealthAnalyzer.py`, `SkillRangeAnalyzer.py`, `FacingAnalyzer.py` |
| Combat, movement and navigation | `features/mobFarm/CombatController.py`, `NavigationController.py`, `SearchController.py`, `RecoveryController.py`, `FacingController.py` |
| Game input and camera control | `features/mobFarm/GameInput.py`, `CombatInput.py`, `MovementInput.py`, `CameraTurn.py` |
| Window capture | `utils/WindowCapture.py` |
| Technical docs and related tests | `BOT.md`, `YOLO.md`, 9 test files |
