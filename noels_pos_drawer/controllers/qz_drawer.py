import hashlib
import io
import time
import zipfile
from pathlib import Path

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.tools import config

from ..qz_identity import identity, sign, validated_digest, valid_queue


class NoelsDrawer(http.Controller):
    def _check_site(self):
        if request.httprequest.host.split(':')[0].lower() != 'noelpharmacy.com':
            raise AccessError("The signing identity is restricted to Noel's live till.")

    def _register(self, config_id):
        self._check_site()
        user = request.env.user
        if type(config_id) is not int or not user.has_group('point_of_sale.group_pos_user'):
            raise AccessError('Point of Sale access is required.')
        session = request.env['pos.session'].search([
            ('config_id', '=', config_id), ('state', '=', 'opened'),
            ('company_id', 'in', request.env.companies.ids),
        ], limit=1)
        if not session or (session.user_id != user and not user.has_group('point_of_sale.group_pos_manager')):
            raise AccessError('Use the account operating this open register.')

    def _directory(self):
        return identity(config['data_dir'], request.env.cr.dbname)

    @http.route('/noels-qz/certificate', type='jsonrpc', auth='user', methods=['POST'])
    def certificate(self, config_id):
        self._register(config_id)
        return (self._directory() / 'certificate.pem').read_text()

    @http.route('/noels-qz/printer', type='jsonrpc', auth='user', methods=['POST'])
    def save_printer(self, config_id, printer):
        self._register(config_id)
        if not valid_queue(printer):
            raise UserError('Choose a local Windows receipt printer.')
        key = f'noels_qz.printer.{config_id}'
        settings = request.env['ir.config_parameter'].sudo()
        if settings.get_param(key, '') != printer:
            if not request.env.user.has_group('point_of_sale.group_pos_manager'):
                raise AccessError('A POS manager must approve a new receipt printer for this register.')
            settings.set_param(key, printer)
        return True

    @http.route('/noels-qz/sign', type='jsonrpc', auth='user', methods=['POST'])
    def signature(self, config_id, message):
        self._register(config_id)
        queue = request.env['ir.config_parameter'].sudo().get_param(f'noels_qz.printer.{config_id}', '')
        try:
            digest = validated_digest(message, int(time.time() * 1000), queue)
        except (ValueError, RecursionError) as exc:
            raise UserError(str(exc)) from exc
        return sign(self._directory(), digest)

    @http.route('/noels-qz/windows-setup', type='http', auth='user', methods=['GET'], sitemap=False)
    def windows_setup(self):
        self._check_site()
        if not request.env.user.has_group('base.group_system'):
            raise AccessError('An Odoo administrator must download the till setup.')
        root = (self._directory() / 'root.crt').read_bytes()
        setup = Path(__file__).resolve().parents[1] / 'windows'
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('noels-root.crt', root)
            archive.writestr('Install-Noels-Drawer.cmd', (setup / 'Install-Noels-Drawer.cmd').read_text()
                             .replace('ROOT_FILE_HASH', hashlib.sha256(root).hexdigest()).replace('\n', '\r\n'))
            archive.write(setup / 'README.txt', 'README.txt')
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'application/zip'), ('Cache-Control', 'private, no-store'),
            ('Content-Disposition', 'attachment; filename="Spxcorp-Noels-Drawer-Windows.zip"')])
