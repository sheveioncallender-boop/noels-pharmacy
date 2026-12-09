/** @odoo-module **/

// Only the public certificate and signed request return to this browser.
// The server authorizes and reconstructs each operation before signing it.
export function configureQzSigning(qz, configId, rpc) {
    if (!Number.isSafeInteger(configId) || configId <= 0) {
        throw new Error("Open a Noel's register before setting up the drawer.");
    }
    const pending = new Map();
    qz.security.setCertificatePromise(async () => rpc("/noels-qz/certificate", { config_id: configId }),
        { rejectOnFailure: true });
    qz.security.setSignatureAlgorithm("SHA512");
    // QZ supplies only a digest to its signature callback. Retain the exact
    // message so the server can validate it, rather than signing arbitrary hashes.
    qz.api.setSha256Type(async (message) => {
        const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(message));
        const digest = Array.from(new Uint8Array(bytes), n => n.toString(16).padStart(2, "0")).join("");
        pending.set(digest, message);
        return digest;
    });
    qz.security.setSignaturePromise(async (digest) => {
        const message = pending.get(digest);
        pending.delete(digest);
        if (!message) throw new Error("Missing QZ drawer request.");
        const signature = await rpc("/noels-qz/sign", { config_id: configId, message });
        if (typeof signature !== "string" || !signature) {
            throw new Error("The drawer request could not be signed. Refresh POS and try again.");
        }
        return signature;
    });
}
