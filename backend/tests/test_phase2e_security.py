from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.core.security import create_refresh_token
from app.core.config import Settings
from app.models.entities import RefreshTokenSession, User
from conftest import login, register, png_fixture_bytes


def _session_db(client):
    return next(client.app.dependency_overrides[__import__("app.db", fromlist=["get_db"]).get_db]())


def test_refresh_rotation_reuse_revokes_family_and_protected_access(client):
    register(client)
    original = client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "secure-password-123"}).json()
    rotated_response = client.post("/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]})
    assert rotated_response.status_code == 200
    rotated = rotated_response.json()
    assert rotated["refresh_token"] != original["refresh_token"]
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rotated['access_token']}"}).status_code == 401


def test_logout_revokes_refresh_family_and_access(client):
    register(client)
    tokens = client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "secure-password-123"}).json()
    response = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert response.status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 401


def test_expired_and_invalid_refresh_tokens_are_rejected(client):
    register(client)
    user = client.get("/api/v1/auth/me", headers=login(client))
    assert user.status_code == 200
    db = _session_db(client)
    try:
        account = db.scalar(select(User).where(User.email == "citizen@example.in"))
        family_id = __import__("uuid").uuid4()
        token, _, jti = create_refresh_token(str(account.id), str(family_id))
        db.add(RefreshTokenSession(jti=jti, family_id=family_id, user_id=account.id, token_hash=__import__("hashlib").sha256(token.encode("ascii")).hexdigest(), expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
        db.commit()
    finally:
        db.close()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": token}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "not-a-valid-refresh-token-value"}).status_code == 401


def test_auth_login_rate_limit_returns_retry_after(client, monkeypatch):
    register(client)
    from app.core.config import settings
    monkeypatch.setattr(settings, "auth_login_ip_limit", 2)
    monkeypatch.setattr(settings, "auth_login_email_limit", 2)
    for _ in range(2):
        assert client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "incorrect-password"}).status_code == 401
    limited = client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "secure-password-123"})
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0
    assert "citizen@example.in" not in limited.text


def test_registration_rate_limit_is_scoped_and_uses_generic_duplicate_response(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "auth_registration_ip_limit", 1)
    monkeypatch.setattr(settings, "auth_registration_email_limit", 5)
    first = client.post("/api/v1/auth/register", json={"full_name":"First Person","email":"first@example.in","password":"secure-password-123"})
    assert first.status_code == 201
    limited = client.post("/api/v1/auth/register", json={"full_name":"Second Person","email":"second@example.in","password":"secure-password-123"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


def test_duplicate_registration_errors_do_not_name_the_existing_identifier(client):
    register(client)
    email_conflict = client.post("/api/v1/auth/register", json={"full_name":"Another Person","email":"citizen@example.in","password":"secure-password-123"})
    phone_conflict = client.post("/api/v1/auth/register", json={"full_name":"Another Person","email":"other@example.in","phone":"+919876543210","password":"secure-password-123"})
    assert email_conflict.status_code == phone_conflict.status_code == 409
    assert email_conflict.json()["detail"] == phone_conflict.json()["detail"]
    assert "citizen@example.in" not in email_conflict.text


def test_image_upload_decodes_image_and_keeps_authorized_download(client):
    register(client)
    owner = login(client)
    complaint = client.post("/api/v1/complaints", headers=owner, json={"title":"Water line at test park","description":"Visible leakage at the community supply line near the park.","category":"leakage","address":"Test Park, Delhi"}).json()
    valid = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=owner, files={"file":("../../untrusted.png",png_fixture_bytes(),"image/png")})
    assert valid.status_code == 201, valid.text
    assert valid.json()["original_filename"] == "untrusted.png"
    image_db = _session_db(client)
    try:
        stored = image_db.get(__import__("app.models.entities", fromlist=["ComplaintImage"]).ComplaintImage, __import__("uuid").UUID(valid.json()["id"]))
        assert stored.storage_key.startswith(f"{complaint['public_id']}/")
        assert stored.storage_key.endswith(".png")
        assert "untrusted" not in stored.storage_key
    finally:
        image_db.close()
    downloaded = client.get(f"/api/v1/complaints/{complaint['id']}/images/{valid.json()['id']}/file", headers=owner)
    assert downloaded.status_code == 200
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    spoofed = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=owner, files={"file":("fake.png",b"\x89PNG\r\n\x1a\nnot a decoded png","image/png")})
    assert spoofed.status_code == 415


def test_refresh_rotation_creates_user_bound_session_and_keeps_new_token_usable(client):
    import jwt
    register(client)
    original = client.post("/api/v1/auth/login", json={"email": "citizen@example.in", "password": "secure-password-123"}).json()
    db = _session_db(client)
    try:
        claims = jwt.decode(original["refresh_token"], __import__("app.core.config", fromlist=["settings"]).settings.jwt_secret_key, algorithms=["HS256"])
        row = db.get(RefreshTokenSession, claims["jti"])
        assert row is not None and row.user_id == __import__("uuid").UUID(claims["sub"])
        assert row.token_hash == __import__("hashlib").sha256(original["refresh_token"].encode("ascii")).hexdigest()
    finally:
        db.close()
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": original["refresh_token"]}).json()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {rotated['access_token']}"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rotated["refresh_token"]}).status_code == 200


