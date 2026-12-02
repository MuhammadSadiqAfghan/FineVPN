"""FineVPN production launcher: background services plus Gunicorn web workers."""
import os
import sys
import app as finevpn


def main():
    finevpn.init_db()
    # Force initial credentials to be generated before the panel starts.
    finevpn.get_admin_credentials()
    finevpn.restart_xray()
    finevpn.start_nginx()
    finevpn.start_stats_collector()
    finevpn.start_telegram_bot()

    bind_port = str(finevpn.FLASK_PORT)
    sys.argv = [
        "gunicorn",
        "--bind", f"127.0.0.1:{bind_port}",
        "--workers", "1",
        "--threads", "8",
        "--timeout", "120",
        "--access-logfile", "-",
        "--error-logfile", "-",
        "app:app",
    ]
    from gunicorn.app.wsgiapp import run
    run()


if __name__ == "__main__":
    main()
