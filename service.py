import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from notify_helper import get_data_file_path, process_reminders, write_service_heartbeat

try:
    from jnius import autoclass

    PythonService = autoclass("org.kivy.android.PythonService")
    if PythonService.mService is not None:
        PythonService.mService.setAutoRestartService(True)
except Exception as e:
    print("AutoRestart skip:", e)


def main():
    data_file = get_data_file_path()
    print("FlexiPlan service aktif. File data:", data_file)

    while True:
        try:
            write_service_heartbeat(data_file)
            process_reminders(data_file)
        except Exception as e:
            print("Error loop service FlexiPlan:", e)
        time.sleep(10)


if __name__ == "__main__":
    main()