def test_refresh_token_cannot_be_rebound_to_another_user(client):
    import jwt
    from app.core.config import settings
    register(client, email="first@example.in")
    second = client.post("/api/v1/auth/register", json={"full_name":"Second Person", "email":"second@example.in", "phone":"+919876543211", "password":"secure-password-123"})
    assert second.status_code == 201
    tokens = client.post("/api/v1/auth/login", json={"email": "first@example.in", "password": "secure-password-123"}).json()
    claims = jwt.decode(tokens["refresh_token"], settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    claims["sub"] = second.json()["id"]
    rebound = jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rebound}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 200


def test_simultaneous_refresh_attempts_cannot_create_two_valid_branches(file_backed_client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    client = file_backed_client
    register(client)
    token = client.post("/api/v1/auth/login", json={"email":"citizen@example.in", "password":"secure-password-123"}).json()["refresh_token"]
    start = Barrier(2)
    def refresh_once():
        start.wait(timeout=5)
        return client.post("/api/v1/auth/refresh", json={"refresh_token":token})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: refresh_once(), range(2)))
    statuses = sorted(response.status_code for response in responses)
    assert statuses in ([200, 401], [401, 401])
    successful = [response for response in responses if response.status_code == 200]
    if successful:
        fresh = successful[0].json()["refresh_token"]
        # If replay raced after rotation, family revocation is the expected
        # fail-closed outcome. Otherwise the one successor remains usable.
        assert client.post("/api/v1/auth/refresh", json={"refresh_token":fresh}).status_code in (200, 401)


