"""Entry point per buildozer/python-for-android (Android).

p4a richiede un file `main.py` nella root dell'app come punto di ingresso.
L'app Kivy vera e propria vive in `main_android.py`.
"""

import os


def _fix_android_home():
    """Su Android HOME punta a /data (non scrivibile): Reticulum e altre lib
    hanno bisogno di una directory privata dell'app."""
    if "ANDROID_ARGUMENT" not in os.environ:
        return
    private = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH")
    if not private:
        return
    os.environ["HOME"] = private
    try:
        os.makedirs(private, exist_ok=True)
    except OSError:
        pass


_fix_android_home()

from main_android import main

if __name__ == "__main__":
    main()
