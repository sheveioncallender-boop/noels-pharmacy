#!/usr/bin/env python3
"""Offline signing/authorization tests; never uses a live database or printer."""
import base64
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

MODULE = Path(__file__).resolve().parents[1] / 'noels_pos_drawer'
spec = importlib.util.spec_from_file_location('noels_qz_test_identity', MODULE / 'qz_identity.py')
qz = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qz)


def serialized(call='print', printer='Xprinter XP-58', pulse='1B700019FA', now=100000):
    params = {} if call == 'printers.find' else dict(
        printer={'name': printer}, options=copy.deepcopy(qz.OPTIONS),
        data=[dict(type='raw', format='command', flavor='hex', data=pulse)])
    return json.dumps(dict(call=call, params=params, timestamp=now), ensure_ascii=False, separators=(',', ':'))


class SigningTests(unittest.TestCase):
    def test_printer_enumeration_and_both_pins(self):
        for message in [serialized(call='printers.find'), serialized(), serialized(pulse='1B700119FA')]:
            self.assertEqual(qz.validated_digest(message, 100000, 'Xprinter XP-58'), hashlib.sha256(message.encode()).hexdigest().encode())

    def test_only_the_approved_queue(self):
        for printer in ['Xprinter XP-58', 'XP-58IIL', 'Xprinter XP-58 (Copy 1)']:
            qz.validated_digest(serialized(printer=printer), 100000, printer)
        qz.validated_digest(serialized(printer='Till USB Raw'), 100000, 'Till USB Raw')
        for printer in ['Other Printer', 'XP-80', 'XP-58/remote', 'XP-58\\remote', 'XP-58\n']:
            with self.subTest(printer=printer), self.assertRaises(ValueError):
                qz.validated_digest(serialized(printer=printer), 100000, 'Xprinter XP-58')
        with self.assertRaises(ValueError):
            qz.validated_digest(serialized(), 100000, 'Till USB Raw')

    def test_rejects_other_operations_and_print_content(self):
        for call in ['file.read', 'socket.open', 'usb.sendData', 'printers.getDefault']:
            with self.subTest(call=call), self.assertRaises(ValueError):
                qz.validated_digest(serialized(call=call), 100000, 'Xprinter XP-58')
        for pulse in ['1B700019FA0A', '1B40', 'Receipt text']:
            with self.subTest(pulse=pulse), self.assertRaises(ValueError):
                qz.validated_digest(serialized(pulse=pulse), 100000, 'Xprinter XP-58')

    def test_rejects_added_fields_options_and_bad_timestamps(self):
        normal = json.loads(serialized())
        variants = []
        for key, value in [('timestamp', True), ('timestamp', 0), ('timestamp', 200000), ('extra', True)]:
            variant = copy.deepcopy(normal); variant[key] = value; variants.append(variant)
        variant = copy.deepcopy(normal); variant['params']['options']['copies'] = 2; variants.append(variant)
        variant = copy.deepcopy(normal); variant['params']['printer']['host'] = 'remote'; variants.append(variant)
        variant = copy.deepcopy(normal); variant['params']['data'].append(variant['params']['data'][0]); variants.append(variant)
        for value in variants:
            with self.subTest(value=value), self.assertRaises(ValueError):
                qz.validated_digest(json.dumps(value, ensure_ascii=False, separators=(',', ':')), 100000, 'Xprinter XP-58')
        for message in ['[]', '{}', '{', 'x' * 4097, None]:
            with self.subTest(message=str(message)[:20]), self.assertRaises(ValueError):
                qz.validated_digest(message, 100000, 'Xprinter XP-58')

    def test_identity_is_private_stable_and_per_database(self):
        with tempfile.TemporaryDirectory() as folder:
            with ThreadPoolExecutor(max_workers=3) as pool:
                dirs = list(pool.map(lambda _: qz.identity(folder, 'test-only'), range(3)))
            directory = dirs[0]
            self.assertTrue(all(path == directory for path in dirs))
            self.assertEqual((directory / 'signing.pem').stat().st_mode & 0o777, 0o600)
            self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
            root = x509.load_pem_x509_certificate((directory / 'root.crt').read_bytes())
            leaf = x509.load_pem_x509_certificate((directory / 'certificate.pem').read_bytes())
            root.public_key().verify(leaf.signature, leaf.tbs_certificate_bytes, padding.PKCS1v15(), leaf.signature_hash_algorithm)
            self.assertFalse(leaf.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
            digest = qz.validated_digest(serialized(), 100000, 'Xprinter XP-58')
            signature = qz.sign(directory, digest)
            leaf.public_key().verify(base64.b64decode(signature), digest, padding.PKCS1v15(), hashes.SHA512())
            self.assertEqual(qz.sign(qz.identity(folder, 'test-only'), digest), signature)
            other = qz.identity(folder, '../another-test-database')
            self.assertNotEqual(other, directory)
            self.assertNotEqual((other / 'certificate.pem').read_bytes(), (directory / 'certificate.pem').read_bytes())
            self.assertEqual({p.name for p in directory.iterdir()}, {'signing.pem', 'root.crt', 'certificate.pem'})


class ControllerTests(unittest.TestCase):
    def setUp(self):
        # Load the real controller against a small request/env boundary, without
        # importing an Odoo server or touching a real database.
        class AccessError(Exception):
            pass
        self.AccessError = AccessError
        request = types.SimpleNamespace()
        package = types.ModuleType('qz_controller_test'); package.__path__ = [str(MODULE)]
        controllers = types.ModuleType('qz_controller_test.controllers'); controllers.__path__ = [str(MODULE / 'controllers')]
        http = types.ModuleType('odoo.http')
        http.Controller = object
        http.route = lambda *args, **kwargs: lambda method: method
        http.request = request
        odoo = types.ModuleType('odoo'); odoo.http = http
        exceptions = types.ModuleType('odoo.exceptions')
        exceptions.AccessError = AccessError; exceptions.UserError = ValueError
        tools = types.ModuleType('odoo.tools'); tools.config = {}
        modules = {'odoo': odoo, 'odoo.http': http, 'odoo.exceptions': exceptions, 'odoo.tools': tools,
                   'qz_controller_test': package, 'qz_controller_test.controllers': controllers,
                   'qz_controller_test.qz_identity': qz}
        with patch.dict(sys.modules, modules):
            spec = importlib.util.spec_from_file_location('qz_controller_test.controllers.qz_drawer', MODULE / 'controllers/qz_drawer.py')
            self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)
        self.request = request
        request.httprequest = types.SimpleNamespace(host='noelpharmacy.com')
        request.env = MagicMock()
        self.groups = {'point_of_sale.group_pos_user'}
        request.env.user.has_group.side_effect = lambda group: group in self.groups
        request.env.companies.ids = [1]
        self.session = types.SimpleNamespace(user_id=request.env.user)
        request.env.__getitem__.return_value.search.return_value = self.session
        self.controller = self.module.NoelsDrawer()

    def test_signing_requires_authorized_open_register_and_company(self):
        self.controller._register(1)
        search = self.request.env.__getitem__.return_value.search
        self.assertIn(('state', '=', 'opened'), search.call_args.args[0])
        self.assertIn(('company_id', 'in', [1]), search.call_args.args[0])
        for invalid in [True, '1', None]:
            with self.subTest(invalid=invalid), self.assertRaises(self.AccessError):
                self.controller._register(invalid)
        search.return_value = False
        with self.assertRaises(self.AccessError): self.controller._register(1)
        search.return_value = self.session
        self.session.user_id = object()
        with self.assertRaises(self.AccessError): self.controller._register(1)
        self.groups.add('point_of_sale.group_pos_manager')
        self.controller._register(1)
        self.groups.clear()
        with self.assertRaises(self.AccessError): self.controller._register(1)

    def test_printer_approval_by_register(self):
        settings = self.request.env.__getitem__.return_value.sudo.return_value
        settings.get_param.return_value = ''
        with self.assertRaises(self.AccessError): self.controller.save_printer(7, 'Receipt')
        settings.set_param.assert_not_called()
        self.groups.add('point_of_sale.group_pos_manager')
        with self.assertRaises(ValueError): self.controller.save_printer(7, 'host:9100')
        self.controller.save_printer(7, 'Receipt')
        settings.set_param.assert_called_once_with('noels_qz.printer.7', 'Receipt')
        self.groups.clear()
        self.groups.add('point_of_sale.group_pos_user')
        settings.get_param.return_value = 'Receipt'
        self.controller.save_printer(7, 'Receipt')
        settings.set_param.assert_called_once()
        with self.assertRaises(ValueError): qz.validated_digest(serialized(), 100000)

    def test_foreign_site_and_non_admin_cannot_download_trust(self):
        with patch.object(self.controller, '_directory') as directory:
            with self.assertRaises(self.AccessError): self.controller.windows_setup()
            self.groups.add('base.group_system')
            self.request.httprequest.host = 'other.spxcorp.site'
            with self.assertRaises(self.AccessError): self.controller.windows_setup()
            with self.assertRaises(self.AccessError): self.controller.certificate(1)
            directory.assert_not_called()

    def test_windows_package_contains_only_public_trust_and_installer(self):
        import io
        import zipfile
        self.groups.add('base.group_system')
        self.request.make_response = lambda data, headers: (data, headers)
        with tempfile.TemporaryDirectory() as folder:
            directory = qz.identity(folder, 'zip-test')
            with patch.object(self.controller, '_directory', return_value=directory):
                data, headers = self.controller.windows_setup()
            self.assertIn(('Cache-Control', 'private, no-store'), headers)
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                self.assertEqual(set(archive.namelist()), {'noels-root.crt', 'Install-Noels-Drawer.cmd', 'README.txt'})
                root = archive.read('noels-root.crt')
                self.assertEqual(root, (directory / 'root.crt').read_bytes())
                command = archive.read('Install-Noels-Drawer.cmd').decode()
                self.assertIn(hashlib.sha256(root).hexdigest(), command)
                self.assertNotIn('ROOT_FILE_HASH', command)
                self.assertNotIn('PRIVATE KEY', data.decode('latin1'))
                self.assertIn('Another QZ trust certificate is installed', command)


if __name__ == '__main__':
    # Invoked by the actual vendored-QZ client integration test, using a temp dir.
    if len(sys.argv) > 1 and sys.argv[1] in ('--certificate', '--sign'):
        directory = qz.identity(sys.argv[2], 'node-test-only')
        if sys.argv[1] == '--certificate':
            print((directory / 'certificate.pem').read_text())
        else:
            digest = qz.validated_digest(sys.stdin.read(), int(time.time() * 1000), 'Xprinter XP-58')
            print(qz.sign(directory, digest))
    else:
        unittest.main()