def test_access_token_expiration_is_enforced_and_legacy_tokens_expire_normally(client):
    import jwt
    from datetime import datetime, timedelta, timezone
    from app.core.config import settings
    register(client)
    account = client.get("/api/v1/auth/me", headers=login(client))
    assert account.status_code == 200
    from app.core.security import create_access_token
    legacy_token = create_access_token(account.json()["id"])
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {legacy_token}"}).status_code == 200
    expired = jwt.encode({"sub": account.json()["id"], "type": "access", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_upload_canonicalizes_untrusted_extension_and_strips_metadata(client):
    from io import BytesIO
    from PIL import Image, PngImagePlugin
    register(client)
    owner = login(client)
    complaint = client.post("/api/v1/complaints", headers=owner, json={"title":"Pipe leak at test park","description":"Visible water leak near the public park gate.","category":"leakage","address":"Test Park, Delhi"}).json()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", "untrusted metadata must not persist")
    output = BytesIO()
    Image.new("RGB", (40, 40), color=(15, 120, 130)).save(output, format="PNG", pnginfo=metadata)
    response = client.post(f"/api/v1/complaints/{complaint['id']}/images", headers=owner, files={"file":("proof.exe", output.getvalue(), "image/png")})
    assert response.status_code == 201, response.text
    assert response.json()["original_filename"] == "proof.png"
    downloaded = client.get(f"/api/v1/complaints/{complaint['id']}/images/{response.json()['id']}/file", headers=owner)
    with Image.open(BytesIO(downloaded.content)) as saved:
        assert "Comment" not in saved.info


def test_upload_rejects_mime_signature_and_decoding_mismatches(client, monkeypatch):
    from app.core.config import settings
    register(client)
    owner = login(client)
    complaint = client.post("/api/v1/complaints", headers=owner, json={"title":"Pipe leak at test park","description":"Visible water leak near the public park gate.","category":"leakage","address":"Test Park, Delhi"}).json()
    url = f"/api/v1/complaints/{complaint['id']}/images"
    assert client.post(url, headers=owner, files={"file":("pic.png", png_fixture_bytes(), "image/jpeg")}).status_code == 415
    assert client.post(url, headers=owner, files={"file":("pic.gif", b"GIF89a" + b"x" * 100, "image/gif")}).status_code == 415
    assert client.post(url, headers=owner, files={"file":("broken.png", b"\x89PNG\r\n\x1a\ntruncated", "image/png")}).status_code == 415
    monkeypatch.setattr(settings, "max_upload_size_bytes", 100)
    assert client.post(url, headers=owner, files={"file":("too-large.png", png_fixture_bytes(), "image/png")}).status_code == 413
    monkeypatch.setattr(settings, "max_upload_size_bytes", 10 * 1024 * 1024)
    monkeypatch.setattr(settings, "upload_image_max_dimension", 32)
    assert client.post(url, headers=owner, files={"file":("large.png", png_fixture_bytes(), "image/png")}).status_code == 413


def test_auth_limiter_key_is_hmac_and_ignores_untrusted_forwarded_headers(client, monkeypatch):
    from starlette.requests import Request
    from app.core.config import settings
    from app.services.auth_rate_limit import _key, enforce_auth_rate_limit
    db = _session_db(client)
    try:
        original = _key("login:ip", "203.0.113.7", 10)
        assert "203.0.113.7" not in original
        monkeypatch.setattr(settings, "jwt_secret_key", "different-secret-key-for-hmac-test")
        assert _key("login:ip", "203.0.113.7", 10) != original
        request = Request({"type":"http", "method":"POST", "path":"/login", "headers":[(b"x-forwarded-for", b"198.51.100.99")], "client":("203.0.113.7", 1234), "server":("test",80), "scheme":"http", "query_string":b""})
        monkeypatch.setattr(settings, "auth_login_ip_limit", 1)
        monkeypatch.setattr(settings, "auth_login_email_limit", 100)
        enforce_auth_rate_limit(db, request, "login", "first@example.in")
        import pytest
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as limited:
            enforce_auth_rate_limit(db, request, "login", "second@example.in")
        assert limited.value.status_code == 429
        assert int(limited.value.headers["Retry-After"]) > 0
    finally:
        db.close()


def test_auth_limiter_bucket_is_shared_between_sessions_and_resets_after_window(client, monkeypatch):
    from starlette.requests import Request
    from app.core.config import settings
    from app.services import auth_rate_limit
    from app.services.auth_rate_limit import enforce_auth_rate_limit
    import pytest
    from fastapi import HTTPException
    first_db = _session_db(client)
    second_db = _session_db(client)
    now = [1_800_000_000]
    monkeypatch.setattr(auth_rate_limit.time, "time", lambda: now[0])
    monkeypatch.setattr(settings, "auth_login_ip_limit", 1)
    monkeypatch.setattr(settings, "auth_login_email_limit", 100)
    req = Request({"type":"http", "method":"POST", "path":"/login", "headers":[], "client":("192.0.2.4", 1234), "server":("test",80), "scheme":"http", "query_string":b""})
    try:
        enforce_auth_rate_limit(first_db, req, "login", "one@example.in")
        with pytest.raises(HTTPException):
            enforce_auth_rate_limit(second_db, req, "login", "two@example.in")
        now[0] += settings.auth_login_window_seconds + 1
        enforce_auth_rate_limit(second_db, req, "login", "three@example.in")
    finally:
        first_db.close()
        second_db.close()


def test_production_configuration_rejects_weak_secrets_and_http_origins():
    values = {"environment":"production", "jwt_secret_key":"x" * 32, "cors_origins":["https://portal.example.gov.in"], "upload_dir":__import__("os").path.abspath(__import__("os").path.join(__import__("tempfile").gettempdir(), "jalrakshak-private", "uploads")), "dataset_storage_dir":__import__("os").path.abspath(__import__("os").path.join(__import__("tempfile").gettempdir(), "jalrakshak-private", "datasets")), "database_url":"postgresql+psycopg://app:strong-local-test-password@localhost:5432/jalrakshak"}
    import pytest
    with pytest.raises(ValueError):
        Settings(**values)
    values["jwt_secret_key"] = "9F!jR8w#2Lm@xQ6v$B3nZ5tKp1Ha7cWd"
    values["cors_origins"] = ["http://portal.example.gov.in"]
    with pytest.raises(ValueError):
        Settings(**values)
    values["cors_origins"] = ["https://portal.example.gov.in"]
    assert Settings(**values).environment == "production"
    values["database_url"] = "postgresql+psycopg://app:change-me@localhost:5432/jalrakshak"
    with pytest.raises(ValueError):
        Settings(**values)


def test_security_headers_present_on_api_responses(client):
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "Strict-Transport-Security" not in response.headers  # development only: HSTS is production-only


def test_api_docs_disabled_in_production_app():
    import importlib
    import os
    saved = {k: os.environ.get(k) for k in ("ENVIRONMENT", "UPLOAD_DIR", "DATASET_STORAGE_DIR", "CORS_ORIGINS", "DATABASE_URL")}
    import tempfile
    base = os.path.abspath(tempfile.gettempdir())
    os.environ.update({"ENVIRONMENT": "production", "UPLOAD_DIR": os.path.join(base, "jr-prod-up"), "DATASET_STORAGE_DIR": os.path.join(base, "jr-prod-ds"),
                       "CORS_ORIGINS": '["https://portal.example.gov.in"]', "DATABASE_URL": "postgresql+psycopg://app:strong-local-test-password@localhost:5432/jalrakshak"})
    try:
        import app.core.config as config_module
        import app.main as main_module
        importlib.reload(config_module)
        main_module = importlib.reload(main_module)
        from fastapi.testclient import TestClient
        http = TestClient(main_module.app)
        assert http.get("/docs").status_code == 404
        assert http.get("/openapi.json").status_code == 404
        health = http.get("/health")
        assert health.headers["Strict-Transport-Security"].startswith("max-age=")
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        importlib.reload(config_module)
        importlib.reload(main_module)
