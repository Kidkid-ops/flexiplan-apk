import calendar
import inspect
import os
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.dropdown import DropDown
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex, platform

try:
    from notifier import (
        cancel_task_notifications,
        get_data_file_path,
        is_service_alive,
        load_tasks_from_file,
        normalize_task,
        process_reminders,
        save_tasks_to_file,
        send_native_notification,
    )
except ModuleNotFoundError as exc:
    if exc.name != "notifier":
        raise
    from notify_helper import (
        cancel_task_notifications,
        get_data_file_path,
        is_service_alive,
        load_tasks_from_file,
        normalize_task,
        process_reminders,
        save_tasks_to_file,
        send_native_notification,
    )

Window.clearcolor = get_color_from_hex("#F4F6FA")

MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
DAYS_ID = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]
CATEGORIES = ["Akademik", "Pekerjaan", "Organisasi", "Pribadi", "Lainnya"]
REMIND_MODES = [
    ("once", "1x Sekali", "Pengingat 1 kali saat waktu mulai kerja (atau tenggat jika kosong)."),
    ("triple", "3x Bertahap", "Notifikasi 3 kali: mulai kerja, H-15 menit tenggat, dan tepat saat tenggat."),
    ("alarm", "Alarm (Tiap 2m)", "Berbunyi seperti alarm & berulang tiap 2 menit sampai ditekan Matikan Alarm / Selesai."),
]


def request_android_permissions(on_done=None):
    """Meminta izin notifikasi dan getar secara otomatis di Android 13+."""
    if platform == "android":
        try:
            from android.permissions import Permission, request_permissions

            perms = [Permission.VIBRATE]
            if hasattr(Permission, "POST_NOTIFICATIONS"):
                perms.append(Permission.POST_NOTIFICATIONS)
            else:
                perms.append("android.permission.POST_NOTIFICATIONS")

            def _cb(permissions, grant_results):
                if on_done:
                    Clock.schedule_once(lambda dt: on_done(), 0.2)

            request_permissions(perms, _cb)
            return
        except Exception as e:
            print("Gagal meminta izin Android:", e)
    if on_done:
        Clock.schedule_once(lambda dt: on_done(), 0.2)


def start_reminder_service(data_file):
    """Menjalankan Android Foreground Service agar pengingat & alarm tetap hidup saat keluar app."""
    if platform != "android":
        return False
    try:
        from jnius import autoclass

        mActivity = autoclass("org.kivy.android.PythonActivity").mActivity
        service = autoclass("org.test.flexiplan.ServicePengingat")
        service.start(mActivity, str(data_file))
        return True
    except Exception as e:
        print("Gagal menjalankan ServicePengingat:", e)
        return False


def open_android_app_settings():
    """Membuka halaman Info Aplikasi FlexiPlan untuk atur izin Notifikasi & Baterai Tidak Dibatasi."""
    if platform != "android":
        return False
    try:
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Settings = autoclass("android.provider.Settings")
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")

        activity = PythonActivity.mActivity
        pkg = activity.getPackageName()
        intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + pkg))
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        activity.startActivity(intent)
        return True
    except Exception as e:
        print("Gagal membuka pengaturan aplikasi:", e)
        return False


