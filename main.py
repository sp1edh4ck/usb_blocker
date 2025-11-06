import wmi
import subprocess
import time
import re
import os

OPEN = False
WHITELIST_FILE = "whitelist.txt"

blocked_devices = set()
ALLOWED_DEVICES = set()


def get_device_info(device_id: str):
    """Извлекает VID и PID из строки DeviceID."""
    match = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", device_id, re.I)
    return match.groups() if match else (None, None)


def run_powershell(cmd):
    """Безопасный запуск PowerShell команды."""
    return subprocess.run(["powershell", "-Command", cmd], shell=True, capture_output=True, text=True)


def disable_device(device_id):
    """Отключает устройство."""
    cmd = f"Disable-PnpDevice -InstanceId '{device_id}' -Confirm:$false"
    result = run_powershell(cmd)
    if result.returncode == 0:
        print(f"[−] {device_id} отключено.")
    else:
        print(f"[!] Не удалось отключить {device_id}: {result.stderr.strip()}")


def enable_device(device_id):
    """Включает устройство."""
    cmd = f"Enable-PnpDevice -InstanceId '{device_id}' -Confirm:$false"
    result = run_powershell(cmd)
    if result.returncode == 0:
        print(f"[+] {device_id} включено.")
    else:
        print(f"[!] Не удалось включить {device_id}: {result.stderr.strip()}")


def load_whitelist():
    """Загрузка белого списка, если режим защиты."""
    global ALLOWED_DEVICES
    if not os.path.exists(WHITELIST_FILE):
        print("[*] Файл белого списка не найден. Создаю новый...")
        generate_whitelist()
    with open(WHITELIST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(":")
            if len(parts) == 2:
                ALLOWED_DEVICES.add((parts[0].strip().upper(), parts[1].strip().upper()))
    print(f"[*] Загружено {len(ALLOWED_DEVICES)} устройств из белого списка.")


def generate_whitelist():
    """Создаёт whitelist.txt с текущими устройствами."""
    w = wmi.WMI()
    with open(WHITELIST_FILE, "w", encoding="utf-8") as f:
        f.write("# Белый список разрешённых USB устройств\n# Формат: VID:PID\n\n")
        for usb in w.Win32_PnPEntity():
            if "USB" in (usb.PNPDeviceID or ""):
                vid, pid = get_device_info(usb.PNPDeviceID or "")
                if vid and pid:
                    f.write(f"{vid}:{pid}\n")
    print(f"[*] Создан новый {WHITELIST_FILE}")


def unblock_disabled_devices(w):
    """Включает все устройства, которые находятся в состоянии 'Disabled'."""
    for usb in w.Win32_PnPEntity():
        if "USB" not in (usb.PNPDeviceID or ""):
            continue
        status = (usb.Status or "").lower()
        if status != "ok":
            print(f"[!] Найдено неактивное устройство: {usb.Name} ({usb.PNPDeviceID}) — пробую включить.")
            enable_device(usb.PNPDeviceID)


def monitor_usb():
    w = wmi.WMI()
    watcher = w.Win32_DeviceChangeEvent.watch_for()
    print("[*] Мониторинг USB устройств запущен...\n")
    if OPEN:
        print("[*] Режим ОТКРЫТ: разблокирую все отключённые устройства и разрешаю все подключения.")
        unblock_disabled_devices(w)
        while True:
            try:
                event = watcher()
                for usb in w.Win32_PnPEntity():
                    if "USB" not in (usb.PNPDeviceID or ""):
                        continue
                    status = (usb.Status or "").lower()
                    if status != "ok":
                        print(f"[!] Подключено отключённое ранее устройство: {usb.Name}")
                        enable_device(usb.PNPDeviceID)
            except Exception as e:
                print(f"[Ошибка] {e}")
                time.sleep(2)
    else:
        print("[*] Режим ЗАКРЫТ: разрешены только устройства из белого списка.")
        load_whitelist()
        while True:
            try:
                event = watcher()
                for usb in w.Win32_PnPEntity():
                    if "USB" not in (usb.PNPDeviceID or ""):
                        continue
                    device_id = usb.PNPDeviceID
                    vid, pid = get_device_info(device_id or "")
                    if not vid or not pid:
                        continue
                    if (vid.upper(), pid.upper()) not in ALLOWED_DEVICES:
                        if device_id not in blocked_devices:
                            print(f"[!] Блокирую неразрешённое устройство: {usb.Name}")
                            disable_device(device_id)
                            blocked_devices.add(device_id)
            except Exception as e:
                print(f"[Ошибка] {e}")
                time.sleep(1)

if __name__ == "__main__":
    if OPEN:
        print("[*] Активирован открытый режим.")
    else:
        print("[*] Активирован закрытый режим.")
    monitor_usb()
