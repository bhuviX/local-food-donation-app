import json
import os

try:
    import firebase_admin
    from firebase_admin import auth as firebase_auth
    from firebase_admin import credentials
except ImportError:
    firebase_admin = None
    firebase_auth = None
    credentials = None


def get_firebase_web_config():
    return {
        "apiKey": os.getenv("FIREBASE_API_KEY", ""),
        "authDomain": os.getenv("FIREBASE_AUTH_DOMAIN", ""),
        "projectId": os.getenv("FIREBASE_PROJECT_ID", ""),
        "storageBucket": os.getenv("FIREBASE_STORAGE_BUCKET", ""),
        "messagingSenderId": os.getenv("FIREBASE_MESSAGING_SENDER_ID", ""),
        "appId": os.getenv("FIREBASE_APP_ID", ""),
    }


def is_firebase_web_configured():
    config = get_firebase_web_config()
    required_keys = ["apiKey", "authDomain", "projectId", "appId"]
    return all(config[key] for key in required_keys)


def is_firebase_admin_configured():
    return bool(firebase_admin and os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON"))


def initialize_firebase_admin():
    if not is_firebase_admin_configured():
        return False

    if firebase_admin._apps:
        return True

    service_account = json.loads(os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON", "{}"))
    firebase_admin.initialize_app(credentials.Certificate(service_account))
    return True


def verify_firebase_token(id_token):
    initialize_firebase_admin()
    return firebase_auth.verify_id_token(id_token)
