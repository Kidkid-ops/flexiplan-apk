import json
import os
import time
from datetime import datetime

DATA_FILE_NAME = "flexiplan_tasks.json"
HEARTBEAT_FILE_NAME = "flexiplan_service_hb.txt"
ALARM_REPEAT_SEC = 120  # Ulang alarm tiap 2 menit jika belum direspons
MAX_ALARM_REPEATS = 15  # Batas aman pengulangan (30 menit)


def is_android():
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def get_android_context():
    if not is_android():
        return None
    from jnius import autoclass

    # Saat berjalan di dalam service.py
    try:
        PythonService = autoclass("org.kivy.android.PythonService")
        if PythonService.mService is not None:
            return PythonService.mService.getApplicationContext()
    except Exception:
        pass

    # Saat berjalan di dalam main.py
    try:
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        if PythonActivity.mActivity is not None:
            return PythonActivity.mActivity.getApplicationContext()
    except Exception:
        pass

    return None


def get_storage_dir(fallback_dir=None):
    ctx = get_android_context()
    if ctx is not None:
        try:
            return ctx.getFilesDir().getAbsolutePath()
        except Exception:
            pass
    return fallback_dir or os.path.dirname(os.path.abspath(__file__))


def get_data_file_path(fallback_dir=None):
    arg = os.environ.get("PYTHON_SERVICE_ARGUMENT", "").strip()
    if arg and arg.endswith(".json"):
        return arg
    return os.path.join(get_storage_dir(fallback_dir), DATA_FILE_NAME)


def get_heartbeat_file_path(data_file=None):
    base_dir = os.path.dirname(data_file or get_data_file_path())
    return os.path.join(base_dir, HEARTBEAT_FILE_NAME)


def write_service_heartbeat(data_file):
    hb_path = get_heartbeat_file_path(data_file)
    try:
        os.makedirs(os.path.dirname(hb_path), exist_ok=True)
        tmp = hb_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(str(time.time()))
        os.replace(tmp, hb_path)
    except Exception as e:
        print("Heartbeat write error:", e)


def is_service_alive(data_file, max_age=45):
    hb_path = get_heartbeat_file_path(data_file)
    try:
        if not os.path.exists(hb_path):
            return False
        with open(hb_path, "r", encoding="utf-8") as f:
            ts = float(f.read().strip())
        return (time.time() - ts) <= max_age
    except Exception:
        return False


def normalize_task(item):
    item.setdefault("id", 1)
    item.setdefault("title", "Kegiatan")
    item.setdefault("category", "Akademik")
    item.setdefault("work_time", "")
    item.setdefault("deadline", "")
    item.setdefault("urgency", "Normal")
    item.setdefault("status", "Aktif")
    item.setdefault("remind_mode", "alarm")  # "once", "triple", "alarm"
    item.setdefault("notified_work", False)
    item.setdefault("notified_pre", False)
    item.setdefault("notified_due", False)
    item.setdefault("work_acked", False)
    item.setdefault("due_acked", False)
    item.setdefault("last_work_remind", "")
    item.setdefault("last_due_remind", "")
    item.setdefault("work_repeat_count", 0)
    item.setdefault("due_repeat_count", 0)
    item.setdefault("alarm_ringing", False)
    item.setdefault("alarm_stage", "")
    return item


def load_tasks_from_file(data_file):
    if not os.path.exists(data_file):
        return None
    try:
        with open(data_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        return [normalize_task(dict(t)) for t in data]
    except Exception as e:
        print("Gagal membaca JSON:", e)
        return None


def save_tasks_to_file(data_file, tasks):
    try:
        parent = os.path.dirname(data_file)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp = data_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(tasks, f, ensure_ascii=False, indent=2)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(tmp, data_file)
        return True
    except Exception as e:
        print("Gagal menyimpan JSON:", e)
        return False


def acquire_brief_wakelock(timeout_ms=5000):
    if not is_android():
        return
    try:
        from jnius import autoclass

        ctx = get_android_context()
        if ctx is None:
            return
        Context = autoclass("android.content.Context")
        PowerManager = autoclass("android.os.PowerManager")
        pm = ctx.getSystemService(Context.POWER_SERVICE)
        wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "FlexiPlan:ReminderLock")
        wl.setReferenceCounted(False)
        wl.acquire(int(timeout_ms))
    except Exception as e:
        print("WakeLock skip:", e)


