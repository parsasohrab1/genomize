"""Security and HIPAA compliance for PHI data."""

import base64
import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from jose import JWTError, jwt
from passlib.context import CryptContext

from barekat_genomics.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ALGORITHM = "HS256"


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode()).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_phi(plaintext: str) -> str:
    """Encryption of protected health information (PHI)."""
    settings = get_settings()
    fernet = Fernet(_derive_fernet_key(settings.encryption_key))
    return fernet.encrypt(plaintext.encode()).decode()


def decrypt_phi(ciphertext: str) -> str:
    """Decryption of PHI data."""
    settings = get_settings()
    fernet = Fernet(_derive_fernet_key(settings.encryption_key))
    return fernet.decrypt(ciphertext.encode()).decode()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token_payload(
    user_id: str,
    role: str,
    email: str,
    organization_id: str | None = None,
) -> dict:
    payload = {"sub": user_id, "role": role, "email": email}
    if organization_id:
        payload["org"] = organization_id
    return payload


def create_access_token(
    user_id: str,
    role: str,
    email: str,
    organization_id: str | None = None,
) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        **create_access_token_payload(user_id, role, email, organization_id),
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM], options={"require_exp": True, "require_sub": True})


class TokenDecodeError(Exception):
    pass


def verify_access_token(token: str) -> dict:
    try:
        return decode_access_token(token)
    except JWTError as exc:
        raise TokenDecodeError("Invalid or expired token") from exc


def anonymize_patient_id(patient_id: str, salt: str) -> str:
    """Generate an anonymous identifier for use in analyses."""
    return hmac.new(salt.encode(), patient_id.encode(), hashlib.sha256).hexdigest()[:16]
