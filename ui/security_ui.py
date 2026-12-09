"""Protection & Security page: demo users, RBAC roles, access control matrix and access testing."""
from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QInputDialog, QLineEdit

from core.process_model import ValidationError
from core.security_manager import DISCLAIMER, PERMISSIONS
from ui import styles
from ui.components.widgets import (BasePage, Card, badge, button, confirm, fill_table, hbox, info_banner, label,
                                   make_table, set_badge, show_error, vbox)


class SecurityPage(BasePage):
    title = "Protection & Security"

    def __init__(self, state):
        super().__init__(state)
        self.sec = state.security
        self.heading("Protection & Security", "Users, roles, permissions and access checks.")
        self.root.addWidget(info_banner(DISCLAIMER))

        # --- users
        self.users_t = make_table(["User", "Role", "Password"])
        self.users_t.setMinimumHeight(170)
        self.u_name = QLineEdit(); self.u_name.setPlaceholderText("Username")
        self.u_pass = QLineEdit(); self.u_pass.setPlaceholderText("Password (min 6)"); self.u_pass.setEchoMode(QLineEdit.Password)
        self.u_role = QComboBox()
        uc = Card("Demo users", "Passwords are stored only as salted PBKDF2-SHA256 hashes.")
        uc.add(self.users_t)
        uc.add(hbox(self.u_name, self.u_pass, self.u_role))
        uc.add(hbox(button("Add user", "primary", "plus", self._add_user),
                    button("Change role", on_click=self._change_role),
                    button("Delete user", "danger", "trash", self._delete_user), None))

        # --- roles
        self.roles_t = make_table(["Role", "Read", "Write", "Execute"])
        self.roles_t.setMinimumHeight(170)
        rc = Card("Roles (RBAC)", "A role caps what its members may ever do.")
        rc.add(self.roles_t)
        self.root.addLayout(hbox(uc, rc, spacing=16))

        # --- login demo
        self.l_user = QComboBox(); self.l_pass = QLineEdit(); self.l_pass.setEchoMode(QLineEdit.Password)
        self.l_pass.setPlaceholderText("Password")
        self.l_result = badge("Not signed in")
        lc = Card("Authentication demo", "Try admin / admin123, alice / alice123 or bob / bob12345.")
        lc.add(hbox(self.l_user, self.l_pass, button("Sign in", "primary", on_click=self._login), self.l_result, None))
        self.root.addWidget(lc)

        # --- ACM
        self.acm = make_table(["User"])
        self.acm.setMinimumHeight(190)
        self.res_name = QLineEdit(); self.res_name.setPlaceholderText("New resource, e.g. salary.xlsx")
        self.p_user = QComboBox(); self.p_res = QComboBox()
        self.perm_boxes = {p: QCheckBox(p.capitalize()) for p in PERMISSIONS}
        ac = Card("Access control matrix", "Rows = users, columns = resources. r/w/x = read / write / execute.")
        ac.add(self.acm)
        ac.add(hbox(self.res_name, self.owner_combo(), button("Add resource", on_click=self._add_resource), None))
        ac.add(hbox(label("Set permissions", role="muted"), self.p_user, self.p_res, *self.perm_boxes.values(),
                    button("Apply", "primary", on_click=self._set_perms), None))
        self.root.addWidget(ac)

        # --- access test
        self.t_user = QComboBox(); self.t_res = QComboBox(); self.t_perm = QComboBox()
        self.t_perm.addItems([p.capitalize() for p in PERMISSIONS])
        self.verdict = badge("-")
        self.verdict_text = label("", wrap=True)
        tc = Card("Test an access request")
        tc.add(hbox(self.t_user, self.t_res, self.t_perm, button("Check access", "primary", on_click=self._test), self.verdict, None))
        tc.add(self.verdict_text)
        self.root.addWidget(tc)
        self.refresh_all()

    def owner_combo(self) -> QComboBox:
        self.r_owner = QComboBox()
        return self.r_owner

    # ---- refresh ---------------------------------------------------------------------
    def refresh_all(self) -> None:
        users = sorted(self.sec.users)
        resources = sorted(self.sec.acl)
        for cb in (self.l_user, self.p_user, self.t_user, self.r_owner):
            cur = cb.currentText(); cb.clear(); cb.addItems(users)
            if cur in users: cb.setCurrentText(cur)
        for cb in (self.p_res, self.t_res):
            cur = cb.currentText(); cb.clear(); cb.addItems(resources)
            if cur in resources: cb.setCurrentText(cur)
        self.u_role.clear(); self.u_role.addItems(sorted(self.sec.roles))
        fill_table(self.users_t, [[u, self.sec.users[u]["role"], "hashed (pbkdf2)"] for u in users])
        fill_table(self.roles_t, [[r, *["yes" if p in perms else "-" for p in PERMISSIONS]]
                                  for r, perms in sorted(self.sec.roles.items())])
        m = self.sec.matrix()
        self.acm.setColumnCount(1 + len(resources))
        self.acm.setHorizontalHeaderLabels(["User"] + resources)
        fill_table(self.acm, [[u] + [m[u][r] for r in resources] for u in users])

    # ---- actions ---------------------------------------------------------------------
    def _add_user(self) -> None:
        try:
            self.sec.add_user(self.u_name.text(), self.u_pass.text(), self.u_role.currentText())
        except ValidationError as e:
            return show_error(self, str(e))
        n = self.u_name.text().strip()
        self.state.db.save_user(n, self.sec.users[n]["hash"], self.sec.users[n]["role"])
        self.u_name.clear(); self.u_pass.clear()
        self.refresh_all()

    def _sel_user(self):
        r = self.users_t.currentRow()
        if r < 0:
            show_error(self, "Select a user in the table first.")
            return None
        return self.users_t.item(r, 0).text()

    def _change_role(self) -> None:
        u = self._sel_user()
        if u:
            self.sec.set_role(u, self.u_role.currentText())
            self.state.db.save_user(u, self.sec.users[u]["hash"], self.sec.users[u]["role"])
            self.refresh_all()

    def _delete_user(self) -> None:
        u = self._sel_user()
        if u and confirm(self, f"Delete demo user {u}?"):
            self.sec.remove_user(u)
            self.state.db.delete_user(u)
            self.refresh_all()

    def _login(self) -> None:
        ok = self.sec.authenticate(self.l_user.currentText(), self.l_pass.text())
        set_badge(self.l_result, "Authenticated" if ok else "Authentication failed", "ok" if ok else "bad")
        self.l_pass.clear()

    def _add_resource(self) -> None:
        name, owner = self.res_name.text().strip(), self.r_owner.currentText()
        if not name or not owner:
            return show_error(self, "Enter a resource name and choose an owner.")
        self.sec.add_resource(name, owner)
        self.sec.set_permissions(name, owner, set(PERMISSIONS))
        self.state.db.save_permission(name, owner, set(PERMISSIONS))
        self.res_name.clear()
        self.refresh_all()

    def _set_perms(self) -> None:
        user, res = self.p_user.currentText(), self.p_res.currentText()
        perms = {p for p, b in self.perm_boxes.items() if b.isChecked()}
        try:
            self.sec.set_permissions(res, user, perms)
        except ValidationError as e:
            return show_error(self, str(e))
        self.state.db.save_permission(res, user, perms)
        self.refresh_all()

    def _test(self) -> None:
        try:
            d = self.sec.check_access(self.t_user.currentText(), self.t_res.currentText(), self.t_perm.currentText().lower())
        except ValidationError as e:
            return show_error(self, str(e))
        set_badge(self.verdict, "ACCESS GRANTED" if d.granted else "ACCESS DENIED", "ok" if d.granted else "bad")
        self.verdict_text.setText(f"User <b>{d.user}</b> (role <b>{d.role}</b>) requested <b>{d.permission}</b> on "
                                  f"<b>{d.resource}</b>.<br>{'Reason' if not d.granted else 'Basis'}: {d.reason}")
        self.state.record_history("Security", "Access check", {"user": d.user, "resource": d.resource, "permission": d.permission},
                                  {"granted": d.granted})
