"""Android signing material handed to the build workflow.

Android only installs an APK over an existing one when both are signed with the
same key. The upstream workflow used to build with `signingConfigs.debug`, so
the APK was signed by the debug keystore that Gradle creates on the fly on a
fresh CI runner -- a brand new random key on every run, hence "signatures do not
match" on every update.

The keystore below is committed on purpose so that every build this server
produces carries the same signature. It is a self-signed key for the custom
client only; it never touches the official RustDesk signature.
"""

import base64
from pathlib import Path

from django.conf import settings

KEYSTORE_PATH = Path(settings.BASE_DIR) / 'scripts' / 'android-signing.p12'
KEYSTORE_ALIAS = 'rdgen'
# PKCS#12 keeps key and store password identical; both are also needed by the
# workflow, so they are exported with the keystore.
KEYSTORE_PASSWORD = 'rdgenAndroid2026'


def android_signing_env():
    """secrets.json entries the Android workflow needs to sign the APK."""
    try:
        key = KEYSTORE_PATH.read_bytes()
    except OSError:
        return {}
    return {
        'ANDROID_SIGNING_KEY': base64.b64encode(key).decode(),
        'ANDROID_ALIAS': KEYSTORE_ALIAS,
        'ANDROID_KEY_STORE_PASSWORD': KEYSTORE_PASSWORD,
        'ANDROID_KEY_PASSWORD': KEYSTORE_PASSWORD,
    }
