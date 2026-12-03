"""Writes basic PowerShell/CMD commands from a request (template library; the chat model is used when installed)."""
import re
from .textfa import norm

LIB = [
    (("آی پی", "ip", "ipconfig"), "ipconfig /all", "نمایش اطلاعات شبکه و آی‌پی"),
    (("رم", "ram", "حافظه"), "Get-CimInstance Win32_OperatingSystem | Select FreePhysicalMemory,TotalVisibleMemorySize", "نمایش رم آزاد و کل"),
    (("دیسک", "فضا", "disk", "space"), "Get-PSDrive -PSProvider FileSystem | Select Name,@{n='Free(GB)';e={[math]::Round($_.Free/1GB,1)}},@{n='Used(GB)';e={[math]::Round($_.Used/1GB,1)}}", "فضای خالی درایوها"),
    (("پینگ", "ping"), "ping google.com", "تست اتصال اینترنت"),
    (("پروسه", "پردازش", "process", "tasklist"), "Get-Process | Sort WS -Desc | Select -First 15 Name,@{n='MB';e={[int]($_.WS/1MB)}}", "۱۵ پردازش پرمصرف"),
    (("فایل ها", "لیست", "files", "list", "dir"), "Get-ChildItem -Force", "لیست فایل‌های پوشه فعلی"),
    (("پوشه بساز", "mkdir", "folder"), "New-Item -ItemType Directory -Path 'D:\\NewFolder'", "ساخت پوشه"),
    (("کپی", "copy"), "Copy-Item -Path 'C:\\source\\*' -Destination 'D:\\backup' -Recurse", "کپی فایل‌ها"),
    (("کش", "dns", "cache"), "ipconfig /flushdns", "پاک‌کردن کش DNS"),
    (("وای فای", "wifi", "شبکه ها"), "netsh wlan show profiles", "لیست وای‌فای‌های ذخیره‌شده"),
    (("سیستم", "مشخصات", "systeminfo"), "systeminfo", "مشخصات کامل سیستم"),
    (("موقت", "temp"), "Remove-Item $env:TEMP\\* -Recurse -Force -ErrorAction SilentlyContinue", "پاک‌کردن فایل‌های موقت"),
    (("سرویس", "service"), "Get-Service | Where Status -eq Running", "سرویس‌های در حال اجرا"),
    (("استارتاپ", "startup"), "Get-CimInstance Win32_StartupCommand | Select Name,Command", "برنامه‌های شروع خودکار"),
]
DANGER = re.compile(r"(format\s+[a-z]:|rm\s+-rf\s+/|remove-item\s+['\"]?[a-z]:\\['\"]?\s|del\s+/s\s+/q\s+[a-z]:\\|"
                    r"diskpart|reg\s+delete\s+hk|bcdedit|cipher\s+/w|clean\s+all)", re.I)


def write(request):
    t = norm(request)
    for keys, code, desc in LIB:
        if any(k in t for k in keys):
            return code, desc
    return None, None


def is_dangerous(cmd):
    return bool(DANGER.search(cmd))
