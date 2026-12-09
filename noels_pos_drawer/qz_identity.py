"""One database-specific, private signing identity for Noel's receipt drawer."""
import base64
import errno
import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID


def identity(data_dir, dbname):
    # Hash the database name so its characters cannot affect the path.
    parent = Path(data_dir) / 'spxcorp-qz-noels' / hashlib.sha256(dbname.encode()).hexdigest()
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = parent / 'identity'
    if target.is_dir():
        return target
    stage = Path(tempfile.mkdtemp(dir=parent))
    try:
        now = datetime.now(timezone.utc)
        root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

        def name(common_name):
            return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'Spxcorp Limited'),
                              x509.NameAttribute(NameOID.COMMON_NAME, common_name)])

        issuer = name("Spxcorp - Noel's QZ Drawer Root")
        for ca, pub, subject, filename in (
            (True, root_key.public_key(), issuer, 'root.crt'),
            (False, key.public_key(), name("Noel's Pharmacy Drawer"), 'certificate.pem'),
        ):
            cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                    .public_key(pub).serial_number(x509.random_serial_number())
                    .not_valid_before(now - timedelta(minutes=5))
                    .not_valid_after(now + timedelta(days=1095 if ca else 1094))
                    .add_extension(x509.BasicConstraints(ca=ca, path_length=0 if ca else None), True)
                    .add_extension(x509.KeyUsage(not ca, False, False, False, False, ca, ca, False, False), True)
                    .add_extension(x509.SubjectKeyIdentifier.from_public_key(pub), False)
                    .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root_key.public_key()), False)
                    .sign(root_key, hashes.SHA256()))
            (stage / filename).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        with os.fdopen(os.open(stage / 'signing.pem', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as file:
            file.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
        # A concurrent worker can win. Never overwrite an established identity.
        try:
            stage.rename(target)
        except OSError as exc:
            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST) or not target.is_dir():
                raise
        return target
    finally:
        if stage.exists():
            shutil.rmtree(stage)


# Exact options produced by the shipped QZ 2.2 client. Reject all other print jobs.
OPTIONS = dict(bounds=None, colorType='color', copies=1, density=0, duplex=False,
               fallbackDensity=None, interpolation='bicubic', jobName="Noel's — Open drawer",
               legacy=False, margins=0, orientation=None, paperThickness=None,
               printerTray=None, rasterize=False, rotation=0, scaleContent=True, size=None,
               units='in', forceRaw=False, encoding=None, spool=None)


def valid_queue(name):
    return (isinstance(name, str) and 0 < len(name) <= 128 and name == name.strip()
            and not any(ord(c) < 32 or c in '/\\:' for c in name))


def validated_digest(message, now_ms, configured_printer=''):
    if not isinstance(message, str) or len(message) > 4096:
        raise ValueError('Invalid drawer request')
    msg = json.loads(message)
    if not isinstance(msg, dict):
        raise ValueError('Invalid drawer request')
    timestamp = msg.get('timestamp')
    if type(timestamp) is not int or abs(timestamp - now_ms) > 60000:
        raise ValueError('Check the date and time on the till')
    call = msg.get('call')
    if call == 'printers.find':
        params = {}
    elif call == 'print':
        p = msg.get('params')
        if not isinstance(p, dict) or not isinstance(p.get('printer'), dict):
            raise ValueError('Missing receipt printer')
        printer = p['printer'].get('name')
        if not valid_queue(printer) or printer != configured_printer:
            raise ValueError('Save the receipt printer in Drawer setup for this register first')
        data = p.get('data')
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
            raise ValueError('Expected one drawer pulse')
        pulse = data[0].get('data')
        if pulse not in ('1B700019FA', '1B700119FA'):
            raise ValueError('Invalid drawer pulse')
        params = dict(printer={'name': printer}, options=OPTIONS,
                      data=[dict(type='raw', format='command', flavor='hex', data=pulse)])
    else:
        raise ValueError('Unsupported QZ operation')
    expected = json.dumps(dict(call=call, params=params, timestamp=timestamp), ensure_ascii=False, separators=(',', ':'))
    if expected != message:
        raise ValueError('Unexpected drawer request format')
    return hashlib.sha256(expected.encode()).hexdigest().encode('ascii')


def sign(directory, digest):
    key = serialization.load_pem_private_key((directory / 'signing.pem').read_bytes(), password=None)
    return base64.b64encode(key.sign(digest, padding.PKCS1v15(), hashes.SHA512())).decode('ascii')
