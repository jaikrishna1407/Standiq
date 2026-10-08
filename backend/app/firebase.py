import json
import os
from pathlib import Path

import firebase_admin
import google.auth
from google.auth.exceptions import DefaultCredentialsError
from firebase_admin import credentials, firestore
from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")


def _project_options(project_id=None):
    project_id = (
        project_id
        or os.getenv("FIREBASE_PROJECT_ID")
        or os.getenv("GOOGLE_CLOUD_PROJECT")
        or os.getenv("GCLOUD_PROJECT")
    )
    return {"projectId": project_id} if project_id else {}


def _resolve_path(value):
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return path.resolve()


def initialize_firebase():
    if firebase_admin._apps:
        return firestore.client()

    service_account_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")
    if service_account_json:
        try:
            service_account_info = json.loads(service_account_json)
            cred = credentials.Certificate(service_account_info)
            firebase_admin.initialize_app(
                cred,
                options=_project_options(service_account_info.get("project_id")),
            )
            print("Firebase initialized using environment credentials.")
            return firestore.client()
        except Exception as exc:
            raise RuntimeError(
                "Firebase initialization failed using FIREBASE_SERVICE_ACCOUNT_JSON."
            ) from exc

    configured_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
    application_credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    default_path = BACKEND_DIR / "credentials" / "firebase-service-account.json"
    cred_path = (
        _resolve_path(configured_path)
        if configured_path
        else default_path
    )

    if cred_path.is_file():
        try:
            service_account_info = json.loads(cred_path.read_text(encoding="utf-8"))
            cred = credentials.Certificate(service_account_info)
            firebase_admin.initialize_app(
                cred,
                options=_project_options(service_account_info.get("project_id")),
            )
            print(f"Firebase initialized using credentials file: {cred_path}")
            return firestore.client()
        except Exception as exc:
            raise RuntimeError(
                f"Firebase initialization failed using credentials file: {cred_path}"
            ) from exc

    if configured_path:
        raise FileNotFoundError(
            f"FIREBASE_CREDENTIALS_PATH does not exist: {cred_path}"
        )

    if application_credentials_path:
        application_credentials_path = _resolve_path(application_credentials_path)
        if not application_credentials_path.is_file():
            raise FileNotFoundError(
                "GOOGLE_APPLICATION_CREDENTIALS does not exist: "
                f"{application_credentials_path}"
            )
        try:
            cred = credentials.Certificate(str(application_credentials_path))
            firebase_admin.initialize_app(cred, options=_project_options())
            print(
                "Firebase initialized using GOOGLE_APPLICATION_CREDENTIALS: "
                f"{application_credentials_path}"
            )
            return firestore.client()
        except Exception as exc:
            raise RuntimeError(
                "Firebase initialization failed using "
                f"GOOGLE_APPLICATION_CREDENTIALS: {application_credentials_path}"
            ) from exc

    try:
        _, adc_project_id = google.auth.default()
    except DefaultCredentialsError as exc:
        print(
            "Warning: Firebase is not connected: no service-account credentials "
            "or Google Application Default Credentials were found. Set "
            "FIREBASE_SERVICE_ACCOUNT_JSON, FIREBASE_CREDENTIALS_PATH, "
            "GOOGLE_APPLICATION_CREDENTIALS, or configure gcloud ADC."
        )
        return None

    try:
        firebase_admin.initialize_app(
            credentials.ApplicationDefault(),
            options=_project_options(adc_project_id),
        )
        print("Firebase initialized using Google Application Default Credentials.")
        return firestore.client()
    except Exception as exc:
        raise RuntimeError(
            "Firebase initialization failed using Google Application Default "
            "Credentials."
        ) from exc


db = initialize_firebase()