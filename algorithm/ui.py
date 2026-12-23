"""PySide6 主窗口、列表、编辑表单和用户操作。"""
import sqlite3
from collections import Counter
from functools import wraps
from PySide6.QtCore import Qt, QDateTime, QRectF, QSize, QPointF, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap, QLinearGradient, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QStackedWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView, QLineEdit,
    QComboBox, QLabel, QPushButton, QDialog, QDialogButtonBox, QMessageBox,
    QDateTimeEdit, QPlainTextEdit, QFrame, QScrollArea, QSizePolicy)
from database import E_FIELDS, M_FIELDS, DB_PATH
from services import SYSTEMS

E_LABELS = ("设备编号", "设备名称", "所属高速", "所属系统", "设备类型", "安装位置",
            "规格型号", "生产厂家", "投运日期", "运行状态", "备注")
M_LABELS = ("养护时间", "养护类别", "养护内容", "负责人", "处理结果")
TIME_FMT = "yyyy-MM-dd HH:mm:ss"
STATUS_COLORS = {"在用": "#17634e", "维修中": "#8a500c", "停用": "#52647b", "报废": "#a33745"}
STYLE = """
QWidget {font: 10pt "Microsoft YaHei UI"; color: #193752;}
QMainWindow {background: #eaf4ff;}
QWidget#workspace, QDialog#editor {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #b7dcff, stop:0.48 #dfebff, stop:1 #eff5ff);
}
QFrame#hero {
    border: 1px solid #ffffff;
    border-radius: 20px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #ffffff, stop:1 #e2f2ff);
}
QFrame#card {
    background: rgba(255,255,255,224);
    border: 1px solid rgba(255,255,255,238);
    border-radius: 16px;
}
QFrame#highlight {
    border: 1px solid #c2e0fa;
    border-radius: 16px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #edf8ff, stop:1 #dceeff);
}
QLabel#title {font-size: 19pt; font-weight: 700; color: #102f59;}
QLabel#sectionTitle {font-size: 13pt; font-weight: 700; color: #153b61;}
QLabel#muted {color: #4e6983;}
QLabel#count {font-size: 23pt; font-weight: 700; color: #145ba1;}
QLabel#empty {color: #4e6983; background: transparent;}
QLabel#database {font-size: 9pt; color: #4e6983;}
QFrame#rail {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 rgba(255,255,255,155), stop:1 rgba(183,214,255,118));
    border: 1px solid rgba(255,255,255,185); border-radius: 21px;
}
QLabel#brand {font-size: 13pt; font-weight: bold; color: #103d80;}
QLabel#metric {font-size: 19pt; font-weight: bold; color: #122e59;}
QPushButton#nav {
    text-align: left; padding: 10px 12px; font-size: 11pt;
    border: 1px solid transparent; border-radius: 12px;
    color: #324d73; background: transparent;
}
QPushButton#nav:hover {background: rgba(255,255,255,140);}
QPushButton#nav:checked {
    background: rgba(255,255,255,217); color: #155ae0;
    border-color: rgba(255,255,255,200);
}
QPushButton#nav:focus {border-color: #6eabf6;}
QLineEdit, QComboBox, QDateTimeEdit, QPlainTextEdit {
    padding: 6px 9px; border: 1px solid #c4d9ec; border-radius: 8px;
    background: #ffffff; min-height: 21px;
    selection-background-color: #c7e5ff; selection-color: #193752;
}
QComboBox:editable {padding: 0 0 0 7px; min-height: 33px;}
QComboBox:editable QLineEdit {border: 0; background: transparent;}
QComboBox QAbstractItemView {
    background: #ffffff; border: 1px solid #c4d9ec; padding: 4px;
    selection-background-color: #dceeff; selection-color: #153b61;
}
QPushButton {
    padding: 7px 13px; border: 1px solid #c8ddf0; border-radius: 10px;
    background: #ffffff; min-height: 20px; color: #214867; font-weight: 600;
}
QPushButton:hover {background: #edf7ff; border-color: #a3c8ea;}
QPushButton:pressed {background: #dceeff;}
QPushButton#primary {
    border-color: #2561e9; color: #ffffff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #3382fa, stop:1 #224fe0);
}
QPushButton#primary:hover {background: #1d66ae;}
QPushButton#primary:pressed {background: #164d86;}
QPushButton#danger {color: #a33745; border-color: #e8c8ce;}
QPushButton#danger:hover {background: #fff0f2; border-color: #d6a2ae;}
QPushButton#danger:pressed {background: #f8dce2;}
QPushButton:disabled, QPushButton#primary:disabled, QPushButton#danger:disabled {
    color: #647990; background: #eef4fa; border-color: #dae6f1;
}
QPushButton:focus, QPushButton#primary:focus, QPushButton#danger:focus,
QLineEdit:focus, QComboBox:focus, QDateTimeEdit:focus, QPlainTextEdit:focus {
    border-color: #4789c4;
}
QTableWidget {
    background: #ffffff; alternate-background-color: #f5f9fe;
    border: 1px solid #dce9f5; border-radius: 9px;
    selection-background-color: #daedff; selection-color: #123e67;
}
QTableWidget::item {padding: 0 10px;}
QHeaderView {background: #eaf4fd;}
QHeaderView::section {
    background: #eaf4fd; padding: 11px 11px;
    border: 0; border-bottom: 1px solid #dce9f5; font-weight: 700;
}
QHeaderView::section:hover {background: #dceeff;}
QScrollArea#formScroll {border: 0; background: transparent;}
QWidget#editorForm {background: #ffffff;}
"""


