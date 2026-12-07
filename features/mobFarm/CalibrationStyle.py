"""Оформление окна настройки; игровые оверлеи его не используют."""

CALIBRATION_STYLE = """
QWidget#calibrationWindow { background: #eef2f6; font-family: 'Segoe UI'; font-size: 13px; }
QWidget#calibrationWindow QLabel { color: #243247; background: transparent; }
QLabel#pageTitle { font-size: 23px; font-weight: 600; }
QLabel#muted { color: #6b7a90; }
QGroupBox { background: white; border: 1px solid #dbe3ed; border-radius: 12px;
            margin-top: 10px; padding-top: 16px; font-weight: 600; color: #26364b; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 6px; }
QGroupBox#textSettings::title { color: #b66b10; }
QSpinBox, QFontComboBox { background: #f8fafc; color: #243247; border: 1px solid #d5deea;
                        border-radius: 6px; padding: 5px 8px; min-height: 22px; }
QSpinBox:focus, QFontComboBox:focus { border-color: #528cf5; }
QPushButton { background: white; border: 1px solid #cbd6e5; border-radius: 7px;
              padding: 8px 12px; color: #34465f; }
QPushButton:hover { background: #eaf1fc; border-color: #8aa9d6; }
QPushButton#primaryButton { background: #2e6edb; color: white; border: none; font-weight: 600; }
QPushButton#primaryButton:hover { background: #235dc0; }
QCheckBox { color: #34465f; spacing: 8px; padding: 4px 0; }
"""
