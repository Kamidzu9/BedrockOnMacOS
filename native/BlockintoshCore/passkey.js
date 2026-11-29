// Blockintosh passkey bridge for the hosted Microsoft sign-in window.
//
// WKWebView refuses WebAuthn for domains an app does not own, so Microsoft's
// passkey page fails inside the sign-in window. On login.microsoft.com only,
// this forwards navigator.credentials.get to the native engine, which performs
// the ceremony with a phone (QR code / hybrid) or a USB security key and builds
// clientDataJSON for the frame origin the native side verified itself.
(() => {
  'use strict';
  if (window.top !== window || location.protocol !== 'https:' || location.hostname !== 'login.microsoft.com') return;
  const credentials = navigator.credentials;
  if (!credentials || !window.ipc) return;
  const post = window.ipc.postMessage.bind(window.ipc);
  const originalGet = credentials.get.bind(credentials);
  const pending = new Map();
  let active = null;

  const toB64 = (source) => {
    const bytes = source instanceof ArrayBuffer ? new Uint8Array(source)
      : new Uint8Array(source.buffer, source.byteOffset, source.byteLength);
    let text = '';
    for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(text).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  };
  const fromB64 = (text) => {
    const binary = atob(text.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((text.length + 3) % 4));
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes.buffer;
  };
  const fail = (name, message) => new DOMException(message || 'The operation either timed out or was not allowed.', name);

  // No passkey autofill: a conditional request would open the QR panel on load.
  if (window.PublicKeyCredential) {
    try {
      Object.defineProperty(PublicKeyCredential, 'isConditionalMediationAvailable', { value: () => Promise.resolve(false) });
      const capabilities = PublicKeyCredential.getClientCapabilities;
      if (typeof capabilities === 'function') {
        Object.defineProperty(PublicKeyCredential, 'getClientCapabilities', { value: () =>
          capabilities.call(PublicKeyCredential).then((value) => Object.assign({}, value,
            { conditionalGet: false, conditionalCreate: false, passkeyPlatformAuthenticator: false,
              userVerifyingPlatformAuthenticator: false, hybridTransport: true })) });
      }
    } catch (_) {}
  }

  // ---- Overlay -----------------------------------------------------------
  const host = document.createElement('div');
  const root = host.attachShadow({ mode: 'closed' });
  root.innerHTML = `
<style>
  :host { all: initial; }
  .scrim { position: fixed; inset: 0; z-index: 2147483647; background: rgba(0,0,0,.45);
    display: flex; align-items: center; justify-content: center; font: 14px/1.45 -apple-system, "Segoe UI", sans-serif; }
  .card { background: #fff; color: #1b1b1b; width: min(400px, calc(100vw - 32px)); max-height: calc(100vh - 32px); overflow: auto;
    border-radius: 10px; padding: 22px 22px 18px; box-shadow: 0 10px 40px rgba(0,0,0,.35); box-sizing: border-box; }
  h1 { font-size: 19px; font-weight: 600; margin: 0 0 6px; }
  p { margin: 6px 0; color: #444; }
  .qr { display: flex; justify-content: center; margin: 14px 0 6px; min-height: 60px; }
  .qr svg { width: 220px; height: 220px; }
  .status { margin-top: 10px; font-weight: 600; color: #0067b8; min-height: 20px; }
  .error { color: #c50f1f; }
  form { display: none; margin-top: 12px; gap: 8px; }
  form.show { display: flex; }
  input { flex: 1; font: inherit; padding: 7px 9px; border: 1px solid #8a8a8a; border-radius: 4px; }
  button { font: inherit; padding: 7px 14px; border-radius: 4px; border: 1px solid #8a8a8a; background: #f3f3f3; cursor: pointer; }
  button.primary { background: #0067b8; color: #fff; border-color: #0067b8; }
  .actions { display: flex; justify-content: flex-end; margin-top: 14px; }
  @media (prefers-color-scheme: dark) {
    .card { background: #2b2b2b; color: #f3f3f3; } p { color: #ccc; } .status { color: #4cc2ff; }
    input { background: #1f1f1f; color: #f3f3f3; } button { background: #3a3a3a; color: #f3f3f3; }
  }
</style>
<div class="scrim" role="dialog" aria-modal="true" aria-labelledby="t">
  <div class="card">
    <h1 id="t">Sign in with a passkey</h1>
    <p id="lead">Scan this code with your phone's camera to use a passkey saved on your iPhone, iPad or Android phone. Keep Bluetooth on for both devices.</p>
    <div class="qr" id="qr"><p>Preparing…</p></div>
    <p id="key">Or insert a security key and touch it.</p>
    <div class="status" id="status" aria-live="polite"></div>
    <form id="pin"><input id="pinValue" type="password" autocomplete="off" placeholder="Security key PIN" aria-label="Security key PIN"><button class="primary" type="submit">OK</button></form>
    <div class="actions"><button id="cancel" type="button">Cancel</button></div>
  </div>
</div>`;
  const $ = (id) => root.getElementById(id);
  const status = (text, error) => { $('status').textContent = text || ''; $('status').className = 'status' + (error ? ' error' : ''); };
  const show = () => { if (!host.isConnected) (document.body || document.documentElement).appendChild(host); };
  const hide = () => { host.remove(); $('pin').classList.remove('show'); $('pinValue').value = ''; };
  $('cancel').addEventListener('click', () => { if (active) settle(active, null, fail('NotAllowedError', 'The passkey request was cancelled.')); });
  $('pin').addEventListener('submit', (event) => {
    event.preventDefault();
    if (!active) return;
    post(JSON.stringify({ blockintoshPasskey: 1, op: 'pin', id: active, pin: $('pinValue').value }));
    $('pinValue').value = ''; $('pin').classList.remove('show'); status('Checking PIN…');
  });

  function settle(id, value, error) {
    const entry = pending.get(id);
    if (!entry) return;
    pending.delete(id);
    if (entry.signal && entry.onAbort) entry.signal.removeEventListener('abort', entry.onAbort);
    if (active === id) { active = null; hide(); }
    if (error) { post(JSON.stringify({ blockintoshPasskey: 1, op: 'cancel', id })); entry.reject(error); }
    else entry.resolve(value);
  }

  function credential(json) {
    const response = {
      clientDataJSON: fromB64(json.response.clientDataJSON),
      authenticatorData: fromB64(json.response.authenticatorData),
      signature: fromB64(json.response.signature),
      userHandle: json.response.userHandle ? fromB64(json.response.userHandle) : null,
    };
    if (window.AuthenticatorAssertionResponse) Object.setPrototypeOf(response, AuthenticatorAssertionResponse.prototype);
    const result = {
      id: json.id, rawId: fromB64(json.rawId), type: 'public-key', authenticatorAttachment: 'cross-platform', response,
      getClientExtensionResults: () => ({}),
      toJSON: () => ({ id: json.id, rawId: json.rawId, type: 'public-key', authenticatorAttachment: 'cross-platform',
        response: json.response, clientExtensionResults: {} }),
    };
    if (window.PublicKeyCredential) Object.setPrototypeOf(result, PublicKeyCredential.prototype);
    for (const name of Object.keys(response)) Object.defineProperty(response, name, { value: response[name], enumerable: true });
    return result;
  }

  // Native calls these through evaluate_script on this main frame only.
  Object.defineProperty(window, '__blockintoshPasskey', { value: Object.freeze({
    resolve: (id, json) => settle(id, credential(json)),
    reject: (id, name, message) => settle(id, null, fail(name === 'AbortError' || name === 'SecurityError' ? name : 'NotAllowedError', message)),
    qr: (id, svg) => { if (active === id) { $('qr').innerHTML = svg; } },
    noQr: (id, message) => { if (active === id) { $('qr').innerHTML = ''; $('lead').textContent = message; } },
    status: (id, text, error) => { if (active === id) status(text, error); },
    pin: (id, text) => { if (active === id) { status(text || 'Enter your security key PIN.'); $('pin').classList.add('show'); $('pinValue').focus(); } },
  }) });

  credentials.get = function get(options) {
    const publicKey = options && options.publicKey;
    if (!publicKey) return originalGet(options);
    if (options.mediation === 'conditional') return Promise.reject(fail('NotSupportedError', 'Passkey autofill is not available.'));
    if (active) return Promise.reject(fail('NotAllowedError', 'Another passkey request is already open.'));
    let request;
    try {
      request = {
        challenge: toB64(publicKey.challenge),
        timeout: typeof publicKey.timeout === 'number' ? publicKey.timeout : undefined,
        rpId: typeof publicKey.rpId === 'string' ? publicKey.rpId : undefined,
        allowCredentials: (publicKey.allowCredentials || []).map((item) => ({ type: 'public-key', id: toB64(item.id),
          transports: Array.isArray(item.transports) ? item.transports.filter((t) => typeof t === 'string') : undefined })),
        userVerification: typeof publicKey.userVerification === 'string' ? publicKey.userVerification : 'preferred',
      };
    } catch (_) {
      return Promise.reject(new TypeError('Invalid passkey request.'));
    }
    const signal = options.signal;
    if (signal && signal.aborted) return Promise.reject(fail('AbortError', 'The passkey request was aborted.'));
    const bytes = new Uint8Array(16); crypto.getRandomValues(bytes);
    const id = toB64(bytes);
    return new Promise((resolve, reject) => {
      const entry = { resolve, reject, signal };
      if (signal) { entry.onAbort = () => settle(id, null, fail('AbortError', 'The passkey request was aborted.')); signal.addEventListener('abort', entry.onAbort); }
      pending.set(id, entry);
      active = id;
      $('qr').innerHTML = '<p>Preparing…</p>';
      $('lead').textContent = "Scan this code with your phone's camera to use a passkey saved on your iPhone, iPad or Android phone. Keep Bluetooth on for both devices.";
      status('');
      show();
      post(JSON.stringify({ blockintoshPasskey: 1, op: 'get', id, publicKey: request }));
    });
  };
})();