ICONS = {
    "road": "M4 21L9 3M20 21L15 3M12 4v2m0 4v3m0 4v4M3 9h18M5 7v5m14-5v5",
    "overview": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "device": "M3 4h18v13H3zM12 17v4m-5 0h10M6 10h3l2-3 3 6 2-3h2",
    "service": "M21 6a6 6 0 0 1-7.5 7.6L6 21a2.2 2.2 0 0 1-3-3l7.4-7.5A6 6 0 0 1 18 3l-4 4 3 3z",
    "stats": "M3 21V4m0 17h18M8 16v-5m5 5V5m5 11V8",
    "active": "M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9M8 12l3 3 5-6",
    "route": "M7 6h9a3 3 0 0 1 0 6H8a3 3 0 0 0 0 6h9M7 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M21 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
}


def icon(name, color="#2865dc", tile=False):
    background = f'<rect width="36" height="36" rx="11" fill="{color}"/>' if tile else ""
    stroke = "#ffffff" if tile else color
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">
    {background}<path transform="translate(6 6)" d="{ICONS[name]}" fill="none"
    stroke="{stroke}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>"""
    pixmap = QPixmap(108, 108)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return QIcon(pixmap)


def bridge_art():
    # 两座桥塔沿同一桥面排列，拉索从塔顶向两侧展开。
    towers = []
    for x, y, scale in ((495, 94, 0.46), (695, 113, 1)):
        cables = []
        for direction in (-1, 1):
            for i in range(1, 13):
                cables.append(f'<path d="M0 {-99 + 4*i} L{direction*i*13} {direction*i*1.25}"/>')
        towers.append(f"""<g transform="translate({x} {y}) scale({scale})">
            <g stroke="#f4fcff" stroke-width="1.35">{''.join(cables)}</g>
            <path fill="#3467b3" d="M-6 -100H6L26 52H14L0 -75 -12 52H-23Z"/>
            <path fill="#f1fbff" d="M-8 -100H1L-15 52H-27Z M1 -100H5L23 52H18Z"/>
            <path fill="#a6efff" d="M-9 -22H11V-16H-9Z"/>
        </g>""")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 180">
    <defs>
      <linearGradient id="sky" x2="0" y2="1">
        <stop stop-color="#70bafb"/><stop offset=".65" stop-color="#d6f6ff"/>
        <stop offset="1" stop-color="#72c8fa"/>
      </linearGradient>
      <linearGradient id="mist">
        <stop stop-color="#f3faff"/><stop offset=".29" stop-color="#e8f5ff"/>
        <stop offset=".59" stop-color="#e8f5ff" stop-opacity="0"/>
      </linearGradient>
      <linearGradient id="asphalt" x2="1" y2=".3">
        <stop stop-color="#9cdcff"/><stop offset=".65" stop-color="#487dd4"/>
        <stop offset="1" stop-color="#213f97"/>
      </linearGradient>
    </defs>
    <path fill="url(#sky)" d="M0 0H1000V180H0Z"/>
    <circle cx="859" cy="53" r="27" fill="#fff" opacity=".45"/>
    <path d="M315 99L489 57 545 78 594 69 691 100 787 66 820 78 930 36 1000 60V120H315Z" fill="#98cef4"/>
    <path d="M370 108L538 76 596 91 646 73 741 106 823 88 886 68 923 79 1000 54V120H370Z" fill="#67afe6"/>
    <path fill="#408ad1" opacity=".63" d="M840 106V83H852V106H857V61H866V106H873V76H890V104H898V90H923V62H941V105H948V46H961V97H967V76H991V109Z"/>
    <path fill="#83d3f6" d="M0 108H1000V180H0Z"/>
    <path fill="#419fe2" d="M310 130L650 115 570 138 828 134 692 148 860 180H310Z"/>
    <path fill="#285ba9" d="M539 94H547L545 141H541Z M783 119H800L796 180H788Z M922 133H946L942 180H931Z"/>
    {''.join(towers)}
    <path fill="#2e58ac" d="M315 76L1000 142V164L315 79Z"/>
    <path fill="url(#asphalt)" d="M315 76L1000 127V156L315 78Z"/>
    <g fill="none">
      <path stroke="#f2ffff" stroke-width="2" d="M315 76L1000 127M315 78L1000 156"/>
      <path stroke="#71ffff" stroke-width="3" d="M445 93L1000 159"/>
      <path stroke="#fff" stroke-width="1.5" stroke-dasharray="13 7" d="M350 80L1000 141"/>
      <path stroke="#ffeeac" stroke-width="2" d="M560 99L1000 136"/>
      <path stroke="#83faff" stroke-width="2" d="M532 100L1000 151"/>
      <path stroke="#e9ffff" stroke-width="1.5" d="M790 110V89l9 -2M904 120V92l12 -3M600 97V84l5 -1"/>
    </g>
    <g stroke="#fff" stroke-width="1" fill="none" opacity=".65">
      <path d="M440 69L536 29 604 47 698 19M739 46L807 23 893 37 983 14"/>
      <circle cx="536" cy="29" r="4"/><circle cx="604" cy="47" r="3"/>
      <circle cx="807" cy="23" r="4"/><circle cx="893" cy="37" r="3"/>
    </g>
    <path fill="url(#mist)" d="M0 0H1000V180H0Z"/>
    </svg>"""


class BridgeBanner(QWidget):
    def __init__(self):
        super().__init__()
        self.art = QSvgRenderer(bridge_art().encode(), self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            bounds = QRectF(self.rect())
            path = QPainterPath()
            path.addRoundedRect(bounds, 18, 18)
            painter.setClipPath(path)
            painter.fillRect(bounds, QColor("#f3faff"))
            # 窄窗口给中文标题留出空间，宽窗口限制桥梁横向拉伸。
            width = min(self.height() * 8, (self.width() - 365) / .64)
            self.art.render(painter, QRectF(self.width() - width, 0, width, self.height()))


def label(text, role):
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def card(parent_layout, role="card", stretch=0):
    frame = QFrame()
    frame.setObjectName(role)
    if isinstance(parent_layout, QHBoxLayout):
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    parent_layout.addWidget(frame, stretch)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 14, 18, 14)
    layout.setSpacing(10)
    return layout


def guarded(fn):
    @wraps(fn)
    def wrapped(self, *args, **kwargs):
        try:
            return fn(self, *args, **kwargs)
        except ValueError as exc:
            QMessageBox.warning(self, "请检查操作", str(exc))
        except sqlite3.Error as exc:
            QMessageBox.critical(self, "数据库操作失败", f"{DB_PATH}\n{exc}")
    return wrapped


def button(layout, label, action, style=""):
    b = QPushButton(label)
    b.setObjectName(style)
    b.clicked.connect(lambda checked=False: action())
    layout.addWidget(b)
    return b


def combo(items=()):
    box = QComboBox()
    box.addItems(list(items))
    box.setMinimumWidth(115)
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    return box


def replace_options(box, pairs, selected):
    box.blockSignals(True)
    box.clear()
    for label, value in pairs:
        box.addItem(label, value)
    box.setCurrentIndex(max(0, box.findData(selected)) if box.count() else -1)
    box.blockSignals(False)
    box.setToolTip(box.currentText())


class RecordTable(QTableWidget):
    def __init__(self, layout, labels, empty_text, centered_column=None):
        super().__init__(0, len(labels))
        self.setHorizontalHeaderLabels(labels)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(41)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if centered_column is not None:
            self.horizontalHeaderItem(centered_column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setMinimumSectionSize(80)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        empty_layout = QVBoxLayout(self.viewport())
        empty_layout.setContentsMargins(16, 12, 16, 12)
        self.empty_label = label(empty_text, "empty")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        self.empty_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        empty_layout.addWidget(self.empty_label)
        layout.addWidget(self, 1)

    def fill(self, rows, fields, focus=None):
        self.clearContents()
        self.setRowCount(len(rows))
        self.empty_label.setVisible(not rows)
        for i, row in enumerate(rows):
            for j, key in enumerate(fields):
                value = row[key]
                item = QTableWidgetItem("" if value is None else str(value))
                item.setToolTip(item.text())
                if key in ("status", "total"):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if key == "status" and value in STATUS_COLORS:
                    item.setForeground(QColor(STATUS_COLORS[value]))
                self.setItem(i, j, item)
            if focus is not None and row["id"] == focus:
                self.selectRow(i)
                self.scrollToItem(self.item(i, 0))


class Editor(QDialog):
    def __init__(self, parent, service, row=None, owner=None, owner_name=""):
        super().__init__(parent)
        self.service, self.owner = service, owner
        self.row_id = row["id"] if row else None
        self.setWindowTitle(("详情与编辑" if row else "新增") +
                            ("设备" if owner is None else "养护记录"))
        self.setObjectName("editor")
        self.setMinimumSize(420, 360)
        self.resize(560, 700 if owner is None else 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        heading = card(layout, "hero")
        heading.addWidget(label(self.windowTitle(), "sectionTitle"))
        heading.addWidget(label("带 * 的字段为必填项", "muted"))

        body = card(layout, stretch=1)
        scroll = QScrollArea()
        scroll.setObjectName("formScroll")
        scroll.setWidgetResizable(True)
        form = QWidget()
        form.setObjectName("editorForm")
        form.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        form_layout = QFormLayout(form)
        form_layout.setContentsMargins(2, 2, 8, 2)
        form_layout.setHorizontalSpacing(16)
        form_layout.setVerticalSpacing(9)
        form_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        scroll.setWidget(form)
        body.addWidget(scroll)
        if owner is not None:
            device_name = label(owner_name or parent.device.currentText(), "muted")
            device_name.setWordWrap(True)
            form_layout.addRow("所属设备", device_name)
        fields, labels, required = ((E_FIELDS, E_LABELS, 6) if owner is None
                                    else (M_FIELDS, M_LABELS, 3))
        self.inputs = {}
        for i, (key, field_label) in enumerate(zip(fields, labels)):
            value = (row[key] or "") if row else ""
            if key == "maintained_at":
                widget = QDateTimeEdit()
                widget.setCalendarPopup(True)
                widget.setDisplayFormat(TIME_FMT)
                widget.setDateTime(QDateTime.fromString(value, TIME_FMT) if value
                                   else QDateTime.currentDateTime())
            elif key in ("system_category", "highway", "equipment_type", "status", "kind"):
                options = {"system_category": SYSTEMS, "status": ("在用", "停用", "维修中", "报废"),
                           "kind": ("巡检", "保养", "维修", "更换")}
                widget = combo(options[key] if key in options else service.options(key))
                widget.setEditable(key != "system_category")
                if row or key in ("highway", "equipment_type"):
                    widget.setCurrentText(value)
            elif key in ("remarks", "content", "result"):
                widget = QPlainTextEdit()
                widget.setPlainText(value)
                widget.setFixedHeight(70)
            else:
                widget = QLineEdit(value)
                if key == "commissioned_on":
                    widget.setPlaceholderText("YYYY-MM-DD，可留空")
            self.inputs[key] = widget
            form_layout.addRow(("* " if i < required else "") + field_label, widget)
        buttons = QDialogButtonBox()
        save = buttons.addButton("保存", QDialogButtonBox.ButtonRole.AcceptRole)
        save.setObjectName("primary")
        buttons.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @guarded
    def save(self):
        data = {}
        for key, widget in self.inputs.items():
            if isinstance(widget, QComboBox):
                data[key] = widget.currentText()
            elif isinstance(widget, QPlainTextEdit):
                data[key] = widget.toPlainText()
            elif isinstance(widget, QDateTimeEdit):
                data[key] = widget.dateTime().toString(TIME_FMT)
            else:
                data[key] = widget.text()
        if self.owner is None:
            self.row_id = self.service.save_equipment(data, self.row_id)
        else:
            self.row_id = self.service.save_history(self.owner, data, self.row_id)
        self.accept()


CHART_COLORS = ("#3276fb", "#19bfb7", "#8864ed")
STATE_PALETTE = {"在用": "#16b9ad", "维修中": "#ff9c32", "停用": "#8291b3",
                 "报废": "#ef6477", "其他": "#8e6fe6"}


class Distribution(QWidget):
    """图表与文字说明共用同一组计数。"""
    road_selected = Signal(str)

    def __init__(self, layout, mode):
        super().__init__()
        self.mode = mode
        self.values = []
        self.setMinimumHeight(60 if mode == "systems" else 132)
        layout.addWidget(self, 1)

    def set_values(self, values):
        self.values = list(values)
        details = "\n".join(f"{name}  {count} 台" for name, count in self.values)
        if self.mode == "roads":
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.values else Qt.CursorShape.ArrowCursor)
            if self.values:
                details += "\n点击路名或条形图查看分类统计"
        self.setToolTip(details)
        self.setAccessibleDescription(details)
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor("#425d80"))
            total = sum(count for _, count in self.values)
            if self.mode == "states":
                self.draw_ring(painter, total)
            elif self.mode == "systems":
                self.draw_systems(painter, total)
            elif total:
                self.draw_roads(painter)
            else:
                painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                                 "在设备台账中新增设备，或加载演示数据")

    def road_rows(self):
        if not self.values:
            return
        row_height = min(50, self.height() / len(self.values))
        top = (self.height() - row_height * len(self.values)) / 2
        for i, (name, count) in enumerate(self.values):
            yield name, count, QRectF(0, top + i * row_height, self.width(), row_height)

    def mouseReleaseEvent(self, event):
        if self.mode == "roads" and event.button() == Qt.MouseButton.LeftButton:
            for name, _, rect in self.road_rows():
                if rect.contains(event.position()):
                    self.road_selected.emit(name)
                    return
        super().mouseReleaseEvent(event)

    def draw_roads(self, painter):
        width = self.width()
        name_width = min(125, width * 0.32)
        peak = self.values[0][1]
        for name, count, rect in self.road_rows():
            y = rect.center().y()
            short = painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, int(name_width - 8))
            painter.setPen(QColor("#2e4769"))
            painter.drawText(QRectF(0, y - 12, name_width, 24), Qt.AlignmentFlag.AlignVCenter, short)
            number = str(count)
            painter.drawText(QRectF(width - 56, y - 12, 56, 24),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, number)
            track = QRectF(name_width, y - 6, width - name_width - 60, 12)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#eaf1fd"))
            painter.drawRoundedRect(track, 6, 6)
            track.setWidth(max(2, track.width() * count / peak))
            gradient = QLinearGradient(track.topLeft(), track.topRight())
            gradient.setColorAt(0, QColor("#375ff2"))
            gradient.setColorAt(1, QColor("#42cbff"))
            painter.setBrush(gradient)
            painter.drawRoundedRect(track, 6, 6)

    def draw_ring(self, painter, total):
        diameter = min(self.height() - 26, self.width() * .43, 162)
        ring = QRectF(12, (self.height() - diameter) / 2, diameter, diameter)
        painter.setPen(QPen(QColor("#e4edfa"), diameter * .13))
        painter.drawEllipse(ring)
        start = 90 * 16
        line_height = min(32, self.height() / len(self.values))
        for i, (name, count) in enumerate(self.values):
            color = QColor(STATE_PALETTE[name])
            span = round(count / total * 5760) if total else 0
            pen = QPen(color, diameter * .13)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            painter.drawArc(ring, start, -span)
            start -= span
            y = self.height() / 2 + (i - (len(self.values) - 1) / 2) * line_height
            x = diameter + 36
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), 4, 4)
            painter.setPen(QColor("#354f71"))
            painter.drawText(QRectF(x + 10, y - 12, 55, 24), Qt.AlignmentFlag.AlignVCenter, name)
            painter.drawText(QRectF(x, y - 12, self.width() - x, 24),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{count} 台")
        font = painter.font()
        font.setBold(True)
        font.setPixelSize(int(min(27, diameter * .20)))
        painter.setFont(font)
        painter.setPen(QColor("#143563"))
        rate = f"{self.values[0][1] / total:.0%}" if total else "—"
        painter.drawText(ring.translated(0, -9), Qt.AlignmentFlag.AlignCenter, rate)
        font.setPixelSize(12)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor("#58718e"))
        painter.drawText(ring.translated(0, 15), Qt.AlignmentFlag.AlignCenter, "在用率")

    def draw_systems(self, painter, total):
        width = self.width()
        x = 0
        y = self.height() / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e4edfa"))
        painter.drawRoundedRect(QRectF(0, y - 23, width, 13), 5, 5)
        for i, (name, count) in enumerate(self.values):
            color = QColor(CHART_COLORS[i])
            segment = width * count / total if total else 0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            if count:
                painter.drawRoundedRect(QRectF(x, y - 23, max(1, segment - 2), 13), 5, 5)
            x += segment
            left = i * width / len(self.values)
            painter.drawEllipse(QPointF(left + 5, y + 15), 4, 4)
            painter.setPen(QColor("#354f71"))
            percent = f"{count / total:.1%}" if total else "—"
            painter.drawText(QRectF(left + 17, y + 2, width / len(self.values) - 17, 26),
                             Qt.AlignmentFlag.AlignVCenter, f"{name}系统   {count} 台   {percent}")


class Window(QMainWindow):
    def __init__(self, service):
        super().__init__()
        self.service = service
        self.setWindowTitle("高速公路机电设备信息管理系统")
        self.resize(1220, 690)
        self.setMinimumSize(820, 590)
        self.setStyleSheet(STYLE)
        root = QWidget()
        root.setObjectName("workspace")
        root.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(15)
        rail = card(layout, "rail")
        rail.setContentsMargins(10, 18, 10, 18)
        rail.parentWidget().setFixedWidth(158)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon("road", tile=True).pixmap(QSize(32, 32), self.devicePixelRatioF()))
        brand.addWidget(logo)
        brand.addWidget(label("高速机电", "brand"))
        brand.addStretch()
        rail.addLayout(brand)
        rail.addSpacing(18)

        content = QVBoxLayout()
        content.setSpacing(12)
        layout.addLayout(content, 1)
        self.tabs = QStackedWidget()
        self.banner = BridgeBanner()
        hero = QVBoxLayout(self.banner)
        hero.setContentsMargins(22, 8, 10, 8)
        hero.setSpacing(5)
        hero.addStretch()
        hero.addWidget(label(self.windowTitle(), "title"))
        self.subtitle = label("", "muted")
        hero.addWidget(self.subtitle)
        hero.addStretch()
        content.addWidget(self.banner)
        content.addWidget(self.tabs, 1)
        self.order, self.desc, self.latest = "equipment_no", False, True
        self.filters = {}
        self.build_equipment()
        self.build_history()
        self.build_stats()
        self.build_overview()
        self.navigation = {}
        for index, glyph in ((3, "overview"), (0, "device"), (1, "service"), (2, "stats")):
            title = self.tabs.widget(index).windowTitle()
            nav = button(rail, " " + title, lambda page=index: self.tabs.setCurrentIndex(page), "nav")
            nav.setCheckable(True)
            nav.setAutoExclusive(True)
            nav.setIcon(icon(glyph))
            nav.setIconSize(QSize(26, 26))
            self.navigation[index] = nav
        rail.addStretch()
        self.demo_btn = button(rail, "加载演示数据", self.load_demo)
        self.remote = getattr(service, "remote", False)
        if self.remote:
            button(rail, "立即同步", lambda: service.poll(True))
        database = label(DB_PATH.name, "database")
        self.connection = database
        database.setAlignment(Qt.AlignmentFlag.AlignCenter)
        database.setToolTip(str(DB_PATH))
        rail.addWidget(database)
        self.tabs.currentChanged.connect(self.change_page)
        self.tabs.setCurrentIndex(3)
        self.refresh()
        if self.remote:
            self.connection.setText("连接服务器…")
            self.connection.setToolTip("远程 PostgreSQL")
            service.attach(self)

    def change_page(self, index):
        self.navigation[index].setChecked(True)
        self.subtitle.setText(self.tabs.widget(index).windowTitle())
        self.resize_banner()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "banner"):
            self.resize_banner()

    def resize_banner(self):
        overview = self.tabs.currentIndex() == 3
        height = min(184, int(self.height() * .22)) if overview else 88
        self.banner.setFixedHeight(height)

    def page(self, title):
        page = QWidget()
        page.setWindowTitle(title)
        self.tabs.addWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        return layout

    def build_overview(self):
        layout = self.page("路网总览")
        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        layout.addLayout(metrics)
        self.metrics = {}
        for name, glyph, color in (("设备总数", "device", "#326df3"),
                                   ("在用设备", "active", "#0ab6a3"),
                                   ("维修中", "service", "#f39738"),
                                   ("覆盖高速", "route", "#8165eb")):
            tile = card(metrics, stretch=1)
            tile.setContentsMargins(12, 10, 12, 10)
            row = QHBoxLayout()
            tile.addLayout(row)
            badge = QLabel()
            badge.setPixmap(icon(glyph, color, True).pixmap(QSize(34, 34), self.devicePixelRatioF()))
            row.addWidget(badge)
            numbers = QVBoxLayout()
            numbers.setSpacing(0)
            row.addLayout(numbers, 1)
            numbers.addWidget(label(name, "muted"))
            self.metrics[name] = label("", "metric")
            numbers.addWidget(self.metrics[name])

        middle = QHBoxLayout()
        middle.setSpacing(12)
        layout.addLayout(middle, 2)
        roads = card(middle, stretch=11)
        roads.addWidget(label("各高速设备数 · 前五名（台）", "sectionTitle"))
        self.road_chart = Distribution(roads, "roads")
        self.road_chart.road_selected.connect(self.show_road)
        states = card(middle, stretch=10)
        states.addWidget(label("设备运行状态", "sectionTitle"))
        self.state_chart = Distribution(states, "states")
        systems = card(layout, stretch=1)
        systems.addWidget(label("机电系统分布", "sectionTitle"))
        self.system_chart = Distribution(systems, "systems")

    def update_overview(self, rows):
        roads = Counter(row["highway"] for row in rows)
        systems = Counter(row["system_category"] for row in rows)
        states = Counter(row["status"] if row["status"] in STATE_PALETTE else "其他"
                         for row in rows)
        self.metrics["设备总数"].setText(str(len(rows)))
        self.metrics["在用设备"].setText(str(states["在用"]))
        self.metrics["维修中"].setText(str(states["维修中"]))
        self.metrics["覆盖高速"].setText(str(len(roads)))
        self.road_chart.set_values(roads.most_common(5))
        self.state_chart.set_values((key, states[key]) for key in STATE_PALETTE
                                    if key != "其他" or states[key])
        self.system_chart.set_values((key, systems[key]) for key in SYSTEMS)

    def show_road(self, name):
        self.kind.setCurrentIndex(0)
        self.road.setCurrentIndex(self.road.findData(name))
        self.tabs.setCurrentIndex(2)

    @staticmethod
    def controls(layout):
        toolbar = card(layout)
        bar = QHBoxLayout()
        bar.setSpacing(10)
        toolbar.addLayout(bar)
        return bar

    def build_equipment(self):
        layout = self.page("设备台账")
        bar = self.controls(layout)
        self.field = combo(("设备名称", "设备编号"))
        self.field.setAccessibleName("查询字段")
        self.keyword = QLineEdit()
        self.keyword.setAccessibleName("查询关键词")
        self.keyword.setPlaceholderText("名称包含匹配，编号精确匹配")
        self.keyword.setClearButtonEnabled(True)
        self.keyword.returnPressed.connect(self.search)
        bar.addWidget(self.field)
        bar.addWidget(self.keyword, 1)
        button(bar, "查询", self.search, "primary")
        button(bar, "重置", self.reset)
        bar.addSpacing(12)
        button(bar, "新增设备", self.edit, "primary")

        results = card(layout, stretch=1)
        heading = QHBoxLayout()
        heading.addWidget(label("设备清单", "sectionTitle"))
        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        heading.addWidget(self.summary, 1)
        results.addLayout(heading)
        self.grid = RecordTable(results, E_LABELS[:6] + ("运行状态",), "暂无设备",
                                centered_column=6)
        self.grid.horizontalHeader().sectionClicked.connect(self.sort_equipment)
        for col in (0, 1):
            self.grid.horizontalHeaderItem(col).setToolTip("点击切换升序或降序")
        self.grid.cellDoubleClicked.connect(lambda *_: self.edit(True))
        actions = QHBoxLayout()
        actions.setSpacing(8)
        results.addLayout(actions)
        actions.addWidget(label("双击设备行查看详情", "muted"))
        actions.addStretch()
        self.e_actions = [
            button(actions, "详情 / 编辑", lambda: self.edit(True)),
            button(actions, "查看养护", self.open_history),
            button(actions, "删除设备", self.delete, "danger")]
        self.grid.itemSelectionChanged.connect(self.enable)

    def build_history(self):
        layout = self.page("维修养护")
        bar = self.controls(layout)
        self.device = combo()
        self.device.setPlaceholderText("暂无可选设备")
        self.device.currentTextChanged.connect(self.device.setToolTip)
        device_label = label("当前设备", "muted")
        device_label.setBuddy(self.device)
        bar.addWidget(device_label)
        bar.addWidget(self.device, 1)
        self.add_record = button(bar, "新增养护", lambda: self.edit(history=True), "primary")

        results = card(layout, stretch=1)
        heading = QHBoxLayout()
        heading.addWidget(label("养护记录", "sectionTitle"))
        heading.addStretch()
        self.history_label = label("", "muted")
        heading.addWidget(self.history_label)
        results.addLayout(heading)
        self.records = RecordTable(results, M_LABELS, "暂无养护记录")
        header = self.records.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 174)
        header.sectionClicked.connect(self.sort_time)
        self.records.horizontalHeaderItem(0).setToolTip("点击按养护时间排序")
        self.records.cellDoubleClicked.connect(lambda *_: self.edit(True, True))
        actions = QHBoxLayout()
        actions.setSpacing(8)
        results.addLayout(actions)
        actions.addWidget(label("双击养护记录查看详情", "muted"))
        actions.addStretch()
        self.m_actions = [
            button(actions, "详情 / 编辑", lambda: self.edit(True, True)),
            button(actions, "删除记录", lambda: self.delete(True), "danger")]
        self.records.itemSelectionChanged.connect(self.enable)
        self.device.currentIndexChanged.connect(lambda *_: self.reload_history())

    def build_stats(self):
        layout = self.page("数量统计")
        bar = self.controls(layout)
        self.road, self.kind = combo(), combo()
        self.road.setPlaceholderText("暂无高速公路")
        for title, widget in (("所属高速", self.road), ("设备类型", self.kind)):
            caption = label(title, "muted")
            caption.setBuddy(widget)
            bar.addWidget(caption)
            bar.addWidget(widget, 1)
            widget.currentTextChanged.connect(widget.setToolTip)
            widget.currentIndexChanged.connect(lambda *_: self.stats())

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        layout.addLayout(metrics)
        total_card = card(metrics, "highlight", stretch=1)
        total_card.addWidget(label("设备合计", "muted"))
        self.total = label("", "count")
        total_card.addWidget(self.total)
        type_card = card(metrics, stretch=1)
        type_card.addWidget(label("有设备的类型", "muted"))
        self.type_count = label("", "count")
        type_card.addWidget(self.type_count)
        for metric in (total_card, type_card):
            metric.setContentsMargins(18, 10, 18, 10)
            metric.setSpacing(4)

        results = card(layout, stretch=1)
        results.addWidget(label("按设备类型统计", "sectionTitle"))
        self.groups = RecordTable(results, ("设备类型", "设备数量（台）"), "暂无设备统计",
                                  centered_column=1)
        self.groups.cellDoubleClicked.connect(self.drill)
        results.addWidget(label("双击统计行查看对应的设备清单", "muted"))

    def enable(self):
        for grid, buttons in ((self.grid, self.e_actions), (self.records, self.m_actions)):
            for b in buttons:
                b.setEnabled(bool(grid.selectedItems()))
        self.add_record.setEnabled(self.device.currentData() is not None)

    @guarded
    def refresh(self, focus=None):
        rows = self.service.search()
        self.update_overview(rows)
        self.demo_btn.setEnabled(not rows and not self.remote)
        self.demo_btn.setVisible(not rows and not self.remote)
        replace_options(self.device, [(f"{r['equipment_no']}  ·  {r['name']}  /  {r['highway']}",
                                       r["id"]) for r in rows], focus or self.device.currentData())
        replace_options(self.road, [(x, x) for x in self.service.options("highway")],
                        self.road.currentData())
        replace_options(self.kind, [("全部类型", "")] +
                        [(x, x) for x in self.service.options("equipment_type")],
                        self.kind.currentData())
        self.reload_equipment(focus)
        self.reload_history()
        self.stats()

    @guarded
    def reload_equipment(self, focus=None):
        self.rows = self.service.search(**self.filters, order=self.order, desc=self.desc)
        self.grid.fill(self.rows, E_FIELDS[:6] + ("status",), focus)
        col = E_FIELDS.index(self.order)
        self.indicate(self.grid, col, self.desc)
        scope = " / ".join(self.filters.values()) or "全部设备"
        self.summary.setToolTip(scope)
        scope = scope if len(scope) <= 32 else scope[:32] + "…"
        self.summary.setText(f"{scope}  ·  共 {len(self.rows)} 台")
        self.grid.empty_label.setText("未找到符合条件的设备，请调整筛选条件。"
                                      if any(self.filters.values()) else "暂无设备，可点击「新增设备」。")
        self.enable()

    @staticmethod
    def indicate(grid, col, desc):
        header = grid.horizontalHeader()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(col, Qt.SortOrder.DescendingOrder if desc else Qt.SortOrder.AscendingOrder)

    def sort_equipment(self, col):
        if col in (0, 1):
            self.desc = not self.desc if self.order == E_FIELDS[col] else False
            self.order = E_FIELDS[col]
            self.reload_equipment()

    def search(self):
        self.filters = {("name", "number")[self.field.currentIndex()]: self.keyword.text().strip()}
        self.reload_equipment()

    def reset(self):
        self.keyword.clear()
        self.filters = {}
        self.reload_equipment()

    def open_history(self):
        if self.grid.selectedItems():
            eid = self.rows[self.grid.currentRow()]["id"]
            self.device.setCurrentIndex(self.device.findData(eid))
            self.tabs.setCurrentIndex(1)

    def sort_time(self, col):
        if col == 0:
            self.latest = not self.latest
            self.reload_history()

    @guarded
    def reload_history(self, focus=None):
        self.history_rows = self.service.history(self.device.currentData(), self.latest)
        self.records.fill(self.history_rows, M_FIELDS, focus)
        self.indicate(self.records, 0, self.latest)
        self.history_label.setText(f"共 {len(self.history_rows)} 条")
        self.records.empty_label.setText("当前设备暂无养护记录。"
                                         if self.device.currentData() is not None else "暂无可选设备。")
        self.enable()

    @guarded
    def edit(self, existing=False, history=False):
        grid, rows = (self.records, self.history_rows) if history else (self.grid, self.rows)
        if existing and not grid.selectedItems():
            return
        row = rows[grid.currentRow()] if existing else None
        owner = self.device.currentData() if history else None
        if history and owner is None:
            return
        dialog = Editor(self, self.service, row, owner)
        if dialog.exec():
            if history:
                if self.remote:
                    self.refresh()
                self.reload_history(dialog.row_id)
            else:
                self.filters = {}
                self.keyword.clear()
                self.refresh(dialog.row_id)

    @guarded
    def delete(self, history=False):
        grid, rows = (self.records, self.history_rows) if history else (self.grid, self.rows)
        if not grid.selectedItems():
            return
        row = rows[grid.currentRow()]
        target = (f"{self.device.currentText()} 于 {row['maintained_at']} 的养护记录"
                  if history else f"设备 {row['equipment_no']} · {row['name']}")
        choice = QMessageBox.StandardButton
        if QMessageBox.question(self, "确认删除", f"确定删除{target}？此操作无法撤销。",
                                choice.Yes | choice.No, choice.No) != choice.Yes:
            return
        self.service.remove(row["id"], self.device.currentData() if history else None)
        self.refresh()

    @guarded
    def stats(self):
        rows = self.service.totals(self.road.currentData(), self.kind.currentData())
        self.groups.fill(rows, ("equipment_type", "total"))
        self.total.setText(f"{sum(r['total'] for r in rows)} 台")
        self.type_count.setText(f"{sum(r['total'] > 0 for r in rows)} 类")

    def drill(self, row, col):
        self.keyword.clear()
        self.filters = dict(highway=self.road.currentData(),
                            kind=self.groups.item(row, 0).text())
        self.tabs.setCurrentIndex(0)
        self.reload_equipment()

    @guarded
    def load_demo(self):
        self.service.demo()
        self.reset()
        self.refresh()
        if self.tabs.currentIndex() != 3:
            self.tabs.setCurrentIndex(0)