class AutoLabel(Label):
    """Label responsif yang otomatis menyesuaikan tinggi berdasarkan panjang teks."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(width=self._update_width, texture_size=self._update_height)

    def _update_width(self, instance, width):
        if width > 0:
            self.text_size = (width, None)

    def _update_height(self, instance, tex_size):
        if self.size_hint_y is None:
            self.height = tex_size[1]


class CardBox(BoxLayout):
    """Kontainer kartu dengan sudut membulat."""

    def __init__(self, bg_hex="#FFFFFF", border_hex="#E2E8F0", radius=14, **kwargs):
        super().__init__(**kwargs)
        self.bg_color = get_color_from_hex(bg_hex)
        self.border_color = get_color_from_hex(border_hex) if border_hex else None
        self.radius_val = dp(radius)

        with self.canvas.before:
            self._c_bg = Color(*self.bg_color)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius_val])
            if self.border_color:
                self._c_bd = Color(*self.border_color)
                self._line = Line(
                    rounded_rectangle=(self.x, self.y, self.width, self.height, self.radius_val),
                    width=dp(1),
                )
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        if self.border_color:
            self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, self.radius_val)


class StyledButton(Button):
    """Tombol modern dengan sudut membulat dan efek tekan halus."""

    def __init__(self, bg_hex="#4F46E5", text_hex="#FFFFFF", radius=10, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = get_color_from_hex(text_hex)
        self.bold = True
        self._normal_rgba = get_color_from_hex(bg_hex)
        self._down_rgba = [max(0.0, c - 0.12) for c in self._normal_rgba[:3]] + [1.0]
        self._r = dp(radius)

        with self.canvas.before:
            self._c = Color(*self._normal_rgba)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._r])
        self.bind(pos=self._sync, size=self._sync, state=self._on_state)

    def set_theme(self, bg_hex, text_hex):
        self._normal_rgba = get_color_from_hex(bg_hex)
        self._down_rgba = [max(0.0, c - 0.12) for c in self._normal_rgba[:3]] + [1.0]
        self._c.rgba = self._down_rgba if self.state == "down" else self._normal_rgba
        self.color = get_color_from_hex(text_hex)

    def _sync(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _on_state(self, instance, value):
        self._c.rgba = self._down_rgba if value == "down" else self._normal_rgba


class LightSpinnerOption(SpinnerOption):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = get_color_from_hex("#FFFFFF")
        self.color = get_color_from_hex("#1E293B")
        self.font_size = sp(13)
        self.height = dp(38)


class ScrollDropDown(DropDown):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.max_height = dp(210)
        self.bar_width = dp(4)


class StyledSpinner(Spinner):
    def __init__(self, bg_hex="#F8FAFC", text_hex="#1E293B", **kwargs):
        kwargs.setdefault("option_cls", LightSpinnerOption)
        kwargs.setdefault("dropdown_cls", ScrollDropDown)
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = get_color_from_hex(bg_hex)
        self.color = get_color_from_hex(text_hex)
        self.bold = True
        self.font_size = sp(13)


class DateTimePickerBox(BoxLayout):
    """Pemilih tanggal dan jam interaktif berbasis Spinner (tanpa ketik manual)."""

    def __init__(self, initial_dt, accent_bg="#EEF2FF", accent_fg="#312E81", **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6), **kwargs)
        self.bind(minimum_height=self.setter("height"))
        self._updating = False
        self.accent_fg = accent_fg

        years = [str(y) for y in range(datetime.now().year, datetime.now().year + 5)]
        hours = [f"{h:02d}" for h in range(24)]
        minutes = [f"{m:02d}" for m in range(60)]

        # Baris Tanggal: Hari / Bulan / Tahun
        date_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(6))
        self.sp_day = StyledSpinner(
            bg_hex=accent_bg,
            text_hex=accent_fg,
            values=[f"{d:02d}" for d in range(1, 32)],
            size_hint_x=0.7,
        )
        self.sp_month = StyledSpinner(bg_hex=accent_bg, text_hex=accent_fg, values=MONTHS_ID, size_hint_x=1.0)
        self.sp_year = StyledSpinner(bg_hex=accent_bg, text_hex=accent_fg, values=years, size_hint_x=1.0)

        date_row.add_widget(self.sp_day)
        date_row.add_widget(self.sp_month)
        date_row.add_widget(self.sp_year)
        self.add_widget(date_row)

        # Baris Jam: Jam : Menit
        time_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(6))
        lbl_jam = Label(
            text="Pukul:",
            font_size=sp(12.5),
            bold=True,
            color=get_color_from_hex("#475569"),
            size_hint_x=0.55,
            halign="left",
            valign="middle",
        )
        lbl_jam.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        self.sp_hour = StyledSpinner(bg_hex=accent_bg, text_hex=accent_fg, values=hours, size_hint_x=0.8)
        colon = Label(text=":", font_size=sp(16), bold=True, color=get_color_from_hex("#334155"), size_hint_x=0.2)
        self.sp_minute = StyledSpinner(bg_hex=accent_bg, text_hex=accent_fg, values=minutes, size_hint_x=0.8)

        time_row.add_widget(lbl_jam)
        time_row.add_widget(self.sp_hour)
        time_row.add_widget(colon)
        time_row.add_widget(self.sp_minute)
        self.add_widget(time_row)

        self.preview_lbl = AutoLabel(
            text="",
            font_size=sp(11.8),
            color=get_color_from_hex("#475569"),
            size_hint_y=None,
            halign="left",
        )
        self.add_widget(self.preview_lbl)

        self.set_datetime(initial_dt)

        for sp_w in (self.sp_day, self.sp_month, self.sp_year, self.sp_hour, self.sp_minute):
            sp_w.bind(text=self._on_change)

    def _sync_days(self):
        if not self.sp_year.text.isdigit() or self.sp_month.text not in MONTHS_ID:
            return
        year = int(self.sp_year.text)
        month = MONTHS_ID.index(self.sp_month.text) + 1
        max_day = calendar.monthrange(year, month)[1]
        self.sp_day.values = [f"{d:02d}" for d in range(1, max_day + 1)]
        if self.sp_day.text.isdigit() and int(self.sp_day.text) > max_day:
            self.sp_day.text = f"{max_day:02d}"

    def _update_preview(self):
        dt = self.get_datetime()
        day_name = DAYS_ID[dt.weekday()]
        month_name = MONTHS_ID[dt.month - 1]
        self.preview_lbl.text = (
            f"Terpilih: {day_name}, {dt.day:02d} {month_name} {dt.year} • pukul {dt.strftime('%H:%M')}"
        )

    def _on_change(self, instance, value):
        if self._updating:
            return
        self._updating = True
        try:
            if instance in (self.sp_month, self.sp_year):
                self._sync_days()
            self._update_preview()
        finally:
            self._updating = False

    def set_datetime(self, dt):
        self._updating = True
        try:
            yr_str = str(dt.year)
            if yr_str not in self.sp_year.values:
                self.sp_year.values = list(self.sp_year.values) + [yr_str]
            self.sp_year.text = yr_str
            self.sp_month.text = MONTHS_ID[dt.month - 1]
            self._sync_days()
            self.sp_day.text = f"{dt.day:02d}"
            self.sp_hour.text = f"{dt.hour:02d}"
            self.sp_minute.text = f"{dt.minute:02d}"
            self._update_preview()
        finally:
            self._updating = False

    def get_datetime(self):
        year = int(self.sp_year.text)
        month = MONTHS_ID.index(self.sp_month.text) + 1
        max_day = calendar.monthrange(year, month)[1]
        day = min(int(self.sp_day.text), max_day)
        hour = int(self.sp_hour.text)
        minute = int(self.sp_minute.text)
        return datetime(year, month, day, hour, minute)


class FlexiPlanApp(App):
    def build(self):
        self.title = "FlexiPlan"
        self.data_file = get_data_file_path(self.user_data_dir)
        self._last_file_mtime = 0.0

        self.tasks = self.load_tasks()
        self.current_tab = "dashboard"
        self.schedule_filter = "Semua"
        self.selected_urgency = "Normal"
        self.selected_category = "Akademik"
        self.selected_remind_mode = "alarm"

        # Minta izin & langsung hidupkan Foreground Service
        request_android_permissions(on_done=lambda: start_reminder_service(self.data_file))
        start_reminder_service(self.data_file)

        # Tata letak akar
        self.root_layout = BoxLayout(orientation="vertical")

        # 1. Header Atas
        header = CardBox(
            bg_hex="#4F46E5",
            border_hex=None,
            radius=0,
            orientation="vertical",
            size_hint_y=None,
            height=dp(74),
            padding=[dp(18), dp(12), dp(18), dp(10)],
            spacing=dp(2),
        )
        title_lbl = Label(
            text="FlexiPlan",
            font_size=sp(21),
            bold=True,
            color=get_color_from_hex("#FFFFFF"),
            halign="left",
            valign="middle",
        )
        title_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        subtitle_lbl = Label(
            text="Atur Jadwal, Prioritas & Alarm Pengingat",
            font_size=sp(12),
            color=get_color_from_hex("#E0E7FF"),
            halign="left",
            valign="middle",
        )
        subtitle_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        header.add_widget(title_lbl)
        header.add_widget(subtitle_lbl)
        self.root_layout.add_widget(header)

        # 2. Area Konten Utama
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(3))
        self.content_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            padding=[dp(14), dp(14), dp(14), dp(24)],
            spacing=dp(12),
        )
        self.content_box.bind(minimum_height=self.content_box.setter("height"))
        self.scroll.add_widget(self.content_box)
        self.root_layout.add_widget(self.scroll)

        # 3. Navigasi Bawah (4 Tab)
        nav_bar = CardBox(
            bg_hex="#FFFFFF",
            border_hex="#CBD5E1",
            radius=0,
            orientation="horizontal",
            size_hint_y=None,
            height=dp(60),
            padding=[dp(8), dp(8), dp(8), dp(8)],
            spacing=dp(6),
        )
        self.nav_buttons = {}
        tabs = [
            ("dashboard", "Beranda"),
            ("add", "+ Tambah"),
            ("weekly", "Mingguan"),
            ("guide", "Panduan"),
        ]
        for key, label in tabs:
            btn = StyledButton(
                text=label,
                font_size=sp(12.5),
                bg_hex="#4F46E5" if key == self.current_tab else "#F1F5F9",
                text_hex="#FFFFFF" if key == self.current_tab else "#475569",
                radius=10,
            )
            btn.bind(on_release=lambda inst, k=key: self.switch_tab(k))
            self.nav_buttons[key] = btn
            nav_bar.add_widget(btn)

        self.root_layout.add_widget(nav_bar)

        self.render_current_tab()
        Clock.schedule_interval(self.check_reminders, 10)
        return self.root_layout

    def on_pause(self):
        start_reminder_service(self.data_file)
        return True

    def on_resume(self):
        self.reload_tasks_from_disk()
        if self.current_tab in ("dashboard", "weekly", "guide"):
            self.render_current_tab()

    # ---------------- PENYIMPANAN & LOGIKA PRIORITAS ----------------

    def _update_mtime(self):
        try:
            self._last_file_mtime = os.path.getmtime(self.data_file)
        except Exception:
            self._last_file_mtime = 0.0

    def reload_tasks_from_disk(self):
        fresh = load_tasks_from_file(self.data_file)
        if fresh is not None:
            self.tasks = fresh
            self._update_mtime()
            return True
        return False

    def load_tasks(self):
        data = load_tasks_from_file(self.data_file)
        if data is not None:
            self._update_mtime()
            return data

        old_path = os.path.join(self.user_data_dir, "flexiplan_tasks.json")
        if old_path != self.data_file:
            old_data = load_tasks_from_file(old_path)
            if old_data is not None:
                self.save_tasks(old_data)
                return old_data

        now = datetime.now()
        default_tasks = [
            normalize_task(
                {
                    "id": 1,
                    "title": "Menyelesaikan Laporan Praktikum",
                    "category": "Akademik",
                    "work_time": (now + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
                    "deadline": (now + timedelta(hours=4)).strftime("%Y-%m-%d %H:%M"),
                    "urgency": "Penting",
                    "status": "Aktif",
                    "remind_mode": "alarm",
                }
            ),
            normalize_task(
                {
                    "id": 2,
                    "title": "Menyusun Target Rencana Mingguan",
                    "category": "Pribadi",
                    "work_time": (now + timedelta(days=1)).strftime("%Y-%m-%d 08:30"),
                    "deadline": (now + timedelta(days=2)).strftime("%Y-%m-%d 17:00"),
                    "urgency": "Normal",
                    "status": "Aktif",
                    "remind_mode": "triple",
                }
            ),
        ]
        self.save_tasks(default_tasks)
        return default_tasks

    def save_tasks(self, data=None):
        if data is not None:
            self.tasks = data
        save_tasks_to_file(self.data_file, self.tasks)
        self._update_mtime()

    def calculate_priority(self, task):
        try:
            dt = datetime.strptime(task["deadline"], "%Y-%m-%d %H:%M")
            hours_left = (dt - datetime.now()).total_seconds() / 3600.0
        except Exception:
            hours_left = 72.0

        urgency = task.get("urgency", "Normal")
        if hours_left <= 24 or (hours_left <= 36 and urgency == "Penting"):
            return (1, "Mendesak", "#FEE2E2", "#DC2626")
        elif hours_left <= 72 or urgency == "Penting":
            return (2, "Penting", "#FEF3C7", "#D97706")
        else:
            return (3, "Normal", "#DCFCE7", "#16A34A")

    def get_sorted_tasks(self, only_active=False):
        filtered = [t for t in self.tasks if (not only_active or t.get("status") == "Aktif")]
        return sorted(
            filtered,
            key=lambda t: (
                0 if t.get("status") == "Aktif" else 1,
                0 if t.get("alarm_ringing") else 1,
                self.calculate_priority(t)[0],
                t.get("work_time") or t.get("deadline", "9999-12-31 23:59"),
            ),
        )

    def remind_mode_label(self, mode):
        for key, label, _ in REMIND_MODES:
            if key == mode:
                return label
        return "Alarm (Tiap 2m)"

    # ---------------- NAVIGASI TAB ----------------

    def switch_tab(self, tab_key):
        self.current_tab = tab_key
        for k, btn in self.nav_buttons.items():
            is_active = k == tab_key
            btn.set_theme("#4F46E5" if is_active else "#F1F5F9", "#FFFFFF" if is_active else "#475569")
        self.scroll.scroll_y = 1.0
        self.render_current_tab()

    def render_current_tab(self):
        self.content_box.clear_widgets()
        if self.current_tab == "dashboard":
            self.build_dashboard_view()
        elif self.current_tab == "add":
            self.build_add_view()
        elif self.current_tab == "weekly":
            self.build_weekly_view()
        elif self.current_tab == "guide":
            self.build_guide_view()

    # ---------------- 1. TAMPILAN BERANDA ----------------

    def build_dashboard_view(self):
        active_tasks = [t for t in self.tasks if t.get("status") == "Aktif"]
        done_tasks = [t for t in self.tasks if t.get("status") == "Selesai"]
        urgent_count = sum(1 for t in active_tasks if self.calculate_priority(t)[1] == "Mendesak")

        stats_grid = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, height=dp(82))
        stat_items = [
            ("Aktif", str(len(active_tasks)), "#EEF2FF", "#4F46E5"),
            ("Mendesak", str(urgent_count), "#FEF2F2", "#DC2626"),
            ("Selesai", str(len(done_tasks)), "#ECFDF5", "#059669"),
        ]
        for label_txt, num_txt, bg, fg in stat_items:
            card = CardBox(
                bg_hex=bg,
                border_hex=bg,
                radius=12,
                orientation="vertical",
                padding=[dp(8), dp(10), dp(8), dp(10)],
            )
            card.add_widget(Label(text=num_txt, font_size=sp(22), bold=True, color=get_color_from_hex(fg)))
            card.add_widget(Label(text=label_txt, font_size=sp(12), bold=True, color=get_color_from_hex("#475569")))
            stats_grid.add_widget(card)
        self.content_box.add_widget(stats_grid)

        quick_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        btn_new = StyledButton(text="+ Kegiatan Baru", font_size=sp(13), bg_hex="#4F46E5", text_hex="#FFFFFF", radius=10)
        btn_new.bind(on_release=lambda x: self.switch_tab("add"))

        btn_test_notif = StyledButton(text="Tes Alarm", font_size=sp(13), bg_hex="#0EA5E9", text_hex="#FFFFFF", radius=10)
        btn_test_notif.bind(on_release=self.trigger_test_notification)

        quick_row.add_widget(btn_new)
        quick_row.add_widget(btn_test_notif)
        self.content_box.add_widget(quick_row)

        self.content_box.add_widget(
            AutoLabel(
                text="Daftar Prioritas & Alarm Kegiatan",
                font_size=sp(16),
                bold=True,
                color=get_color_from_hex("#1E293B"),
                size_hint_y=None,
                halign="left",
            )
        )

        sorted_active = self.get_sorted_tasks(only_active=True)
        if not sorted_active:
            empty_card = CardBox(
                bg_hex="#FFFFFF",
                border_hex="#E2E8F0",
                radius=14,
                orientation="vertical",
                size_hint_y=None,
                padding=dp(18),
                spacing=dp(6),
            )
            empty_card.bind(minimum_height=empty_card.setter("height"))
            empty_card.add_widget(
                AutoLabel(
                    text="Semua kegiatan aktif sudah selesai!",
                    font_size=sp(14.5),
                    bold=True,
                    color=get_color_from_hex("#1E293B"),
                    size_hint_y=None,
                    halign="center",
                )
            )
            empty_card.add_widget(
                AutoLabel(
                    text="Ketuk '+ Kegiatan Baru' untuk mengatur jadwal berikutnya.",
                    font_size=sp(12.5),
                    color=get_color_from_hex("#64748B"),
                    size_hint_y=None,
                    halign="center",
                )
            )
            self.content_box.add_widget(empty_card)
        else:
            for task in sorted_active:
                self.content_box.add_widget(self.create_task_card(task))

    def create_task_card(self, task):
        _, prio_label, badge_bg, badge_fg = self.calculate_priority(task)
        is_done = task.get("status") == "Selesai"
        is_ringing = (not is_done) and bool(task.get("alarm_ringing"))

        card = CardBox(
            bg_hex="#FEF2F2" if is_ringing else ("#F8FAFC" if is_done else "#FFFFFF"),
            border_hex="#DC2626" if is_ringing else "#E2E8F0",
            radius=14,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(14),
            spacing=dp(7),
        )
        card.bind(minimum_height=card.setter("height"))

        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26), spacing=dp(8))
        cat_lbl = Label(
            text=task.get("category", "Akademik"),
            font_size=sp(11.5),
            bold=True,
            color=get_color_from_hex("#64748B"),
            halign="left",
            valign="middle",
        )
        cat_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        badge_text = "ALARM AKTIF" if is_ringing else ("Selesai" if is_done else prio_label)
        badge = CardBox(
            bg_hex="#DC2626" if is_ringing else ("#E2E8F0" if is_done else badge_bg),
            border_hex=None,
            radius=8,
            size_hint=(None, None),
            size=(dp(98 if is_ringing else 86), dp(24)),
        )
        badge.add_widget(
            Label(
                text=badge_text,
                font_size=sp(10.8),
                bold=True,
                color=get_color_from_hex("#FFFFFF" if is_ringing else ("#475569" if is_done else badge_fg)),
            )
        )
        top_row.add_widget(cat_lbl)
        top_row.add_widget(badge)
        card.add_widget(top_row)

        card.add_widget(
            AutoLabel(
                text=task.get("title", "-"),
                font_size=sp(15),
                bold=True,
                color=get_color_from_hex("#64748B" if is_done else "#1E293B"),
                size_hint_y=None,
                halign="left",
            )
        )

        work_str = task.get("work_time", "").strip()
        if work_str:
            card.add_widget(
                AutoLabel(
                    text=f"Jadwal Kerjakan: {work_str}",
                    font_size=sp(12.2),
                    bold=True,
                    color=get_color_from_hex("#64748B" if is_done else "#4F46E5"),
                    size_hint_y=None,
                    halign="left",
                )
            )

        card.add_widget(
            AutoLabel(
                text=f"Batas Tenggat: {task.get('deadline', '-')}   |   Pengingat: {self.remind_mode_label(task.get('remind_mode', 'alarm'))}",
                font_size=sp(11.8),
                color=get_color_from_hex("#475569"),
                size_hint_y=None,
                halign="left",
            )
        )

        if is_ringing:
            btn_stop_alarm = StyledButton(
                text="Matikan Alarm Berulang",
                font_size=sp(12.5),
                bg_hex="#DC2626",
                text_hex="#FFFFFF",
                radius=9,
                size_hint_y=None,
                height=dp(38),
            )
            btn_stop_alarm.bind(on_release=lambda x, tid=task["id"]: self.ack_alarm(tid))
            card.add_widget(btn_stop_alarm)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36), spacing=dp(6))
        if not is_done:
            btn_done = StyledButton(text="Selesai", font_size=sp(12), bg_hex="#10B981", text_hex="#FFFFFF", radius=8)
            btn_done.bind(on_release=lambda x, tid=task["id"]: self.mark_task_done(tid))

            btn_resched = StyledButton(text="Reschedule", font_size=sp(12), bg_hex="#F59E0B", text_hex="#FFFFFF", radius=8)
            btn_resched.bind(on_release=lambda x, t=task: self.open_reschedule_popup(t))

            btn_row.add_widget(btn_done)
            btn_row.add_widget(btn_resched)

        btn_del = StyledButton(
            text="Hapus",
            font_size=sp(12),
            bg_hex="#EF4444",
            text_hex="#FFFFFF",
            radius=8,
            size_hint_x=0.65 if not is_done else 1.0,
        )
        btn_del.bind(on_release=lambda x, tid=task["id"]: self.delete_task(tid))
        btn_row.add_widget(btn_del)

        card.add_widget(btn_row)
        return card

    # ---------------- 2. TAMPILAN TAMBAH KEGIATAN ----------------

    def build_add_view(self):
        form_card = CardBox(
            bg_hex="#FFFFFF",
            border_hex="#E2E8F0",
            radius=14,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(16),
            spacing=dp(10),
        )
        form_card.bind(minimum_height=form_card.setter("height"))

        form_card.add_widget(
            AutoLabel(
                text="Tambah Kegiatan Baru",
                font_size=sp(17),
                bold=True,
                color=get_color_from_hex("#1E293B"),
                size_hint_y=None,
                halign="left",
            )
        )

        # Nama Kegiatan
        form_card.add_widget(
            AutoLabel(
                text="Nama Kegiatan",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        self.inp_title = TextInput(
            hint_text="Contoh: Laporan Praktikum / Rapat Panitia",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            padding=[dp(12), dp(11), dp(12), dp(11)],
            font_size=sp(13.5),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        form_card.add_widget(self.inp_title)

        # Pilihan Kategori Praktis
        form_card.add_widget(
            AutoLabel(
                text="Kategori Kegiatan (Pilih Cepat)",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        cat_grid = GridLayout(cols=3, spacing=dp(6), size_hint_y=None, height=dp(82))
        self.cat_buttons = {}
        for cat in CATEGORIES:
            is_sel = self.selected_category == cat
            cb = StyledButton(
                text=cat,
                font_size=sp(12),
                bg_hex="#4F46E5" if is_sel else "#F1F5F9",
                text_hex="#FFFFFF" if is_sel else "#475569",
                radius=9,
            )
            cb.bind(on_release=lambda x, c=cat: self.set_category(c))
            self.cat_buttons[cat] = cb
            cat_grid.add_widget(cb)
        form_card.add_widget(cat_grid)

        self.custom_cat_slot = BoxLayout(orientation="vertical", size_hint_y=None, height=0)
        self.inp_custom_category = TextInput(
            hint_text="Ketik nama kategori lainnya...",
            multiline=False,
            size_hint_y=None,
            height=dp(42),
            padding=[dp(12), dp(10), dp(12), dp(10)],
            font_size=sp(13),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        self.custom_cat_slot.add_widget(self.inp_custom_category)
        if self.selected_category == "Lainnya":
            self.custom_cat_slot.height = dp(42)
        else:
            self.custom_cat_slot.clear_widgets()
        form_card.add_widget(self.custom_cat_slot)

        # --- BAGIAN 1: JADWAL MULAI MENGERJAKAN (SPINNER) ---
        work_box = CardBox(
            bg_hex="#F8FAFF",
            border_hex="#C7D2FE",
            radius=12,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(12),
            spacing=dp(7),
        )
        work_box.bind(minimum_height=work_box.setter("height"))
        work_box.add_widget(
            AutoLabel(
                text="1. Kapan Mulai Dikerjakan?",
                font_size=sp(13),
                bold=True,
                color=get_color_from_hex("#4F46E5"),
                size_hint_y=None,
                halign="left",
            )
        )
        work_preset_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(34), spacing=dp(6))
        for w_label, w_delta in [
            ("+2 Menit", timedelta(minutes=2)),
            ("+1 Jam", timedelta(hours=1)),
            ("Malam 19:00", "tonight"),
        ]:
            wb = StyledButton(text=w_label, font_size=sp(11.5), bg_hex="#E0E7FF", text_hex="#3730A3", radius=8)
            wb.bind(on_release=lambda x, d=w_delta: self.apply_work_preset(d))
            work_preset_row.add_widget(wb)
        work_box.add_widget(work_preset_row)

        default_work_dt = datetime.now() + timedelta(hours=1)
        self.work_picker = DateTimePickerBox(default_work_dt, accent_bg="#E0E7FF", accent_fg="#312E81")
        work_box.add_widget(self.work_picker)
        form_card.add_widget(work_box)

        # --- BAGIAN 2: BATAS TENGGAT / DEADLINE (SPINNER) ---
        due_box = CardBox(
            bg_hex="#FFF8F8",
            border_hex="#FECACA",
            radius=12,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(12),
            spacing=dp(7),
        )
        due_box.bind(minimum_height=due_box.setter("height"))
        due_box.add_widget(
            AutoLabel(
                text="2. Batas Tenggat / Deadline Pengumpulan",
                font_size=sp(13),
                bold=True,
                color=get_color_from_hex("#DC2626"),
                size_hint_y=None,
                halign="left",
            )
        )
        due_preset_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(34), spacing=dp(6))
        for p_label, p_delta in [
            ("+3 Jam", timedelta(hours=3)),
            ("Besok 08:00", "tomorrow"),
            ("+3 Hari", timedelta(days=3)),
        ]:
            b = StyledButton(text=p_label, font_size=sp(11.5), bg_hex="#FEE2E2", text_hex="#991B1B", radius=8)
            b.bind(on_release=lambda x, d=p_delta: self.apply_due_preset(d))
            due_preset_row.add_widget(b)
        due_box.add_widget(due_preset_row)

        default_due_dt = datetime.now() + timedelta(hours=3)
        self.due_picker = DateTimePickerBox(default_due_dt, accent_bg="#FEE2E2", accent_fg="#7F1D1D")
        due_box.add_widget(self.due_picker)
        form_card.add_widget(due_box)

        # --- PILIHAN FREKUENSI PENGINGAT / ALARM ---
        form_card.add_widget(
            AutoLabel(
                text="Frekuensi Pengingat / Alarm",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        rem_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(6))
        self.remind_buttons = {}
        for m_key, m_label, _ in REMIND_MODES:
            is_sel = self.selected_remind_mode == m_key
            rb = StyledButton(
                text=m_label,
                font_size=sp(11.2),
                bg_hex="#DC2626" if (is_sel and m_key == "alarm") else ("#4F46E5" if is_sel else "#F1F5F9"),
                text_hex="#FFFFFF" if is_sel else "#475569",
                radius=9,
            )
            rb.bind(on_release=lambda x, mk=m_key: self.set_remind_mode(mk))
            self.remind_buttons[m_key] = rb
            rem_row.add_widget(rb)
        form_card.add_widget(rem_row)

        self.remind_desc_lbl = AutoLabel(
            text=self._get_remind_desc(self.selected_remind_mode),
            font_size=sp(11.5),
            color=get_color_from_hex("#64748B"),
            size_hint_y=None,
            halign="left",
        )
        form_card.add_widget(self.remind_desc_lbl)

        # Tingkat Urgensi
        form_card.add_widget(
            AutoLabel(
                text="Bobot Kepentingan (Untuk Prioritas Otomatis)",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        urg_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(8))
        self.urg_buttons = {}
        for u_name in ["Normal", "Penting"]:
            ub = StyledButton(
                text=u_name,
                font_size=sp(13),
                bg_hex="#4F46E5" if self.selected_urgency == u_name else "#F1F5F9",
                text_hex="#FFFFFF" if self.selected_urgency == u_name else "#475569",
                radius=9,
            )
            ub.bind(on_release=lambda x, name=u_name: self.set_urgency(name))
            self.urg_buttons[u_name] = ub
            urg_row.add_widget(ub)
        form_card.add_widget(urg_row)

        btn_save = StyledButton(
            text="Simpan & Aktifkan Alarm",
            font_size=sp(14),
            bg_hex="#4F46E5",
            text_hex="#FFFFFF",
            radius=10,
            size_hint_y=None,
            height=dp(46),
        )
        btn_save.bind(on_release=self.save_new_task)
        form_card.add_widget(btn_save)

        self.content_box.add_widget(form_card)

    def _get_remind_desc(self, mode_key):
        for k, _, desc in REMIND_MODES:
            if k == mode_key:
                return desc
        return ""

    def set_category(self, cat_name):
        self.selected_category = cat_name
        for k, btn in self.cat_buttons.items():
            active = k == cat_name
            btn.set_theme("#4F46E5" if active else "#F1F5F9", "#FFFFFF" if active else "#475569")
        self.custom_cat_slot.clear_widgets()
        if cat_name == "Lainnya":
            self.custom_cat_slot.add_widget(self.inp_custom_category)
            self.custom_cat_slot.height = dp(42)
        else:
            self.custom_cat_slot.height = 0

    def set_remind_mode(self, mode_key):
        self.selected_remind_mode = mode_key
        for k, btn in self.remind_buttons.items():
            active = k == mode_key
            bg = "#DC2626" if (active and k == "alarm") else ("#4F46E5" if active else "#F1F5F9")
            btn.set_theme(bg, "#FFFFFF" if active else "#475569")
        self.remind_desc_lbl.text = self._get_remind_desc(mode_key)

    def apply_work_preset(self, delta_or_mode):
        now = datetime.now()
        if delta_or_mode == "tonight":
            target = now.replace(hour=19, minute=0, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
        else:
            target = now + delta_or_mode
        self.work_picker.set_datetime(target)
        if self.due_picker.get_datetime() <= target:
            self.due_picker.set_datetime(target + timedelta(hours=1))

    def apply_due_preset(self, delta_or_mode):
        now = datetime.now()
        if delta_or_mode == "tomorrow":
            target = (now + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
        else:
            target = now + delta_or_mode
        self.due_picker.set_datetime(target)

    def set_urgency(self, name):
        self.selected_urgency = name
        for k, btn in self.urg_buttons.items():
            active = k == name
            btn.set_theme("#4F46E5" if active else "#F1F5F9", "#FFFFFF" if active else "#475569")

    def save_new_task(self, instance):
        title = self.inp_title.text.strip()
        if not title:
            self.show_info_popup("Data Belum Lengkap", "Silakan isi nama kegiatan terlebih dahulu.")
            return

        if self.selected_category == "Lainnya":
            category = self.inp_custom_category.text.strip() or "Lainnya"
        else:
            category = self.selected_category

        work_dt = self.work_picker.get_datetime()
        due_dt = self.due_picker.get_datetime()

        if work_dt > due_dt:
            self.show_info_popup(
                "Waktu Tidak Sesuai",
                "Jadwal mulai mengerjakan tidak boleh lebih lambat dari batas tenggat (deadline).",
            )
            return

        self.reload_tasks_from_disk()
        new_id = max([int(t.get("id", 0)) for t in self.tasks], default=0) + 1
        self.tasks.append(
            normalize_task(
                {
                    "id": new_id,
                    "title": title,
                    "category": category,
                    "work_time": work_dt.strftime("%Y-%m-%d %H:%M"),
                    "deadline": due_dt.strftime("%Y-%m-%d %H:%M"),
                    "urgency": self.selected_urgency,
                    "status": "Aktif",
                    "remind_mode": self.selected_remind_mode,
                }
            )
        )
        self.save_tasks()
        start_reminder_service(self.data_file)
        self.switch_tab("dashboard")

    # ---------------- 3. TAMPILAN JADWAL MINGGUAN ----------------

    def build_weekly_view(self):
        self.content_box.add_widget(
            AutoLabel(
                text="Jadwal & Riwayat Kegiatan",
                font_size=sp(17),
                bold=True,
                color=get_color_from_hex("#1E293B"),
                size_hint_y=None,
                halign="left",
            )
        )

        filter_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(38), spacing=dp(6))
        for f_name in ["Semua", "Aktif", "Selesai"]:
            fb = StyledButton(
                text=f_name,
                font_size=sp(12.5),
                bg_hex="#4F46E5" if self.schedule_filter == f_name else "#E2E8F0",
                text_hex="#FFFFFF" if self.schedule_filter == f_name else "#334155",
                radius=9,
            )
            fb.bind(on_release=lambda x, fn=f_name: self.set_schedule_filter(fn))
            filter_row.add_widget(fb)
        self.content_box.add_widget(filter_row)

        items = self.get_sorted_tasks(only_active=False)
        if self.schedule_filter != "Semua":
            items = [t for t in items if t.get("status") == self.schedule_filter]

        if not items:
            self.content_box.add_widget(
                AutoLabel(
                    text="Belum ada kegiatan pada kategori filter ini.",
                    font_size=sp(13),
                    color=get_color_from_hex("#64748B"),
                    size_hint_y=None,
                    halign="center",
                )
            )
        else:
            for task in items:
                self.content_box.add_widget(self.create_task_card(task))

    def set_schedule_filter(self, filter_name):
        self.schedule_filter = filter_name
        self.render_current_tab()

    # ---------------- 4. TAMPILAN PANDUAN & LAYANAN LATAR ----------------

    def build_guide_view(self):
        alive = is_service_alive(self.data_file, max_age=45)
        status_text = (
            "Status Layanan Alarm: AKTIF di latar belakang"
            if (platform == "android" and alive)
            else (
                "Status Layanan Alarm: Berjalan lokal di aplikasi"
                if platform != "android"
                else "Status Layanan Alarm: Belum aktif / dibatasi sistem"
            )
        )
        svc_card = CardBox(
            bg_hex="#ECFDF5" if (platform != "android" or alive) else "#FEF3C7",
            border_hex="#A7F3D0" if (platform != "android" or alive) else "#FCD34D",
            radius=14,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(14),
            spacing=dp(8),
        )
        svc_card.bind(minimum_height=svc_card.setter("height"))
        svc_card.add_widget(
            AutoLabel(
                text=status_text,
                font_size=sp(13.5),
                bold=True,
                color=get_color_from_hex("#065F46" if (platform != "android" or alive) else "#92400E"),
                size_hint_y=None,
                halign="left",
            )
        )
        svc_card.add_widget(
            AutoLabel(
                text="Ikon kecil FlexiPlan di bilah status menandakan layanan pengingat tetap berjaga saat aplikasi ditutup.",
                font_size=sp(11.8),
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        svc_btns = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(38), spacing=dp(6))
        btn_restart_svc = StyledButton(
            text="Aktifkan Layanan", font_size=sp(11.5), bg_hex="#4F46E5", text_hex="#FFFFFF", radius=8
        )
        btn_restart_svc.bind(on_release=self.restart_service_ui)
        btn_battery = StyledButton(
            text="Atur Baterai HP", font_size=sp(11.5), bg_hex="#0EA5E9", text_hex="#FFFFFF", radius=8
        )
        btn_battery.bind(on_release=self.open_battery_settings_ui)
        svc_btns.add_widget(btn_restart_svc)
        svc_btns.add_widget(btn_battery)
        svc_card.add_widget(svc_btns)
        self.content_box.add_widget(svc_card)

        steps = [
            (
                "1. Pilih Kategori & Waktu Tanpa Ketik Manual",
                "Ketuk tombol kategori (Akademik/Pekerjaan/Organisasi/Pribadi), lalu pilih tanggal dan jam lewat menu dropdown atau tombol pintasan cepat.",
            ),
            (
                "2. Pilih Frekuensi Pengingat / Alarm",
                "Pilih '1x Sekali', '3x Bertahap', atau 'Alarm (Tiap 2m)'. Pada mode Alarm, pengingat terus berbunyi tiap 2 menit sampai ditekan 'Matikan Alarm' atau 'Selesai'.",
            ),
            (
                "3. Agar Alarm Tetap Bunyi Saat Keluar Aplikasi",
                "Ketuk 'Atur Baterai HP' di atas → pilih Baterai → ubah ke 'Tidak dibatasi' dan pastikan izin Notifikasi aktif.",
            ),
        ]
        for step_title, step_desc in steps:
            sc = CardBox(
                bg_hex="#FFFFFF",
                border_hex="#E2E8F0",
                radius=14,
                orientation="vertical",
                size_hint_y=None,
                padding=dp(14),
                spacing=dp(5),
            )
            sc.bind(minimum_height=sc.setter("height"))
            sc.add_widget(
                AutoLabel(
                    text=step_title,
                    font_size=sp(13.8),
                    bold=True,
                    color=get_color_from_hex("#1E293B"),
                    size_hint_y=None,
                    halign="left",
                )
            )
            sc.add_widget(
                AutoLabel(
                    text=step_desc,
                    font_size=sp(12.2),
                    color=get_color_from_hex("#475569"),
                    size_hint_y=None,
                    halign="left",
                )
            )
            self.content_box.add_widget(sc)

        btn_test = StyledButton(
            text="Uji Coba Suara Alarm Sekarang",
            font_size=sp(14),
            bg_hex="#10B981",
            text_hex="#FFFFFF",
            radius=10,
            size_hint_y=None,
            height=dp(46),
        )
        btn_test.bind(on_release=self.trigger_test_notification)
        self.content_box.add_widget(btn_test)

    def restart_service_ui(self, instance):
        ok = start_reminder_service(self.data_file)
        if ok:
            self.show_info_popup(
                "Layanan Diaktifkan",
                "Layanan latar belakang FlexiPlan sudah dipanggil ulang. Tunggu beberapa detik lalu cek statusnya.",
            )
            Clock.schedule_once(lambda dt: self.render_current_tab(), 3.0)
        else:
            self.show_info_popup(
                "Mode Uji", "Layanan Android hanya aktif saat aplikasi dijalankan sebagai APK di HP Android."
            )

    def open_battery_settings_ui(self, instance):
        if not open_android_app_settings():
            self.show_info_popup("Info", "Buka Pengaturan HP → Aplikasi → FlexiPlan → Baterai → Tidak dibatasi.")

    # ---------------- AKSI KEGIATAN & PENGINGAT ----------------

    def _parse_dt(self, raw_value, fallback_dt):
        try:
            return datetime.strptime(str(raw_value).strip(), "%Y-%m-%d %H:%M")
        except Exception:
            return fallback_dt

    def ack_alarm(self, task_id):
        self.reload_tasks_from_disk()
        for t in self.tasks:
            if int(t.get("id", 0)) == int(task_id):
                stage = t.get("alarm_stage", "")
                if stage == "work":
                    t["work_acked"] = True
                elif stage == "due":
                    t["due_acked"] = True
                else:
                    t["work_acked"] = True
                    t["due_acked"] = True
                t["alarm_ringing"] = False
                t["alarm_stage"] = ""
                break
        cancel_task_notifications(task_id)
        self.save_tasks()
        self.render_current_tab()

    def mark_task_done(self, task_id):
        self.reload_tasks_from_disk()
        for t in self.tasks:
            if int(t.get("id", 0)) == int(task_id):
                t["status"] = "Selesai"
                t["alarm_ringing"] = False
                t["alarm_stage"] = ""
                t["work_acked"] = True
                t["due_acked"] = True
                break
        cancel_task_notifications(task_id)
        self.save_tasks()
        self.render_current_tab()

    def delete_task(self, task_id):
        self.reload_tasks_from_disk()
        self.tasks = [t for t in self.tasks if int(t.get("id", 0)) != int(task_id)]
        cancel_task_notifications(task_id)
        self.save_tasks()
        self.render_current_tab()

    def open_reschedule_popup(self, task):
        now = datetime.now()
        init_work = self._parse_dt(task.get("work_time", ""), now + timedelta(hours=1))
        init_due = self._parse_dt(task.get("deadline", ""), max(init_work + timedelta(hours=1), now + timedelta(hours=3)))

        root = CardBox(
            bg_hex="#FFFFFF",
            border_hex="#E2E8F0",
            radius=12,
            orientation="vertical",
            padding=dp(12),
            spacing=dp(10),
        )

        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        body = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10), padding=[0, 0, 0, dp(4)])
        body.bind(minimum_height=body.setter("height"))

        body.add_widget(
            AutoLabel(
                text=task.get("title", "-"),
                font_size=sp(14.5),
                bold=True,
                color=get_color_from_hex("#1E293B"),
                size_hint_y=None,
                halign="left",
            )
        )

        body.add_widget(
            AutoLabel(
                text="1. Jadwal Mulai Dikerjakan",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#4F46E5"),
                size_hint_y=None,
                halign="left",
            )
        )
        work_picker = DateTimePickerBox(init_work, accent_bg="#E0E7FF", accent_fg="#312E81")
        body.add_widget(work_picker)

        body.add_widget(
            AutoLabel(
                text="2. Batas Tenggat / Deadline",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#DC2626"),
                size_hint_y=None,
                halign="left",
            )
        )
        due_picker = DateTimePickerBox(init_due, accent_bg="#FEE2E2", accent_fg="#7F1D1D")
        body.add_widget(due_picker)

        sv.add_widget(body)
        root.add_widget(sv)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(42), spacing=dp(8))
        btn_cancel = StyledButton(text="Batal", font_size=sp(13), bg_hex="#E2E8F0", text_hex="#334155", radius=9)
        btn_save = StyledButton(text="Simpan Jadwal", font_size=sp(13), bg_hex="#4F46E5", text_hex="#FFFFFF", radius=9)
        btn_row.add_widget(btn_cancel)
        btn_row.add_widget(btn_save)
        root.add_widget(btn_row)

        popup = Popup(
            title="Reschedule Kegiatan",
            content=root,
            size_hint=(0.94, 0.84),
            auto_dismiss=False,
            separator_color=get_color_from_hex("#4F46E5"),
        )

        def _save_reschedule(instance):
            new_work = work_picker.get_datetime()
            new_due = due_picker.get_datetime()
            if new_work > new_due:
                self.show_info_popup(
                    "Waktu Tidak Sesuai",
                    "Jadwal mulai mengerjakan tidak boleh lebih lambat dari batas tenggat (deadline).",
                )
                return

            self.reload_tasks_from_disk()
            target_id = int(task.get("id", 0))
            for idx, t in enumerate(self.tasks):
                if int(t.get("id", 0)) == target_id:
                    self.tasks[idx] = normalize_task(
                        {
                            "id": t.get("id"),
                            "title": t.get("title", "-"),
                            "category": t.get("category", "Akademik"),
                            "work_time": new_work.strftime("%Y-%m-%d %H:%M"),
                            "deadline": new_due.strftime("%Y-%m-%d %H:%M"),
                            "urgency": t.get("urgency", "Normal"),
                            "status": "Aktif",
                            "remind_mode": t.get("remind_mode", "alarm"),
                        }
                    )
                    break
            cancel_task_notifications(target_id)
            self.save_tasks()
            start_reminder_service(self.data_file)
            popup.dismiss()
            self.render_current_tab()

        btn_cancel.bind(on_release=lambda x: popup.dismiss())
        btn_save.bind(on_release=_save_reschedule)
        popup.open()

    def trigger_test_notification(self, instance=None):
        title = "Tes Alarm FlexiPlan"
        message = "Jika notifikasi ini muncul & berbunyi, pengaturan alarm sudah berjalan."
        try:
            sig = inspect.signature(send_native_notification)
            params = list(sig.parameters.keys())
            kwargs = {}
            if "task_id" in params:
                kwargs["task_id"] = 9999
            elif "notif_id" in params:
                kwargs["notif_id"] = 9999
            if "is_alarm" in params:
                kwargs["is_alarm"] = True
            send_native_notification(title, message, **kwargs)
        except Exception as e:
            self.show_info_popup("Gagal Menguji Alarm", f"Terjadi kendala saat mengirim notifikasi:\n{e}")
            return

        self.show_info_popup(
            "Tes Alarm Dikirim",
            "Notifikasi uji sudah dikirim. Jika suara belum muncul, cek izin Notifikasi & Baterai di tab Panduan.",
        )

    def check_reminders(self, dt):
        disk_changed = False
        try:
            if os.path.exists(self.data_file):
                current_mtime = os.path.getmtime(self.data_file)
                if current_mtime > self._last_file_mtime:
                    self.reload_tasks_from_disk()
                    disk_changed = True
        except Exception as e:
            print("Gagal memeriksa pembaruan file tugas:", e)

        local_changed = False
        service_active = platform == "android" and is_service_alive(self.data_file, max_age=45)
        if not service_active:
            try:
                sig = inspect.signature(process_reminders)
                params = list(sig.parameters.values())
                first_name = params[0].name if params else ""
                extra = {}

                if first_name in ("data_file", "file_path", "path"):
                    for p in params[1:]:
                        if p.default is inspect.Parameter.empty and p.name == "now":
                            extra["now"] = datetime.now()
                    before_mtime = self._last_file_mtime
                    res = process_reminders(self.data_file, **extra)
                    after_mtime = (
                        os.path.getmtime(self.data_file)
                        if os.path.exists(self.data_file)
                        else before_mtime
                    )
                    if res or after_mtime > before_mtime:
                        self.reload_tasks_from_disk()
                        local_changed = True
                else:
                    for p in params[1:]:
                        if p.default is inspect.Parameter.empty:
                            if p.name == "now":
                                extra["now"] = datetime.now()
                            elif p.name in ("data_file", "file_path", "path"):
                                extra[p.name] = self.data_file
                    res = process_reminders(self.tasks, **extra)
                    if isinstance(res, int) and res > 0:
                        self.save_tasks()
                        local_changed = True
                    elif isinstance(res, tuple) and len(res) >= 2:
                        maybe_tasks, maybe_changed = res[0], res[1]
                        if isinstance(maybe_tasks, list):
                            self.tasks = maybe_tasks
                        if maybe_changed:
                            self.save_tasks()
                            local_changed = True
                    elif isinstance(res, list) and res and all(isinstance(x, dict) for x in res):
                        if any("deadline" in x for x in res):
                            self.tasks = res
                        self.save_tasks()
                        local_changed = True
            except Exception as e:
                print("Gagal memproses pengingat:", e)

        if (disk_changed or local_changed) and self.current_tab in ("dashboard", "weekly"):
            self.render_current_tab()

    def show_info_popup(self, title, message):
        wrapper = CardBox(
            bg_hex="#FFFFFF",
            border_hex="#E2E8F0",
            radius=12,
            orientation="vertical",
            padding=dp(14),
            spacing=dp(12),
        )
        sv = ScrollView(do_scroll_x=False, bar_width=dp(3))
        msg_box = BoxLayout(orientation="vertical", size_hint_y=None)
        msg_box.bind(minimum_height=msg_box.setter("height"))
        msg_box.add_widget(
            AutoLabel(
                text=str(message),
                font_size=sp(13),
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        sv.add_widget(msg_box)
        wrapper.add_widget(sv)

        btn_ok = StyledButton(
            text="Tutup",
            font_size=sp(13),
            bg_hex="#4F46E5",
            text_hex="#FFFFFF",
            radius=9,
            size_hint_y=None,
            height=dp(40),
        )
        wrapper.add_widget(btn_ok)

        popup = Popup(
            title=str(title),
            content=wrapper,
            size_hint=(0.88, None),
            height=dp(240),
            auto_dismiss=True,
            separator_color=get_color_from_hex("#4F46E5"),
        )
        btn_ok.bind(on_release=lambda x: popup.dismiss())
        popup.open()


if __name__ == "__main__":
    FlexiPlanApp().run()-
