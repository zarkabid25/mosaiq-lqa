import base64

from cryptography.fernet import Fernet
from django.conf import settings

fernet = Fernet(settings.ENCRYPTION_KEY.encode())


def encrypt_string(plaintext: str) -> str:
    ciphertext = fernet.encrypt(plaintext.encode("utf-8"))
    return base64.b64encode(ciphertext).decode("utf-8")


def decrypt_string(ciphertext: str) -> str:
    decoded_ciphertext = base64.b64decode(ciphertext.encode("utf-8"))
    plaintext = fernet.decrypt(decoded_ciphertext).decode("utf-8")
    return plaintext
