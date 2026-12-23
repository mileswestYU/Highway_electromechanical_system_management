"""Native sign-in for --classic and WebEngine recovery."""
from PySide6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QPushButton, QLabel,
                               QDialogButtonBox)


def sign_in(service, parent=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("高速机电 · 账号登录")
    dialog.setMinimumWidth(420)
    form = QFormLayout(dialog)
    fields = {}
    for key, text in (("username", "用户名"), ("password", "密码"), ("confirm", "确认密码"),
                      ("real_name", "姓名"), ("invitation", "管理员邀请码（可选）")):
        field = QLineEdit()
        if key in ("password", "confirm", "invitation"):
            field.setEchoMode(QLineEdit.EchoMode.Password)
        fields[key] = field
        form.addRow(text, field)
    fields["username"].setPlaceholderText("3–32 位字母、数字、点、下划线或短横线")
    fields["password"].setPlaceholderText("至少 8 位，包含字母和数字")
    status = QLabel()
    status.setWordWrap(True)
    form.addRow(status)
    buttons = QDialogButtonBox()
    button = buttons.addButton("登录", QDialogButtonBox.ButtonRole.AcceptRole)
    button.setDefault(True)
    toggle = QPushButton()
    buttons.addButton(toggle, QDialogButtonBox.ButtonRole.ActionRole)
    form.addRow(buttons)

    def mode(register):
        for key in ("confirm", "real_name", "invitation"):
            form.setRowVisible(fields[key], register)
            fields[key].clear()
        fields["password"].clear()
        button.setText("注册" if register else "登录")
        toggle.setText("返回登录" if register else "注册账号")
        status.clear()

    def submit():
        register = button.text() == "注册"
        data = {key: field.text() for key, field in fields.items() if field.isVisible()}
        if register and data.pop("confirm") != data["password"]:
            status.setText("两次密码输入不一致")
            return
        try:
            service.account("register" if register else "login", data)
            if register:
                mode(False)
                status.setText("注册成功，请登录。")
            else:
                dialog.accept()
        except ValueError as exc:
            status.setText(str(exc))

    toggle.clicked.connect(lambda: mode(button.text() == "登录"))
    buttons.accepted.connect(submit)
    mode(False)
    return dialog.exec()