def send_native_notification(title, message, notif_id=101, is_alarm=False):
    """Kirim notifikasi/alarm native Android (API 24-33+) dengan suara & getar."""
    if is_android():
        try:
            from jnius import autoclass

            context = get_android_context()
            if context is None:
                raise RuntimeError("Android context belum siap")

            acquire_brief_wakelock(5000)

            Context = autoclass("android.content.Context")
            NotificationManager = autoclass("android.app.NotificationManager")
            NotificationChannel = autoclass("android.app.NotificationChannel")
            NotificationBuilder = autoclass("android.app.Notification$Builder")
            BigTextStyle = autoclass("android.app.Notification$BigTextStyle")
            Notification = autoclass("android.app.Notification")
            PendingIntent = autoclass("android.app.PendingIntent")
            Intent = autoclass("android.content.Intent")
            RingtoneManager = autoclass("android.media.RingtoneManager")
            AudioAttributes = autoclass("android.media.AudioAttributes")
            AudioAttributesBuilder = autoclass("android.media.AudioAttributes$Builder")
            BuildVersion = autoclass("android.os.Build$VERSION")

            nm = context.getSystemService(Context.NOTIFICATION_SERVICE)

            channel_id = "flexiplan_alarm_channel_v2" if is_alarm else "flexiplan_notif_channel_v2"
            channel_name = "Alarm Jadwal FlexiPlan" if is_alarm else "Pengingat Jadwal FlexiPlan"

            sound_uri = RingtoneManager.getDefaultUri(
                RingtoneManager.TYPE_ALARM if is_alarm else RingtoneManager.TYPE_NOTIFICATION
            )
            if sound_uri is None:
                sound_uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)

            if BuildVersion.SDK_INT >= 26:
                channel = NotificationChannel(
                    channel_id,
                    channel_name,
                    NotificationManager.IMPORTANCE_HIGH,
                )
                channel.setDescription("Pengingat dan alarm jadwal FlexiPlan")
                channel.enableVibration(True)
                try:
                    pattern = [0, 600, 250, 600, 250, 600] if is_alarm else [0, 400, 200, 400]
                    channel.setVibrationPattern(pattern)
                except Exception:
                    pass
                try:
                    if sound_uri is not None:
                        attrs = (
                            AudioAttributesBuilder()
                            .setUsage(
                                AudioAttributes.USAGE_ALARM
                                if is_alarm
                                else AudioAttributes.USAGE_NOTIFICATION
                            )
                            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                            .build()
                        )
                        channel.setSound(sound_uri, attrs)
                except Exception:
                    pass
                try:
                    channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC)
                except Exception:
                    pass
                try:
                    if is_alarm:
                        channel.setBypassDnd(True)
                except Exception:
                    pass
                nm.createNotificationChannel(channel)
                builder = NotificationBuilder(context, channel_id)
            else:
                builder = NotificationBuilder(context)
                try:
                    builder.setPriority(Notification.PRIORITY_MAX if is_alarm else Notification.PRIORITY_HIGH)
                except Exception:
                    pass
                try:
                    if sound_uri is not None:
                        builder.setSound(sound_uri)
                except Exception:
                    pass
                try:
                    pattern = [0, 600, 250, 600] if is_alarm else [0, 400, 200, 400]
                    builder.setVibrate(pattern)
                except Exception:
                    pass

            icon_id = context.getApplicationInfo().icon
            if not icon_id:
                icon_id = autoclass("android.R$drawable").ic_dialog_info

            builder.setSmallIcon(icon_id)
            builder.setContentTitle(str(title))
            builder.setContentText(str(message))
            builder.setAutoCancel(True)

            try:
                builder.setStyle(BigTextStyle().bigText(str(message)))
            except Exception:
                pass

            try:
                builder.setCategory(
                    Notification.CATEGORY_ALARM if is_alarm else Notification.CATEGORY_REMINDER
                )
            except Exception:
                pass

            try:
                builder.setVisibility(Notification.VISIBILITY_PUBLIC)
            except Exception:
                pass

            try:
                pm = context.getPackageManager()
                launch_intent = pm.getLaunchIntentForPackage(context.getPackageName())
                if launch_intent is not None:
                    launch_intent.setFlags(
                        Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP
                    )
                    flags = PendingIntent.FLAG_UPDATE_CURRENT
                    if BuildVersion.SDK_INT >= 23:
                        flags |= PendingIntent.FLAG_IMMUTABLE
                    pi = PendingIntent.getActivity(
                        context, int(notif_id) & 0x7FFFFFFF, launch_intent, flags
                    )
                    builder.setContentIntent(pi)
            except Exception:
                pass

            nm.notify(int(notif_id) & 0x7FFFFFFF, builder.build())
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


