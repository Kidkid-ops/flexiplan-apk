import json
import os
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex, platform

# Warna latar belakang jendela utama
Window.clearcolor = get_color_from_hex("#F4F6FA")


def request_android_permissions():
    """Meminta izin notifikasi dan getar secara otomatis di Android 13+."""
    if platform == "android":
        try:
            from android.permissions import Permission, request_permissions
            perms = [Permission.VIBRATE]
            if hasattr(Permission, "POST_NOTIFICATIONS"):
                perms.append(Permission.POST_NOTIFICATIONS)
            else:
                perms.append("android.permission.POST_NOTIFICATIONS")
            request_permissions(perms)
        except Exception as e:
            print("Gagal meminta izin Android:", e)


def send_native_notification(title, message, notif_id=101):
    """Mengirim notifikasi native Android (mendukung API 26-34+) dengan fallback Plyer."""
    if platform == "android":
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            NotificationManager = autoclass("android.app.NotificationManager")
            NotificationChannel = autoclass("android.app.NotificationChannel")
            NotificationBuilder = autoclass("android.app.Notification$Builder")
            BuildVersion = autoclass("android.os.Build$VERSION")

            activity = PythonActivity.mActivity
            context = activity.getApplicationContext()
            nm = context.getSystemService(Context.NOTIFICATION_SERVICE)

            channel_id = "flexiplan_reminder_channel"
            channel_name = "Pengingat Jadwal FlexiPlan"

            if BuildVersion.SDK_INT >= 26:
                importance = NotificationManager.IMPORTANCE_HIGH
                channel = NotificationChannel(channel_id, channel_name, importance)
                channel.setDescription("Notifikasi pengingat kegiatan dan deadline FlexiPlan")
                channel.enableVibration(True)
                nm.createNotificationChannel(channel)
                builder = NotificationBuilder(context, channel_id)
            else:
                builder = NotificationBuilder(context)

            icon_id = context.getApplicationInfo().icon
            builder.setSmallIcon(icon_id)
            builder.setContentTitle(str(title))
            builder.setContentText(str(message))
            builder.setAutoCancel(True)

            nm.notify(int(notif_id), builder.build())
            return True
        except Exception as e:
            print("Error notifikasi native Android:", e)

    try:
        from plyer import notification

        notification.notify(
            title=str(title),
            message=str(message),
            app_name="FlexiPlan",
            timeout=8,
        )
        return True
    except Exception as e:
        print("Error fallback notifikasi:", e)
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
    """Kontainer berbentuk kartu modern dengan sudut membulat."""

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

    def _sync(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _on_state(self, instance, value):
        self._c.rgba = self._down_rgba if value == "down" else self._normal_rgba


class FlexiPlanApp(App):
    def build(self):
        self.title = "FlexiPlan"
        request_android_permissions()

        self.data_file = os.path.join(self.user_data_dir, "flexiplan_tasks.json")
        self.tasks = self.load_tasks()
        self.current_tab = "dashboard"
        self.schedule_filter = "Semua"
        self.selected_urgency = "Normal"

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
        header.add_widget(
            Label(
                text="FlexiPlan",
                font_size=sp(21),
                bold=True,
                color=get_color_from_hex("#FFFFFF"),
                halign="left",
                valign="middle",
                text_size=(Window.width - dp(36), None),
            )
        )
        header.add_widget(
            Label(
                text="Perencana Kegiatan Cerdas & Pengingat Fleksibel",
                font_size=sp(12),
                color=get_color_from_hex("#E0E7FF"),
                halign="left",
                valign="middle",
                text_size=(Window.width - dp(36), None),
            )
        )
        self.root_layout.add_widget(header)

        # 2. Area Konten Utama (Scrollable)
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

        # 3. Bilah Navigasi Bawah (4 Tab)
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

        # Render halaman awal & aktifkan pengecekan pengingat tiap 15 detik
        self.render_current_tab()
        Clock.schedule_interval(self.check_reminders, 15)
        return self.root_layout

    # ---------------- PENYIMPANAN & LOGIKA PRIORITAS ----------------

    def load_tasks(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass

        # Contoh kegiatan awal agar tampilan langsung informatif saat pertama dibuka
        now = datetime.now()
        sample_1 = (now + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")
        sample_2 = (now + timedelta(days=2)).strftime("%Y-%m-%d 09:00")
        default_tasks = [
            {
                "id": 1,
                "title": "Menyelesaikan Laporan & Evaluasi Harian",
                "category": "Akademik / Kerja",
                "deadline": sample_1,
                "urgency": "Penting",
                "status": "Aktif",
                "notified_pre": False,
                "notified_due": False,
            },
            {
                "id": 2,
                "title": "Menyusun Target Rencana Mingguan",
                "category": "Pribadi",
                "deadline": sample_2,
                "urgency": "Normal",
                "status": "Aktif",
                "notified_pre": False,
                "notified_due": False,
            },
        ]
        self.save_tasks(default_tasks)
        return default_tasks

    def save_tasks(self, data=None):
        if data is not None:
            self.tasks = data
        try:
            os.makedirs(os.path.dirname(self.data_file), exist_ok=True)
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump(self.tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print("Gagal menyimpan data JSON:", e)

    def calculate_priority(self, task):
        """Menghitung skor & label prioritas otomatis berdasarkan sisa waktu dan urgensi."""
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
        filtered = [
            t for t in self.tasks if (not only_active or t.get("status") == "Aktif")
        ]
        return sorted(
            filtered,
            key=lambda t: (
                0 if t.get("status") == "Aktif" else 1,
                self.calculate_priority(t)[0],
                t.get("deadline", "9999-12-31 23:59"),
            ),
        )

    # ---------------- NAVIGASI TAB ----------------

    def switch_tab(self, tab_key):
        self.current_tab = tab_key
        for k, btn in self.nav_buttons.items():
            is_active = k == tab_key
            btn._normal_rgba = get_color_from_hex("#4F46E5" if is_active else "#F1F5F9")
            btn._down_rgba = [max(0.0, c - 0.12) for c in btn._normal_rgba[:3]] + [1.0]
            btn._c.rgba = btn._normal_rgba
            btn.color = get_color_from_hex("#FFFFFF" if is_active else "#475569")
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

    # ---------------- 1. TAMPILAN BERANDA (DASHBOARD) ----------------

    def build_dashboard_view(self):
        active_tasks = [t for t in self.tasks if t.get("status") == "Aktif"]
        done_tasks = [t for t in self.tasks if t.get("status") == "Selesai"]
        urgent_count = sum(
            1 for t in active_tasks if self.calculate_priority(t)[1] == "Mendesak"
        )

        # Kartu Ringkasan Statistik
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
            card.add_widget(
                Label(
                    text=num_txt,
                    font_size=sp(22),
                    bold=True,
                    color=get_color_from_hex(fg),
                )
            )
            card.add_widget(
                Label(
                    text=label_txt,
                    font_size=sp(12),
                    bold=True,
                    color=get_color_from_hex("#475569"),
                )
            )
            stats_grid.add_widget(card)
        self.content_box.add_widget(stats_grid)

        # Baris Tombol Aksi Cepat
        quick_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        btn_new = StyledButton(
            text="+ Kegiatan Baru",
            font_size=sp(13),
            bg_hex="#4F46E5",
            text_hex="#FFFFFF",
            radius=10,
        )
        btn_new.bind(on_release=lambda x: self.switch_tab("add"))

        btn_test_notif = StyledButton(
            text="Tes Notifikasi",
            font_size=sp(13),
            bg_hex="#0EA5E9",
            text_hex="#FFFFFF",
            radius=10,
        )
        btn_test_notif.bind(on_release=self.trigger_test_notification)

        quick_row.add_widget(btn_new)
        quick_row.add_widget(btn_test_notif)
        self.content_box.add_widget(quick_row)

        # Judul Bagian Prioritas
        self.content_box.add_widget(
            AutoLabel(
                text="Daftar Prioritas Teratas",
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
                    text="Ketuk '+ Kegiatan Baru' untuk menambahkan jadwal berikutnya.",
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

        card = CardBox(
            bg_hex="#F8FAFC" if is_done else "#FFFFFF",
            border_hex="#E2E8F0",
            radius=14,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(14),
            spacing=dp(8),
        )
        card.bind(minimum_height=card.setter("height"))

        # Baris Atas: Kategori & Lencana Prioritas
        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26), spacing=dp(8))
        cat_lbl = Label(
            text=task.get("category", "Umum"),
            font_size=sp(11.5),
            bold=True,
            color=get_color_from_hex("#64748B"),
            halign="left",
            valign="middle",
        )
        cat_lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))

        badge_text = "Selesai" if is_done else prio_label
        badge = CardBox(
            bg_hex="#E2E8F0" if is_done else badge_bg,
            border_hex=None,
            radius=8,
            size_hint=(None, None),
            size=(dp(86), dp(24)),
        )
        badge.add_widget(
            Label(
                text=badge_text,
                font_size=sp(11),
                bold=True,
                color=get_color_from_hex("#475569" if is_done else badge_fg),
            )
        )
        top_row.add_widget(cat_lbl)
        top_row.add_widget(badge)
        card.add_widget(top_row)

        # Judul Kegiatan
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

        # Informasi Deadline & Status
        card.add_widget(
            AutoLabel(
                text=f"Tenggat: {task.get('deadline', '-')}   |   Status: {task.get('status', 'Aktif')}",
                font_size=sp(12),
                color=get_color_from_hex("#475569"),
                size_hint_y=None,
                halign="left",
            )
        )

        # Tombol Aksi Kartu
        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36), spacing=dp(6))

        if not is_done:
            btn_done = StyledButton(
                text="Selesai",
                font_size=sp(12),
                bg_hex="#10B981",
                text_hex="#FFFFFF",
                radius=8,
            )
            btn_done.bind(on_release=lambda x, tid=task["id"]: self.mark_task_done(tid))

            btn_resched = StyledButton(
                text="Reschedule",
                font_size=sp(12),
                bg_hex="#F59E0B",
                text_hex="#FFFFFF",
                radius=8,
            )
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

        # Input Nama Kegiatan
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
            hint_text="Contoh: Mengajar Kelas VIII / Revisi Bab 3",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            padding=[dp(12), dp(11), dp(12), dp(11)],
            font_size=sp(13.5),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        form_card.add_widget(self.inp_title)

        # Input Kategori
        form_card.add_widget(
            AutoLabel(
                text="Kategori",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        self.inp_category = TextInput(
            text="Akademik / Kerja",
            hint_text="Akademik / Organisasi / Pribadi",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            padding=[dp(12), dp(11), dp(12), dp(11)],
            font_size=sp(13.5),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        form_card.add_widget(self.inp_category)

        # Tombol Preset Waktu Cepat
        form_card.add_widget(
            AutoLabel(
                text="Pilih Cepat Waktu Tenggat",
                font_size=sp(12.5),
                bold=True,
                color=get_color_from_hex("#334155"),
                size_hint_y=None,
                halign="left",
            )
        )
        preset_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36), spacing=dp(6))
        presets = [
            ("+2 Menit (Tes)", timedelta(minutes=2)),
            ("+1 Jam", timedelta(hours=1)),
            ("Besok 08:00", "tomorrow"),
        ]
        for p_label, p_delta in presets:
            b = StyledButton(
                text=p_label,
                font_size=sp(11.5),
                bg_hex="#EEF2FF",
                text_hex="#4F46E5",
                radius=8,
            )
            b.bind(on_release=lambda x, d=p_delta: self.apply_time_preset(d))
            preset_row.add_widget(b)
        form_card.add_widget(preset_row)

        # Input Tanggal & Jam
        default_dt = datetime.now() + timedelta(hours=2)
        dt_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
        self.inp_date = TextInput(
            text=default_dt.strftime("%Y-%m-%d"),
            hint_text="YYYY-MM-DD",
            multiline=False,
            padding=[dp(12), dp(11), dp(12), dp(11)],
            font_size=sp(13.5),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        self.inp_time = TextInput(
            text=default_dt.strftime("%H:%M"),
            hint_text="HH:MM",
            multiline=False,
            size_hint_x=0.55,
            padding=[dp(12), dp(11), dp(12), dp(11)],
            font_size=sp(13.5),
            background_color=get_color_from_hex("#F8FAFC"),
            foreground_color=get_color_from_hex("#1E293B"),
        )
        dt_row.add_widget(self.inp_date)
        dt_row.add_widget(self.inp_time)
        form_card.add_widget(dt_row)

        # Pilihan Tingkat Urgensi
        form_card.add_widget(
            AutoLabel(
                text="Bobot Kepentingan (Membantu Prioritas Otomatis)",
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

        # Tombol Simpan
        btn_save = StyledButton(
            text="Simpan & Aktifkan Pengingat",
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

    def apply_time_preset(self, delta_or_mode):
        now = datetime.now()
        if delta_or_mode == "tomorrow":
            target = (now + timedelta(days=1)).replace(hour=8, minute=0)
        else:
            target = now + delta_or_mode
        self.inp_date.text = target.strftime("%Y-%m-%d")
        self.inp_time.text = target.strftime("%H:%M")

    def set_urgency(self, name):
        self.selected_urgency = name
        for k, btn in self.urg_buttons.items():
            active = k == name
            btn._normal_rgba = get_color_from_hex("#4F46E5" if active else "#F1F5F9")
            btn._down_rgba = [max(0.0, c - 0.12) for c in btn._normal_rgba[:3]] + [1.0]
            btn._c.rgba = btn._normal_rgba
            btn.color = get_color_from_hex("#FFFFFF" if active else "#475569")

    def save_new_task(self, instance):
        title = self.inp_title.text.strip()
        category = self.inp_category.text.strip() or "Umum"
        date_str = self.inp_date.text.strip()
        time_str = self.inp_time.text.strip()

        if not title:
            self.show_info_popup("Data Belum Lengkap", "Silakan isi nama kegiatan terlebih dahulu.")
            return

        deadline_str = f"{date_str} {time_str}"
        try:
            datetime.strptime(deadline_str, "%Y-%m-%d %H:%M")
        except ValueError:
            self.show_info_popup(
                "Format Waktu Salah",
                "Gunakan format tanggal YYYY-MM-DD (contoh: 2026-12-05) dan jam HH:MM (contoh: 14:30).",
            )
            return

        new_id = max([t.get("id", 0) for t in self.tasks], default=0) + 1
        self.tasks.append(
            {
                "id": new_id,
                "title": title,
                "category": category,
                "deadline": deadline_str,
                "urgency": self.selected_urgency,
                "status": "Aktif",
                "notified_pre": False,
                "notified_due": False,
            }
        )
        self.save_tasks()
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

        # Filter Status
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

    # ---------------- 4. TAMPILAN PANDUAN PENGGUNAAN ----------------

    def build_guide_view(self):
        intro_card = CardBox(
            bg_hex="#EEF2FF",
            border_hex="#C7D2FE",
            radius=14,
            orientation="vertical",
            size_hint_y=None,
            padding=dp(16),
            spacing=dp(6),
        )
        intro_card.bind(minimum_height=intro_card.setter("height"))
        intro_card.add_widget(
            AutoLabel(
                text="Panduan Penggunaan FlexiPlan",
                font_size=sp(17),
                bold=True,
                color=get_color_from_hex("#312E81"),
                size_hint_y=None,
                halign="left",
            )
        )
        intro_card.add_widget(
            AutoLabel(
                text="FlexiPlan membantu mengatur jadwal harian yang dinamis secara otomatis tanpa perlu menyusun urutan prioritas secara manual.",
                font_size=sp(13),
                color=get_color_from_hex("#3730A3"),
                size_hint_y=None,
                halign="left",
            )
        )
        self.content_box.add_widget(intro_card)

        steps = [
            (
                "Langkah 1: Catat Kegiatan & Tenggat",
                "Buka tab '+ Tambah', ketik nama kegiatan, lalu gunakan tombol cepat (+1 Jam / Besok) atau isi tanggal & jam secara manual.",
            ),
            (
                "Langkah 2: Prioritas Otomatis Bekerja",
                "Aplikasi otomatis memberi lencana warna: Merah (Mendesak <= 24 jam), Kuning (Penting <= 3 hari), dan Hijau (Normal).",
            ),
            (
                "Langkah 3: Gunakan Reschedule Saat Ada Perubahan",
                "Jika jadwal mendadak bergeser, ketuk tombol 'Reschedule' pada kartu kegiatan untuk memundurkan waktu +2 Jam atau +1 Hari dengan satu ketukan.",
            ),
            (
                "Langkah 4: Pastikan Notifikasi HP Aktif",
                "Pengingat muncul 15 menit sebelum tenggat dan tepat saat tenggat tiba. Agar tidak terblokir HP, buka Info Aplikasi FlexiPlan -> aktifkan Notifikasi -> ubah Baterai ke 'Tidak dibatasi'.",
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
                    font_size=sp(14),
                    bold=True,
                    color=get_color_from_hex("#1E293B"),
                    size_hint_y=None,
                    halign="left",
                )
            )
            sc.add_widget(
                AutoLabel(
                    text=step_desc,
                    font_size=sp(12.5),
                    color=get_color_from_hex("#475569"),
                    size_hint_y=None,
                    halign="left",
                )
            )
            self.content_box.add_widget(sc)

        btn_test = StyledButton(
            text="Uji Coba Notifikasi Sekarang",
            font_size=sp(14),
            bg_hex="#10B981",
            text_hex="#FFFFFF",
            radius=10,
            size_hint_y=None,
            height=dp(46),
        )
        btn_test.bind(on_release=self.trigger_test_notification)
        self.content_box.add_widget(btn_test)

    # ---------------- AKSI KEGIATAN & PENGINGAT ----------------

    def mark_task_done(self, task_id):
        for t in self.tasks:
            if t.get("id") == task_id:
                t["status"] = "Selesai"
                break
        self.save_tasks()
        self.render_current_tab()

    def delete_task(self, task_id):
        self.tasks = [t for t in self.tasks if t.get("id") != task_id]
        self.save_tasks()
        self.render_current_tab()

    def open_reschedule_popup(self, task):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        box.add_widget(
            Label(
                text=f"Geser jadwal untuk:\n{task.get('title')}",
                font_size=sp(13.5),
                halign="center",
                valign="middle",
            )
        )

        popup = Popup(
            title="Reschedule Kegiatan",
            content=box,
            size_hint=(0.88, None),
            height=dp(240),
        )

        options = [
            ("Mundur +2 Jam", timedelta(hours=2)),
            ("Mundur +1 Hari (Besok)", timedelta(days=1)),
            ("Mundur +3 Hari", timedelta(days=3)),
        ]
        for opt_label, delta in options:
            btn = StyledButton(
                text=opt_label,
                font_size=sp(13),
                bg_hex="#4F46E5",
                text_hex="#FFFFFF",
                radius=8,
                size_hint_y=None,
                height=dp(40),
            )
            btn.bind(
                on_release=lambda x, t=task, d=delta, p=popup: self.apply_reschedule(t, d, p)
            )
            box.add_widget(btn)

        popup.open()

    def apply_reschedule(self, task, delta, popup):
        try:
            old_dt = datetime.strptime(task["deadline"], "%Y-%m-%d %H:%M")
            base_dt = max(old_dt, datetime.now())
        except Exception:
            base_dt = datetime.now()

        new_dt = base_dt + delta
        task["deadline"] = new_dt.strftime("%Y-%m-%d %H:%M")
        task["notified_pre"] = False
        task["notified_due"] = False
        self.save_tasks()
        popup.dismiss()
        self.render_current_tab()

    def trigger_test_notification(self, instance):
        ok = send_native_notification(
            "FlexiPlan Aktif!",
            "Notifikasi pengingat jadwal berhasil berjalan di perangkatmu.",
            notif_id=999,
        )
        if ok:
            self.show_info_popup(
                "Notifikasi Terkirim",
                "Periksa bilah status di bagian atas layar HP. Jika belum muncul, pastikan izin Notifikasi FlexiPlan di Pengaturan HP sudah aktif.",
            )

    def check_reminders(self, dt):
        now = datetime.now()
        changed = False

        for task in self.tasks:
            if task.get("status") != "Aktif":
                continue
            try:
                due_dt = datetime.strptime(task["deadline"], "%Y-%m-%d %H:%M")
            except Exception:
                continue

            diff_seconds = (due_dt - now).total_seconds()

            # Pengingat 15 menit sebelum deadline
            if 0 < diff_seconds <= 900 and not task.get("notified_pre"):
                send_native_notification(
                    "15 Menit Menuju Tenggat",
                    f"{task['title']} ({task['deadline']})",
                    notif_id=task["id"] * 10 + 1,
                )
                task["notified_pre"] = True
                changed = True

            # Pengingat tepat saat tenggat tiba (toleransi 5 menit)
            elif -300 <= diff_seconds <= 0 and not task.get("notified_due"):
                send_native_notification(
                    "Waktunya Mengerjakan!",
                    f"Tenggat tiba: {task['title']}",
                    notif_id=task["id"] * 10 + 2,
                )
                task["notified_due"] = True
                changed = True

        if changed:
            self.save_tasks()

    def show_info_popup(self, title, message):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        lbl = Label(text=message, font_size=sp(13), halign="center", valign="middle")
        lbl.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0] - dp(10), None)))
        box.add_widget(lbl)

        popup = Popup(title=title, content=box, size_hint=(0.86, None), height=dp(210))
        btn_ok = StyledButton(
            text="Mengerti",
            font_size=sp(13),
            bg_hex="#4F46E5",
            text_hex="#FFFFFF",
            radius=8,
            size_hint_y=None,
            height=dp(40),
        )
        btn_ok.bind(on_release=popup.dismiss)
        box.add_widget(btn_ok)
        popup.open()


if __name__ == "__main__":
    FlexiPlanApp().run()
