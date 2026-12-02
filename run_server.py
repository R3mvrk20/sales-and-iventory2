"""Starts the SIS server for the desktop app (also works on its own).

Electron sets SIS_PORT, SIS_DATA_DIR and SIS_DEBUG, then starts this script (in
development) or the packaged sis-server.exe built from it.
"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("SIS_DEBUG", "0")
    port = os.environ.get("SIS_PORT", "8765")

    import django
    from django.conf import settings

    django.setup()

    # The packaged app has no console window, so keep a log file for troubleshooting.
    if getattr(sys, "frozen", False):
        log_path = settings.DATA_DIR / "server.log"
        if log_path.exists() and log_path.stat().st_size > 1_000_000:
            log_path.unlink()
        log = open(log_path, "a", buffering=1, encoding="utf-8")
        sys.stdout = log
        sys.stderr = log

    from django.core.management import call_command

    # Creates the database on first run and applies updates after an upgrade.
    call_command("migrate", interactive=False, verbosity=0)
    # 127.0.0.1 only: nothing outside this computer can reach the system.
    # --insecure lets the server serve the bundled CSS and JavaScript with DEBUG off.
    call_command("runserver", f"127.0.0.1:{port}", "--noreload", "--insecure")


if __name__ == "__main__":
    main()