def cancel_notification(notif_id):
    if not is_android():
        return
    try:
        from jnius import autoclass

        context = get_android_context()
        if context is None:
            return
        Context = autoclass("android.content.Context")
        nm = context.getSystemService(Context.NOTIFICATION_SERVICE)
        nm.cancel(int(notif_id) & 0x7FFFFFFF)
    except Exception:
        pass


def cancel_task_notifications(task_id):
    base = int(task_id) * 10
    for offset in (0, 1, 2):
        cancel_notification(base + offset)


def _should_repeat(now, last_str, repeat_count):
    if int(repeat_count) >= MAX_ALARM_REPEATS:
        return False
    if not last_str:
        return True
    try:
        last_dt = datetime.strptime(last_str, "%Y-%m-%d %H:%M:%S")
        return (now - last_dt).total_seconds() >= ALARM_REPEAT_SEC
    except Exception:
        return True


def _parse_dt(val):
    val = (val or "").strip()
    if not val:
        return None
    try:
        return datetime.strptime(val, "%Y-%m-%d %H:%M")
    except Exception:
        return None


def process_reminders(data_file):
    """Evaluasi semua pengingat & alarm dari JSON terbaru. Mengembalikan (changed, tasks)."""
    tasks = load_tasks_from_file(data_file)
    if not tasks:
        return (False, tasks or [])

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    changed = False

    for task in tasks:
        if task.get("status") != "Aktif":
            continue

        tid = int(task.get("id", 0))
        title = task.get("title", "Kegiatan")
        mode = task.get("remind_mode", "alarm")
        work_dt = _parse_dt(task.get("work_time", ""))
        due_dt = _parse_dt(task.get("deadline", ""))

        # --- MODE 1x (SEKALI) ---
        if mode == "once":
            if work_dt and not task.get("notified_work"):
                diff = (work_dt - now).total_seconds()
                if -300 <= diff <= 10:
                    send_native_notification(
                        "Pengingat Kegiatan",
                        f"Waktunya mengerjakan: {title}",
                        notif_id=tid * 10 + 0,
                        is_alarm=False,
                    )
                    task["notified_work"] = True
                    changed = True
            elif not work_dt and due_dt and not task.get("notified_due"):
                diff = (due_dt - now).total_seconds()
                if -300 <= diff <= 10:
                    send_native_notification(
                        "Tenggat Waktu Tiba!",
                        f"Batas waktu: {title}",
                        notif_id=tid * 10 + 2,
                        is_alarm=True,
                    )
                    task["notified_due"] = True
                    changed = True
            continue

        # --- MODE 3x (BERTAHAP) ---
        if mode == "triple":
            if work_dt and not task.get("notified_work"):
                w_diff = (work_dt - now).total_seconds()
                if -300 <= w_diff <= 10:
                    send_native_notification(
                        "Waktunya Mulai Mengerjakan!",
                        f"Jadwal: {title} (Tenggat: {task.get('deadline', '-')})",
                        notif_id=tid * 10 + 0,
                        is_alarm=False,
                    )
                    task["notified_work"] = True
                    changed = True
                    continue

            if due_dt:
                d_diff = (due_dt - now).total_seconds()
                gap_ok = (not work_dt) or ((due_dt - work_dt).total_seconds() > 900)
                if gap_ok and 0 < d_diff <= 900 and not task.get("notified_pre"):
                    send_native_notification(
                        "15 Menit Menuju Tenggat",
                        f"{title} ({task.get('deadline', '-')})",
                        notif_id=tid * 10 + 1,
                        is_alarm=False,
                    )
                    task["notified_pre"] = True
                    changed = True
                elif -300 <= d_diff <= 10 and not task.get("notified_due"):
                    send_native_notification(
                        "Tenggat Waktu Tiba!",
                        f"Batas waktu habis: {title}",
                        notif_id=tid * 10 + 2,
                        is_alarm=True,
                    )
                    task["notified_due"] = True
                    changed = True
            continue

        # --- MODE ALARM (BERULANG TIAP 2 MENIT SAMPAI DIHENTIKAN / SELESAI) ---
        fired_this_tick = False

        # Tahap 1: Alarm Mulai Mengerjakan
        if work_dt and not task.get("work_acked"):
            w_diff = (work_dt - now).total_seconds()
            before_due = (not due_dt) or (now < due_dt)
            if before_due and w_diff <= 10 and (now - work_dt).total_seconds() <= 7200:
                should_fire = False
                if not task.get("notified_work") and w_diff >= -300:
                    should_fire = True
                elif task.get("notified_work") and _should_repeat(
                    now, task.get("last_work_remind", ""), task.get("work_repeat_count", 0)
                ):
                    should_fire = True

                if should_fire:
                    rep = int(task.get("work_repeat_count", 0)) + 1
                    send_native_notification(
                        f"ALARM #{rep}: Mulai Mengerjakan!",
                        f"{title} — Buka FlexiPlan untuk Matikan Alarm / Selesai.",
                        notif_id=tid * 10 + 0,
                        is_alarm=True,
                    )
                    task["notified_work"] = True
                    task["last_work_remind"] = now_str
                    task["work_repeat_count"] = rep
                    task["alarm_ringing"] = True
                    task["alarm_stage"] = "work"
                    changed = True
                    fired_this_tick = True

        if fired_this_tick:
            continue

        if not due_dt:
            continue

        d_diff = (due_dt - now).total_seconds()

        # Tahap 2: Peringatan H-15 Menit (sekali)
        gap_ok = (not work_dt) or ((due_dt - work_dt).total_seconds() > 900)
        if gap_ok and 0 < d_diff <= 900 and not task.get("notified_pre"):
            send_native_notification(
                "15 Menit Menuju Tenggat",
                f"{title} ({task.get('deadline', '-')})",
                notif_id=tid * 10 + 1,
                is_alarm=False,
            )
            task["notified_pre"] = True
            changed = True

        # Tahap 3: Alarm Tenggat Waktu (berulang tiap 2 menit)
        if not task.get("due_acked") and -7200 <= d_diff <= 10:
            should_fire_due = False
            if not task.get("notified_due") and d_diff >= -300:
                should_fire_due = True
            elif task.get("notified_due") and _should_repeat(
                now, task.get("last_due_remind", ""), task.get("due_repeat_count", 0)
            ):
                should_fire_due = True

            if should_fire_due:
                rep = int(task.get("due_repeat_count", 0)) + 1
                send_native_notification(
                    f"ALARM #{rep}: Tenggat Waktu Tiba!",
                    f"Batas waktu: {title} — Tandai Selesai / Matikan Alarm.",
                    notif_id=tid * 10 + 2,
                    is_alarm=True,
                )
                task["notified_due"] = True
                task["last_due_remind"] = now_str
                task["due_repeat_count"] = rep
                task["alarm_ringing"] = True
                task["alarm_stage"] = "due"
                changed = True

    if changed:
        save_tasks_to_file(data_file, tasks)

    return (changed, tasks)
