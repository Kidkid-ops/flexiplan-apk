[app]
title = FlexiPlan
package.name = flexiplan
package.domain = org.test
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 0.1
icon.filename = %(source.dir)s/FlexiPlan_512x512.png
presplash.filename = %(source.dir)s/FlexiPlan_512x512.png
requirements = python3,kivy,plyer,pyjnius
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,VIBRATE,POST_NOTIFICATIONS,FOREGROUND_SERVICE,WAKE_LOCK
android.api = 33
android.minapi = 24
android.ndk = 25b
android.build_tools = 34.0.0
android.accept_sdk_license = True
android.archs = arm64-v8a
android.allow_backup = True
p4a.branch = release-2024.01.21
services = Pengingat:service.py:foreground

[buildozer]
log_level = 2
warn_on_root = 0
