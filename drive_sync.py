import io
import os
import threading
from datetime import datetime
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

SCOPES = ["https://www.googleapis.com/auth/drive.file"]

ROOT_FOLDER_NAME = "COISINHA-HUB"
LOGS_FOLDER_NAME = "logs-e-entregas"
HANDOFFS_FOLDER_NAME = "handoffs"
LOG_FILENAME = "Coisinha_Log.txt"

_drive_lock = threading.Lock()
_cached_log_file_id = None


def _escapar_query(valor: str) -> str:
    return valor.replace("\\", "\\\\").replace("'", "\\'")


def get_drive_service():
    creds = None
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("credentials.json"):
                raise FileNotFoundError(
                    "Falta o credentials.json em C:\\Users\\LattePanda\\Coisinha"
                )
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)

        with open("token.json", "w", encoding="utf-8") as token:
            token.write(creds.to_json())

    return build("drive", "v3", credentials=creds)


def _encontrar_ou_criar_pasta(service, nome: str, parent_id: str | None = None) -> str:
    nome_esc = _escapar_query(nome)
    partes = [
        f"name='{nome_esc}'",
        "mimeType='application/vnd.google-apps.folder'",
        "trashed=false",
    ]
    if parent_id:
        partes.append(f"'{parent_id}' in parents")
    else:
        partes.append("'root' in parents")

    query = " and ".join(partes)
    res = (
        service.files()
        .list(q=query, spaces="drive", fields="files(id, name)")
        .execute()
    )
    files = res.get("files", [])
    if files:
        return files[0]["id"]

    meta = {
        "name": nome,
        "mimeType": "application/vnd.google-apps.folder",
    }
    if parent_id:
        meta["parents"] = [parent_id]

    created = service.files().create(body=meta, fields="id").execute()
    return created["id"]


def _obter_pasta_logs(service) -> str:
    hub_id = _encontrar_ou_criar_pasta(service, ROOT_FOLDER_NAME, parent_id=None)
    return _encontrar_ou_criar_pasta(service, LOGS_FOLDER_NAME, parent_id=hub_id)


def _encontrar_ou_criar_log(service) -> str:
    global _cached_log_file_id
    if _cached_log_file_id:
        return _cached_log_file_id

    folder_id = _obter_pasta_logs(service)
    nome_esc = _escapar_query(LOG_FILENAME)
    query = (
        f"name='{nome_esc}' and '{folder_id}' in parents and trashed=false"
    )
    res = (
        service.files()
        .list(q=query, spaces="drive", fields="files(id, name)")
        .execute()
    )
    files = res.get("files", [])
    if files:
        _cached_log_file_id = files[0]["id"]
        return _cached_log_file_id

    meta = {
        "name": LOG_FILENAME,
        "mimeType": "text/plain",
        "parents": [folder_id],
    }
    media = MediaIoBaseUpload(
        io.BytesIO("=== Log da Coisinha ===\n".encode("utf-8")),
        mimetype="text/plain",
    )
    created = service.files().create(body=meta, media_body=media, fields="id").execute()
    _cached_log_file_id = created["id"]
    return _cached_log_file_id


def registar_na_drive(texto: str):
    global _cached_log_file_id
    if not texto or not texto.strip():
        return

    with _drive_lock:
        service = get_drive_service()
        file_id = _encontrar_ou_criar_log(service)

        try:
            req = service.files().get_media(fileId=file_id)
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            atual = buf.getvalue().decode("utf-8", errors="replace")
        except Exception:
            # Se o ficheiro em cache foi apagado/movido, força nova resolução uma vez
            _cached_log_file_id = None
            file_id = _encontrar_ou_criar_log(service)
            req = service.files().get_media(fileId=file_id)
            buf = io.BytesIO()
            downloader = MediaIoBaseDownload(buf, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            atual = buf.getvalue().decode("utf-8", errors="replace")

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        novo_conteudo = f"{atual}\n[{timestamp}] {texto.strip()}\n"

        media = MediaIoBaseUpload(
            io.BytesIO(novo_conteudo.encode("utf-8")),
            mimetype="text/plain",
            resumable=False,
        )
        service.files().update(fileId=file_id, media_body=media).execute()
        print(f"[Drive] Guardado em {ROOT_FOLDER_NAME}/{LOGS_FOLDER_NAME}/{LOG_FILENAME}")


if __name__ == "__main__":
    registar_na_drive("Teste de ligação no caminho oficial da Drive.")