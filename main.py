import json
import os
import uuid
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

try:
    from plyer import notification
except ImportError:
    notification = None

# Agar keyboard HP tidak menutupi kolom input
Window.softinput_mode = "below_target"
Window.clearcolor = (0.95, 0.96, 0.98, 1)

HARI_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
LABEL_KEPENTINGAN = {3: "Tinggi", 2: "Sedang", 1: "Rendah"}


def make_label(text, font_size="14sp", bold=False, color=(0.12, 0.14, 0.18, 1), halign="left"):
    lbl = Label(
        text=text,
        font_size=font_size,
        bold=bold,
        color=color,
        halign=halign,
        valign="middle",
        size_hint_y=None,
    )
    lbl.bind(
        width=lambda inst, w: setattr(inst, "text_size", (w, None)),
        texture_size=lambda inst, ts: setattr(inst, "height", ts[1] + dp(4)),
    )
    return lbl


class CardBox(BoxLayout):
    def __init__(self, bg_color=(1, 1, 1, 1), radius=10, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(*bg_color)
            self.rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *args):
        self.rect.pos = self.pos
        self.rect.size = self.size


class FlexiPlanMobileApp(App):
    def build(self):
        self.title = "FlexiPlan"
        self.week_offset = 0
        self.active_tab = "dashboard"

        # Minta izin notifikasi di Android 13+
        if platform == "android":
            try:
                from android.permissions import request_permissions
                request_permissions([
                    "android.permission.POST_NOTIFICATIONS",
                    "android.permission.VIBRATE",
                ])
            except Exception:
                pass

        self.data_file = os.path.join(self.user_data_dir, "flexiplan_data.json")
        self.kegiatan_list = self.load_data()

        # Layout Utama
        root = BoxLayout(orientation="vertical")

        # 1. Header Atas
        header = CardBox(bg_color=(0.12, 0.23, 0.54, 1), radius=0, size_hint_y=None, height=dp(56), padding=[dp(14), dp(8)])
        header.add_widget(
            Label(
                text="FlexiPlan",
                font_size="20sp",
                bold=True,
                color=(1, 1, 1, 1),
                halign="left",
                valign="middle",
            )
        )
        btn_notif = Button(
            text="Cek Notif",
            size_hint_x=None,
            width=dp(95),
            background_normal="",
            background_color=(0.96, 0.62, 0.04, 1),
            color=(0.07, 0.09, 0.15, 1),
            bold=True,
            font_size="13sp",
        )
        btn_notif.bind(on_release=lambda *_: self.cek_pengingat(kirim_notif=True, tampil_popup=True))
        header.add_widget(btn_notif)
        root.add_widget(header)

        # 2. Area Konten Dinamis
        self.content_area = BoxLayout(orientation="vertical", padding=dp(10))
        root.add_widget(self.content_area)

        # 3. Navigasi Bawah (3 Tab)
        nav_bar = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(2), padding=[dp(4), dp(4)])
        self.nav_buttons = {}
        tabs = [
            ("dashboard", "Dashboard"),
            ("kegiatan", "Kegiatan & Tugas"),
            ("mingguan", "Jadwal Minggu"),
        ]
        for key, label in tabs:
            btn = Button(
                text=label,
                background_normal="",
                background_color=(0.15, 0.39, 0.92, 1),
                color=(1, 1, 1, 1),
                bold=True,
                font_size="13sp",
            )
            btn.bind(on_release=lambda inst, k=key: self.switch_tab(k))
            self.nav_buttons[key] = btn
            nav_bar.add_widget(btn)

        root.add_widget(nav_bar)

        self.switch_tab("dashboard")

        # Cek pengingat otomatis 1 detik setelah aplikasi terbuka
        Clock.schedule_once(lambda dt: self.cek_pengingat(kirim_notif=True, tampil_popup=False), 1.0)
        return root

    # ================= FITUR 8: PENYIMPANAN DATA =================
    def load_data(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return []

        today = datetime.now().date()
        sample = [
            {
                "id": str(uuid.uuid4())[:8],
                "nama": "Presentasi Kelompok Desain Produk",
                "kategori": "Kuliah",
                "tanggal": today.strftime("%Y-%m-%d"),
                "jam": "10:00",
                "deadline": (today + timedelta(days=1)).strftime("%Y-%m-%d"),
                "kepentingan": 3,
                "status": "Belum Selesai",
            },
            {
                "id": str(uuid.uuid4())[:8],
                "nama": "Laporan Tugas Mingguan",
                "kategori": "Tugas",
                "tanggal": (today + timedelta(days=1)).strftime("%Y-%m-%d"),
                "jam": "14:00",
                "deadline": (today + timedelta(days=2)).strftime("%Y-%m-%d"),
                "kepentingan": 2,
                "status": "Belum Selesai",
            },
        ]
        self.kegiatan_list = sample
        self.save_data()
        return sample

    def save_data(self):
        with open(self.data_file, "w", encoding="utf-8") as f:
            json.dump(self.kegiatan_list, f, indent=2, ensure_ascii=False)

    # ================= FITUR 3: PRIORITAS OTOMATIS =================
    def hitung_skor_prioritas(self, item):
        today = datetime.now().date()
        try:
            dl = datetime.strptime(item["deadline"], "%Y-%m-%d").date()
            sisa_hari = (dl - today).days
        except ValueError:
            sisa_hari = 99
        skor = (int(item["kepentingan"]) * 10) - sisa_hari
        return skor, sisa_hari

    def get_sorted_kegiatan(self):
        def sort_key(item):
            status_order = 0 if item["status"] == "Belum Selesai" else 1
            skor, _ = self.hitung_skor_prioritas(item)
            return (status_order, -skor, item["tanggal"], item["jam"])

        return sorted(self.kegiatan_list, key=sort_key)

    # ================= NAVIGASI TAB =================
    def switch_tab(self, tab_name):
        self.active_tab = tab_name
        for key, btn in self.nav_buttons.items():
            if key == tab_name:
                btn.background_color = (0.12, 0.23, 0.54, 1)
            else:
                btn.background_color = (0.39, 0.45, 0.55, 1)

        self.content_area.clear_widgets()
        if tab_name == "dashboard":
            self.render_dashboard()
        elif tab_name == "kegiatan":
            self.render_kegiatan()
        elif tab_name == "mingguan":
            self.render_mingguan()

    # ================= FITUR 1 & 5: DASHBOARD & PENGINGAT =================
    def render_dashboard(self):
        scroll = ScrollView()
        container = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
        container.bind(minimum_height=container.setter("height"))

        sorted_data = self.get_sorted_kegiatan()
        mendesak = self.get_deadline_mendesak()
        total = len(sorted_data)
        selesai = sum(1 for x in sorted_data if x["status"] == "Selesai")
        belum = total - selesai

        # Grid 2x2 Kartu Statistik
        stats_grid = GridLayout(cols=2, spacing=dp(8), size_hint_y=None, height=dp(150))
        stat_items = [
            ("Total Kegiatan", str(total), (0.15, 0.39, 0.92, 1)),
            ("Belum Selesai", str(belum), (0.85, 0.47, 0.02, 1)),
            ("Sudah Selesai", str(selesai), (0.02, 0.59, 0.41, 1)),
            ("Deadline <= 2 Hari", str(len(mendesak)), (0.86, 0.15, 0.15, 1)),
        ]
        for judul, angka, warna in stat_items:
            card = CardBox(bg_color=(1, 1, 1, 1), orientation="vertical", padding=dp(10))
            card.add_widget(make_label(judul, font_size="12sp", bold=True, color=(0.4, 0.45, 0.5, 1)))
            card.add_widget(make_label(angka, font_size="24sp", bold=True, color=warna))
            stats_grid.add_widget(card)
        container.add_widget(stats_grid)

        # Panel Pengingat Deadline
        rem_card = CardBox(
            bg_color=(0.99, 0.95, 0.95, 1),
            orientation="vertical",
            padding=dp(12),
            spacing=dp(6),
            size_hint_y=None,
        )
        rem_card.bind(minimum_height=rem_card.setter("height"))
        rem_card.add_widget(
            make_label("Pengingat Deadline Dekat (<= 2 Hari)", font_size="15sp", bold=True, color=(0.72, 0.11, 0.11, 1))
        )
        if not mendesak:
            rem_card.add_widget(make_label("Tidak ada deadline mendesak.", font_size="13sp"))
        else:
            for item, sisa in mendesak:
                tag = "TERLEWAT" if sisa < 0 else ("HARI INI" if sisa == 0 else f"H-{sisa}")
                rem_card.add_widget(
                    make_label(
                        f"• [{tag}] {item['nama']} (DL: {item['deadline']})",
                        font_size="13sp",
                        color=(0.5, 0.1, 0.1, 1),
                    )
                )
        container.add_widget(rem_card)

        # Panel Urutan Prioritas Utama
        prio_card = CardBox(
            bg_color=(1, 1, 1, 1),
            orientation="vertical",
            padding=dp(12),
            spacing=dp(6),
            size_hint_y=None,
        )
        prio_card.bind(minimum_height=prio_card.setter("height"))
        prio_card.add_widget(
            make_label("Urutan Prioritas Utama", font_size="15sp", bold=True, color=(0.12, 0.23, 0.54, 1))
        )
        belum_list = [x for x in sorted_data if x["status"] == "Belum Selesai"]
        if not belum_list:
            prio_card.add_widget(make_label("Semua kegiatan sudah selesai!", font_size="13sp"))
        else:
            for idx, item in enumerate(belum_list[:6], start=1):
                skor, _ = self.hitung_skor_prioritas(item)
                prio_card.add_widget(
                    make_label(
                        f"#{idx} (Skor {skor}) {item['nama']} [{LABEL_KEPENTINGAN[item['kepentingan']]}]",
                        font_size="13sp",
                    )
                )
        container.add_widget(prio_card)

        scroll.add_widget(container)
        self.content_area.add_widget(scroll)

    # ================= FITUR 2, 3, 6, 7: KELOLA KEGIATAN =================
    def render_kegiatan(self):
        btn_tambah = Button(
            text="+ Tambah Kegiatan Baru",
            size_hint_y=None,
            height=dp(46),
            background_normal="",
            background_color=(0.15, 0.39, 0.92, 1),
            color=(1, 1, 1, 1),
            bold=True,
            font_size="15sp",
        )
        btn_tambah.bind(on_release=lambda *_: self.buka_popup_form())
        self.content_area.add_widget(btn_tambah)

        scroll = ScrollView()
        container = BoxLayout(orientation="vertical", spacing=dp(8), padding=[0, dp(8), 0, dp(8)], size_hint_y=None)
        container.bind(minimum_height=container.setter("height"))

        sorted_data = self.get_sorted_kegiatan()
        if not sorted_data:
            container.add_widget(make_label("Belum ada kegiatan. Tekan tombol di atas untuk menambah.", halign="center"))

        for item in sorted_data:
            skor, _ = self.hitung_skor_prioritas(item)
            is_done = item["status"] == "Selesai"
            bg = (0.93, 0.97, 0.94, 1) if is_done else (1, 1, 1, 1)

            card = CardBox(bg_color=bg, orientation="vertical", padding=dp(10), spacing=dp(6), size_hint_y=None)
            card.bind(minimum_height=card.setter("height"))

            badge_prio = "SELESAI" if is_done else f"Skor Prioritas: {skor} ({LABEL_KEPENTINGAN[item['kepentingan']]})"
            card.add_widget(make_label(badge_prio, font_size="12sp", bold=True, color=(0.15, 0.39, 0.92, 1)))
            card.add_widget(make_label(item["nama"], font_size="15sp", bold=True))
            card.add_widget(
                make_label(
                    f"{item['kategori']} | Jadwal: {item['tanggal']} ({item['jam']}) | DL: {item['deadline']}",
                    font_size="12sp",
                    color=(0.35, 0.4, 0.45, 1),
                )
            )

            # Baris Tombol Aksi: Status, Reschedule, Hapus
            btn_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))

            btn_status = Button(
                text="Batal Selesai" if is_done else "Tandai Selesai",
                background_normal="",
                background_color=(0.02, 0.59, 0.41, 1),
                font_size="12sp",
                bold=True,
            )
            btn_status.bind(on_release=lambda inst, x=item: self.toggle_status(x["id"]))

            btn_res = Button(
                text="Reschedule",
                background_normal="",
                background_color=(0.85, 0.47, 0.02, 1),
                font_size="12sp",
                bold=True,
            )
            btn_res.bind(on_release=lambda inst, x=item: self.buka_popup_reschedule(x))

            btn_del = Button(
                text="Hapus",
                size_hint_x=0.6,
                background_normal="",
                background_color=(0.86, 0.15, 0.15, 1),
                font_size="12sp",
                bold=True,
            )
            btn_del.bind(on_release=lambda inst, x=item: self.hapus_kegiatan(x["id"]))

            btn_row.add_widget(btn_status)
            btn_row.add_widget(btn_res)
            btn_row.add_widget(btn_del)
            card.add_widget(btn_row)

            container.add_widget(card)

        scroll.add_widget(container)
        self.content_area.add_widget(scroll)

    # ================= FITUR 4: JADWAL MINGGUAN (SENIN - MINGGU) =================
    def render_mingguan(self):
        today = datetime.now().date()
        senin = today - timedelta(days=today.weekday()) + timedelta(weeks=self.week_offset)
        minggu = senin + timedelta(days=6)

        nav = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        btn_prev = Button(text="< Lalu", size_hint_x=0.25, font_size="12sp")
        btn_prev.bind(on_release=lambda *_: self.ganti_minggu(-1))

        lbl_range = Label(
            text=f"{senin.strftime('%d %b')} - {minggu.strftime('%d %b %Y')}",
            bold=True,
            color=(0.12, 0.23, 0.54, 1),
            font_size="14sp",
        )

        btn_next = Button(text="Depan >", size_hint_x=0.25, font_size="12sp")
        btn_next.bind(on_release=lambda *_: self.ganti_minggu(1))

        nav.add_widget(btn_prev)
        nav.add_widget(lbl_range)
        nav.add_widget(btn_next)
        self.content_area.add_widget(nav)

        scroll = ScrollView()
        container = BoxLayout(orientation="vertical", spacing=dp(8), padding=[0, dp(8), 0, dp(8)], size_hint_y=None)
        container.bind(minimum_height=container.setter("height"))

        for i in range(7):
            tgl_hari = senin + timedelta(days=i)
            tgl_str = tgl_hari.strftime("%Y-%m-%d")
            is_today = tgl_hari == today

            card = CardBox(
                bg_color=(0.93, 0.96, 1, 1) if is_today else (1, 1, 1, 1),
                orientation="vertical",
                padding=dp(10),
                spacing=dp(4),
                size_hint_y=None,
            )
            card.bind(minimum_height=card.setter("height"))

            judul_hari = f"{HARI_ID[i]}, {tgl_hari.strftime('%d %b %Y')}" + (" (Hari Ini)" if is_today else "")
            card.add_widget(make_label(judul_hari, font_size="14sp", bold=True, color=(0.12, 0.23, 0.54, 1)))

            items_hari = sorted([x for x in self.kegiatan_list if x["tanggal"] == tgl_str], key=lambda x: x["jam"])
            if not items_hari:
                card.add_widget(make_label("- Tidak ada kegiatan -", font_size="12sp", color=(0.5, 0.55, 0.6, 1)))
            else:
                for it in items_hari:
                    cek = "[SELESAI]" if it["status"] == "Selesai" else "[BELUM]"
                    card.add_widget(
                        make_label(f"{cek} {it['jam']} — {it['nama']} ({it['kategori']})", font_size="13sp")
                    )

            container.add_widget(card)

        scroll.add_widget(container)
        self.content_area.add_widget(scroll)

    # ================= POPUP FORM TAMBAH & RESCHEDULE =================
    def buka_popup_form(self):
        today_str = datetime.now().strftime("%Y-%m-%d")
        tmrw_str = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")

        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        inp_nama = TextInput(hint_text="Nama kegiatan / tugas", multiline=False, size_hint_y=None, height=dp(40))
        spn_kat = Spinner(
            text="Tugas",
            values=("Kuliah", "Tugas", "Organisasi", "Kerja/Part-time", "Pribadi"),
            size_hint_y=None,
            height=dp(40),
        )
        spn_kep = Spinner(
            text="3 - Tinggi",
            values=("3 - Tinggi", "2 - Sedang", "1 - Rendah"),
            size_hint_y=None,
            height=dp(40),
        )
        inp_tgl = TextInput(text=today_str, hint_text="Tanggal (YYYY-MM-DD)", multiline=False, size_hint_y=None, height=dp(40))
        inp_jam = TextInput(text="09:00", hint_text="Jam (HH:MM)", multiline=False, size_hint_y=None, height=dp(40))
        inp_dl = TextInput(text=tmrw_str, hint_text="Deadline (YYYY-MM-DD)", multiline=False, size_hint_y=None, height=dp(40))

        for w in [inp_nama, spn_kat, spn_kep, inp_tgl, inp_jam, inp_dl]:
            box.add_widget(w)

        btn_simpan = Button(text="Simpan Kegiatan", size_hint_y=None, height=dp(44), background_color=(0.15, 0.39, 0.92, 1), bold=True)
        box.add_widget(btn_simpan)

        popup = Popup(title="Tambah Kegiatan Baru", content=box, size_hint=(0.92, 0.82))

        def simpan(*_):
            nama = inp_nama.text.strip()
            tgl = inp_tgl.text.strip()
            jam = inp_jam.text.strip()
            dl = inp_dl.text.strip()
            if not nama or not self.validasi_tanggal_jam(tgl, jam, dl):
                self.tampil_pesan("Input Tidak Valid", "Isi nama kegiatan dan gunakan format YYYY-MM-DD serta HH:MM.")
                return
            self.kegiatan_list.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "nama": nama,
                    "kategori": spn_kat.text,
                    "tanggal": tgl,
                    "jam": jam,
                    "deadline": dl,
                    "kepentingan": int(spn_kep.text.split(" - ")[0]),
                    "status": "Belum Selesai",
                }
            )
            self.save_data()
            popup.dismiss()
            self.switch_tab("kegiatan")

        btn_simpan.bind(on_release=simpan)
        popup.open()

    def buka_popup_reschedule(self, item):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        box.add_widget(make_label(f"Ubah Jadwal: {item['nama']}", bold=True, color=(1, 1, 1, 1)))

        inp_tgl = TextInput(text=item["tanggal"], hint_text="Tanggal Baru (YYYY-MM-DD)", multiline=False, size_hint_y=None, height=dp(40))
        inp_jam = TextInput(text=item["jam"], hint_text="Jam Baru (HH:MM)", multiline=False, size_hint_y=None, height=dp(40))
        inp_dl = TextInput(text=item["deadline"], hint_text="Deadline Baru (YYYY-MM-DD)", multiline=False, size_hint_y=None, height=dp(40))

        box.add_widget(inp_tgl)
        box.add_widget(inp_jam)
        box.add_widget(inp_dl)

        btn_save = Button(text="Simpan Perubahan", size_hint_y=None, height=dp(44), background_color=(0.85, 0.47, 0.02, 1), bold=True)
        box.add_widget(btn_save)

        popup = Popup(title="Reschedule Kegiatan", content=box, size_hint=(0.9, 0.62))

        def simpan(*_):
            tgl, jam, dl = inp_tgl.text.strip(), inp_jam.text.strip(), inp_dl.text.strip()
            if not self.validasi_tanggal_jam(tgl, jam, dl):
                self.tampil_pesan("Format Salah", "Gunakan format YYYY-MM-DD dan HH:MM.")
                return
            item["tanggal"] = tgl
            item["jam"] = jam
            item["deadline"] = dl
            self.save_data()
            popup.dismiss()
            self.switch_tab("kegiatan")

        btn_save.bind(on_release=simpan)
        popup.open()

    # ================= AKSI & HELPER =================
    def validasi_tanggal_jam(self, tanggal, jam, deadline):
        try:
            datetime.strptime(tanggal, "%Y-%m-%d")
            datetime.strptime(deadline, "%Y-%m-%d")
            datetime.strptime(jam, "%H:%M")
            return True
        except ValueError:
            return False

    def toggle_status(self, item_id):
        for item in self.kegiatan_list:
            if item["id"] == item_id:
                item["status"] = "Selesai" if item["status"] == "Belum Selesai" else "Belum Selesai"
                break
        self.save_data()
        self.switch_tab("kegiatan")

    def hapus_kegiatan(self, item_id):
        self.kegiatan_list = [x for x in self.kegiatan_list if x["id"] != item_id]
        self.save_data()
        self.switch_tab("kegiatan")

    def ganti_minggu(self, delta):
        self.week_offset += delta
        self.switch_tab("mingguan")

    def get_deadline_mendesak(self):
        mendesak = []
        for item in self.get_sorted_kegiatan():
            if item["status"] == "Belum Selesai":
                _, sisa = self.hitung_skor_prioritas(item)
                if sisa <= 2:
                    mendesak.append((item, sisa))
        return mendesak

    # ================= FITUR 5: NOTIFIKASI HP (PLYER) =================
    def cek_pengingat(self, kirim_notif=True, tampil_popup=False):
        mendesak = self.get_deadline_mendesak()
        if not mendesak:
            if tampil_popup:
                self.tampil_pesan("Aman!", "Tidak ada deadline mendesak dalam 2 hari ke depan.")
            return

        baris = []
        for item, sisa in mendesak:
            ket = f"TERLEWAT {abs(sisa)} hari" if sisa < 0 else ("HARI INI!" if sisa == 0 else f"H-{sisa}")
            baris.append(f"• {item['nama']} ({ket})")
        pesan_gabungan = "\n".join(baris)

        # Kirim notifikasi ke status bar HP Android
        if kirim_notif and notification is not None:
            try:
                notification.notify(
                    title=f"FlexiPlan: {len(mendesak)} Deadline Dekat!",
                    message=pesan_gabungan[:240],
                    app_name="FlexiPlan",
                    timeout=10,
                )
            except Exception:
                pass

        if tampil_popup:
            self.tampil_pesan("Pengingat Deadline", pesan_gabungan)

    def tampil_pesan(self, judul, isi):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        box.add_widget(make_label(isi, color=(1, 1, 1, 1)))
        btn = Button(text="Tutup", size_hint_y=None, height=dp(40))
        box.add_widget(btn)
        pop = Popup(title=judul, content=box, size_hint=(0.85, 0.45))
        btn.bind(on_release=pop.dismiss)
        pop.open()


if __name__ == "__main__":
    FlexiPlanMobileApp().run()