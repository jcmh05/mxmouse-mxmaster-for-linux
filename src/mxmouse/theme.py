from __future__ import annotations

BACKGROUND = "#1a1a1a"
SURFACE = "#232425"
BORDER = "#343637"
TEXT = "#f2f3f4"
MUTED = "#a3a6a9"
ACCENT = "#00e6c8"
ON_ACCENT = "#101112"
GOOD = "#5fe04c"
WARNING = "#ffb84d"

STYLE = f"""
* {{ font-family: "Inter", "Segoe UI Variable Text", "Segoe UI", "Ubuntu", sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, #Root, #Page {{ background: {BACKGROUND}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QToolTip {{ background: #000000; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px 8px; }}

#Title {{ font-size: 27px; font-weight: 700; }}
#PageTitle {{ font-size: 22px; font-weight: 700; }}
#PanelTitle {{ font-size: 18px; font-weight: 700; }}
#Muted {{ color: {MUTED}; }}
#CardTitle {{ font-size: 14px; font-weight: 600; }}
#Value {{ color: {ACCENT}; font-weight: 600; }}

#Nav {{ background: transparent; border: none; border-radius: 5px; padding: 11px 14px; text-align: left;
        font-size: 13px; font-weight: 700; }}
#Nav:hover {{ background: #262829; }}
#Nav:checked {{ background: {ACCENT}; color: {ON_ACCENT}; }}
#Nav:focus, #ActionRow:focus, #Primary:focus, #Secondary:focus, #Slot:focus {{ border: 1px solid {TEXT}; }}

#Chip {{ background: #000000; border: 1px solid {BORDER}; border-radius: 5px; }}
#Banner {{ background: #33291a; border: 1px solid #6b5220; border-radius: 8px; }}
#Panel {{ background: #000000; border-left: 1px solid {BORDER}; }}
#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}

#ActionRow {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 5px; padding: 0 12px;
              min-height: 40px; text-align: left; font-weight: 500; }}
#ActionRow:hover {{ border-color: {ACCENT}; }}
#ActionRow:checked {{ background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT}; font-weight: 600; }}
#Category {{ background: transparent; border: none; border-top: 1px solid {BORDER}; padding: 13px 4px;
             text-align: left; font-weight: 700; }}
#Category:hover {{ color: {ACCENT}; }}

#Slot {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 6px; min-height: 40px; min-width: 52px; }}
#Slot:hover {{ border-color: {ACCENT}; }}
#Slot:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

#Primary {{ background: {ACCENT}; color: {ON_ACCENT}; border: 1px solid {ACCENT}; border-radius: 17px; padding: 8px 20px; font-weight: 700; }}
#Primary:hover {{ background: #4df0da; }}
#Secondary {{ background: transparent; border: 1px solid #55585a; border-radius: 17px; padding: 8px 18px; font-weight: 600; }}
#Secondary:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
#Primary:disabled, #Secondary:disabled {{ background: transparent; color: #66696b; border-color: {BORDER}; }}

QLineEdit, QComboBox {{ background: #111213; border: 1px solid {BORDER}; border-radius: 5px; padding: 0 11px; min-height: 36px;
                        selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QLineEdit:hover, QComboBox:hover {{ border-color: #55585a; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url("@ARROW@"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: #111213; border: 1px solid {BORDER}; selection-background-color: {ACCENT};
                               selection-color: {ON_ACCENT}; outline: none; }}

#AppList {{ background: #111213; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px; outline: none; }}
#AppList::item {{ border-radius: 5px; padding: 0 8px; }}
#AppList::item:hover {{ background: {SURFACE}; }}
#AppList::item:selected {{ background: {ACCENT}; color: {ON_ACCENT}; }}

QSlider {{ min-height: 24px; }}
QSlider::groove:horizontal {{ height: 4px; background: #44474a; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px; }}
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{ background: {ACCENT}; }}
QSlider::sub-page:horizontal:disabled {{ background: #55585a; }}

QScrollBar:vertical {{ background: transparent; width: 9px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #46494b; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #66696b; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QMenu {{ background: #111213; border: 1px solid {BORDER}; padding: 5px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT}; color: {ON_ACCENT}; }}
QDialog, QMessageBox {{ background: {SURFACE}; }}
QMessageBox QPushButton {{ background: #111213; border: 1px solid #55585a; border-radius: 5px; padding: 7px 18px; }}
"""
