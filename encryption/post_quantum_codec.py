import os
from collections.abc import Iterable

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.mlkem import MLKEM768PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from temporalio.api.common.v1 import Payload
from temporalio.converter import PayloadCodec

# 64-byte ML-KEM-768 seed. Like the key in codec.py, this is for the sample only.
# Load real keys from a KMS or secret manager.
default_seed = b"test-seed-test-seed-test-seed-test-seed-test-seed-test-seed-1234"
default_key_id = "test-mlkem-key-id"


def _aes_key(shared_secret: bytes) -> AESGCM:
    key = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"temporal-sample-aes"
    ).derive(shared_secret)
    return AESGCM(key)


class PostQuantumEncryptionCodec(PayloadCodec):
    """Encrypt payloads with AES-256-GCM under a key from ML-KEM-768.

    AES-256 is already considered quantum-resistant. ML-KEM (NIST FIPS 203)
    replaces RSA or elliptic-curve key wrapping, which a quantum computer could
    break.
    """

    def __init__(
        self, key_id: str = default_key_id, seed: bytes = default_seed
    ) -> None:
        self._key_id = key_id
        self._private_key = MLKEM768PrivateKey.from_seed_bytes(seed)
        # One encapsulation gives this codec its AES key. The KEM ciphertext
        # travels with each payload so any holder of the private key (worker,
        # codec server) can recover the AES key.
        shared_secret, self._kem_ciphertext = (
            self._private_key.public_key().encapsulate()
        )
        self._encryptor = _aes_key(shared_secret)
        self._decryptors = {self._kem_ciphertext: self._encryptor}

    async def encode(self, payloads: Iterable[Payload]) -> list[Payload]:
        encoded = []
        for payload in payloads:
            # Store a fresh public 12-byte nonce before the ciphertext and tag.
            # The KEM ciphertext is authenticated as associated data.
            nonce = os.urandom(12)
            encoded.append(
                Payload(
                    metadata={
                        "encoding": b"binary/encrypted",
                        "encryption-key-id": self._key_id.encode(),
                        "encryption-kem-ciphertext": self._kem_ciphertext,
                    },
                    data=nonce
                    + self._encryptor.encrypt(
                        nonce, payload.SerializeToString(), self._kem_ciphertext
                    ),
                )
            )
        return encoded

    async def decode(self, payloads: Iterable[Payload]) -> list[Payload]:
        decoded = []
        for payload in payloads:
            # Ignore ones w/out our expected encoding
            if payload.metadata.get("encoding") != b"binary/encrypted":
                decoded.append(payload)
                continue
            key_id = payload.metadata.get("encryption-key-id", b"").decode()
            if key_id != self._key_id:
                raise ValueError(
                    f"Unrecognized key ID {key_id}. Current key ID is {self._key_id}."
                )
            kem_ciphertext = payload.metadata["encryption-kem-ciphertext"]
            if kem_ciphertext not in self._decryptors:
                self._decryptors[kem_ciphertext] = _aes_key(
                    self._private_key.decapsulate(kem_ciphertext)
                )
            decrypted = self._decryptors[kem_ciphertext].decrypt(
                payload.data[:12], payload.data[12:], kem_ciphertext
            )
            decoded.append(Payload.FromString(decrypted))
        return decoded
