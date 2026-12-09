import { readFile, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';
import { createHash, verify } from 'node:crypto';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';

const root = new URL('../', import.meta.url);
const vendor = await readFile(new URL('noels_pos_drawer/static/lib/qz-tray/qz-tray.js', root), 'utf8');
const signing = await readFile(new URL('noels_pos_drawer/static/src/pos/qz_signing.js', root), 'utf8');
const adapter = await readFile(new URL('noels_pos_drawer/static/src/pos/drawer_bridge.js', root), 'utf8');
const { configureQzSigning } = await import(`data:text/javascript;base64,${Buffer.from(signing).toString('base64')}`);
const { DrawerBridge } = await import(`data:text/javascript;base64,${Buffer.from(adapter).toString('base64')}`);
const python = fileURLToPath(new URL('scripts/test_qz_signing.py', root));

function client() {
    const wire = [];
    class FakeSocket {
        static OPEN = 1; static CLOSED = 3; static CONNECTING = 0; static CLOSING = 2;
        constructor(url) {
            assert.match(url, /^wss:\/\/(localhost|localhost\.qz\.io):/);
            this.readyState = 1;
            queueMicrotask(() => this.onopen({}));
        }
        send(raw) {
            if (raw === 'ping') return;
            const message = JSON.parse(raw); wire.push(message);
            const result = message.call === 'getVersion' ? '2.2.5' :
                message.call === 'printers.find' ? ['Xprinter XP-58'] : null;
            queueMicrotask(() => this.onmessage({ data: JSON.stringify({ uid: message.uid, result }) }));
        }
        close() { this.readyState = 3; queueMicrotask(() => this.onclose({})); }
    }
    const sandbox = { window: {}, WebSocket: FakeSocket, location: { protocol: 'https:' },
        console: { log() {}, warn() {}, error() {}, info() {} }, setTimeout, clearTimeout,
        setInterval: (fn, ms) => { const timer = setInterval(fn, ms); timer.unref(); return timer; }, clearInterval };
    vm.runInNewContext(vendor, sandbox);
    return { qz: sandbox.window.qz, wire };
}

test('vendored QZ client signs enumeration and both drawer pins with a verifiable server signature', async () => {
    const directory = await mkdtemp(join(tmpdir(), 'noels-qz-test-'));
    const { qz, wire } = client();
    const cert = execFileSync('python', [python, '--certificate', directory], { encoding: 'utf8' });
    const requests = [];
    try {
        configureQzSigning(qz, 1, async (url, params) => {
            assert.equal(params.config_id, 1);
            if (url === '/noels-qz/certificate') return cert;
            assert.equal(url, '/noels-qz/sign');
            requests.push(params.message);
            return execFileSync('python', [python, '--sign', directory], {
                input: params.message, encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'],
            }).trim();
        });
        const bridge = new DrawerBridge(qz);
        assert.deepEqual(Array.from(await bridge.printers()), ['Xprinter XP-58']);
        await bridge.open({ printer: 'Xprinter XP-58', pin: 0 });
        await bridge.open({ printer: 'Xprinter XP-58', pin: 1 });
        assert.equal(requests.length, 3);
        assert.equal(wire.find(message => 'certificate' in message).certificate, cert);
        const signed = wire.filter(message => message.signature);
        assert.equal(signed.length, 3);
        for (const message of signed) {
            const raw = JSON.stringify({ call: message.call, params: message.params, timestamp: message.timestamp });
            const digest = createHash('sha256').update(raw).digest('hex');
            assert.equal(message.signAlgorithm, 'SHA512');
            assert.ok(verify('SHA512', Buffer.from(digest), cert, Buffer.from(message.signature, 'base64')));
        }
        const before = wire.length;
        await assert.rejects(bridge.open({ printer: 'Other Printer', pin: 0 }), /Failed to sign/);
        assert.equal(wire.length, before, 'unauthorized print never reaches QZ transport');
    } finally {
        if (qz.websocket.isActive()) await qz.websocket.disconnect();
        await rm(directory, { recursive: true, force: true });
    }
});

test('certificate failure does not connect anonymously', async () => {
    const { qz, wire } = client();
    configureQzSigning(qz, 1, async () => { throw Error('Session closed'); });
    await assert.rejects(new DrawerBridge(qz).printers(), /Session closed/);
    assert.equal(wire.length, 0);
});

test('empty signing response never sends an unsigned drawer command', async () => {
    const { qz, wire } = client();
    configureQzSigning(qz, 1, async url => url.endsWith('/certificate') ? 'test-public-certificate' : '');
    try {
        await assert.rejects(new DrawerBridge(qz).open({ printer: 'Xprinter XP-58', pin: 0 }), /Failed to sign/);
        assert.equal(wire.filter(message => message.call === 'print').length, 0);
    } finally {
        if (qz.websocket.isActive()) await qz.websocket.disconnect();
    }
});
