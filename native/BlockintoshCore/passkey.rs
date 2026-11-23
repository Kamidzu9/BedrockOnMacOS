//! Native passkey ceremonies for the hosted Microsoft sign-in window.
//!
//! WKWebView only runs WebAuthn for domains an app is associated with (or for
//! apps holding Apple's restricted web-browser entitlement), so Microsoft's
//! passkey page fails inside the sign-in window. `passkey.js` forwards the
//! page's `navigator.credentials.get` call here instead. This side acts as the
//! browser: it accepts requests only from the main frame at
//! https://login.microsoft.com, builds clientDataJSON for that origin, and
//! completes the assertion with a phone (caBLE / hybrid QR code) or a USB
//! security key. Passkeys stored only on this Mac are not reachable this way.
use std::fmt;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use base64::Engine as _;
use futures_util::StreamExt;
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest, Sha256};
use webauthn_authenticator_rs::cable::connect_cable_authenticator;
use webauthn_authenticator_rs::ctap2::CtapAuthenticator;
use webauthn_authenticator_rs::prelude::{RequestChallengeResponse, Url, WebauthnCError};
use webauthn_authenticator_rs::transport::{TokenEvent, Transport};
use webauthn_authenticator_rs::types::{CableRequestType, CableState, EnrollSampleStatus};
use webauthn_authenticator_rs::ui::UiCallback;
use webauthn_authenticator_rs::usb::USBTransport;
use webauthn_authenticator_rs::AuthenticatorBackendHashedClientData;

/// Injected into the main frame; it does nothing outside login.microsoft.com.
pub const SCRIPT: &str = include_str!("passkey.js");

const ORIGIN: &str = "https://login.microsoft.com";
const RP_ID: &str = "login.microsoft.com";
/// How long to wait for a phone or security key to be connected.
const CONNECT_TIMEOUT: Duration = Duration::from_secs(300);
const PIN_TIMEOUT: Duration = Duration::from_secs(300);

pub type Emit = Arc<dyn Fn(String) + Send + Sync>;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Message {
    #[serde(rename = "blockintoshPasskey")]
    version: u8,
    op: String,
    id: String,
    #[serde(rename = "publicKey")]
    public_key: Option<PageRequest>,
    pin: Option<String>,
}

/// The subset of PublicKeyCredentialRequestOptions the page script forwards.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct PageRequest {
    challenge: String,
    timeout: Option<u32>,
    rp_id: Option<String>,
    #[serde(default)]
    allow_credentials: Vec<PageCredential>,
    user_verification: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PageCredential {
    #[serde(rename = "type")]
    kind: String,
    id: String,
    transports: Option<Vec<String>>,
}

struct Active {
    id: String,
    cancelled: AtomicBool,
    cancel: tokio::sync::Notify,
    pin: Mutex<Option<Sender<String>>>,
}

static ACTIVE: Mutex<Option<Arc<Active>>> = Mutex::new(None);

/// Whether an IPC body belongs to the passkey bridge (and not the host bridge).
pub fn is_message(body: &str) -> bool {
    body.starts_with("{\"blockintoshPasskey\":")
}

fn valid_id(id: &str) -> bool {
    (16..=32).contains(&id.len()) && id.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

/// Only the main frame of Microsoft's passkey host may start a ceremony.
pub fn trusted_origin(frame_url: &str) -> bool {
    match Url::parse(frame_url) {
        Ok(url) => url.scheme() == "https" && url.host_str() == Some(RP_ID) && url.port().is_none()
            && url.username().is_empty() && url.password().is_none(),
        Err(_) => false,
    }
}

fn call(method: &str, id: &str, args: &[serde_json::Value]) -> String {
    let mut text = format!("window.__blockintoshPasskey&&window.__blockintoshPasskey.{method}({}", json!(id));
    for arg in args {
        text.push(',');
        text.push_str(&arg.to_string());
    }
    text.push(')');
    text
}

fn reject(emit: &Emit, id: &str, name: &str, message: &str) {
    emit(call("reject", id, &[json!(name), json!(message)]));
}

/// Handles one IPC message from the page. `frame_url` is the URL native
/// WebKit reports for the sending frame, never a value the page supplied.
pub fn handle(frame_url: &str, body: &str, emit: Emit) {
    let Ok(message) = serde_json::from_str::<Message>(body) else { return };
    if message.version != 1 || !valid_id(&message.id) {
        return;
    }
    match message.op.as_str() {
        "get" => start(frame_url, message, emit),
        "pin" => {
            if let (Some(active), Some(pin)) = (current(&message.id), message.pin)
                && let Some(sender) = active.pin.lock().unwrap().as_ref()
            {
                sender.send(pin).ok();
            }
        }
        "cancel" => {
            if let Some(active) = current(&message.id) {
                cancel(&active);
            }
        }
        _ => {}
    }
}

fn current(id: &str) -> Option<Arc<Active>> {
    ACTIVE.lock().unwrap().as_ref().filter(|a| a.id == id).cloned()
}

fn cancel(active: &Active) {
    active.cancelled.store(true, Ordering::SeqCst);
    active.cancel.notify_one();
    active.pin.lock().unwrap().take();
}

/// Cancels any request when its window or session goes away.
pub fn cancel_all() {
    if let Some(active) = ACTIVE.lock().unwrap().take() {
        cancel(&active);
    }
}

fn request_options(page: PageRequest) -> Result<RequestChallengeResponse, &'static str> {
    let rp_id = page.rp_id.unwrap_or_else(|| RP_ID.to_string());
    if rp_id != RP_ID {
        return Err("This passkey request is for a different site.");
    }
    let allow: Vec<_> = page.allow_credentials.into_iter()
        .filter(|c| c.kind == "public-key")
        .map(|c| json!({"type": "public-key", "id": c.id, "transports": c.transports}))
        .collect();
    let value = json!({
        "publicKey": {
            "challenge": page.challenge,
            "timeout": page.timeout,
            "rpId": rp_id,
            "allowCredentials": allow,
            "userVerification": page.user_verification.unwrap_or_else(|| "preferred".to_string()),
        },
        "mediation": null,
    });
    serde_json::from_value(value).map_err(|_| "The passkey request could not be read.")
}

fn start(frame_url: &str, message: Message, emit: Emit) {
    let id = message.id;
    if !trusted_origin(frame_url) {
        return reject(&emit, &id, "SecurityError", "Passkeys are only available on Microsoft's sign-in page.");
    }
    let options = match message.public_key.ok_or("The passkey request is incomplete.").and_then(request_options) {
        Ok(options) => options,
        Err(text) => return reject(&emit, &id, "NotAllowedError", text),
    };
    let (sender, receiver) = mpsc::channel();
    let active = Arc::new(Active { id: id.clone(), cancelled: AtomicBool::new(false),
                                   cancel: tokio::sync::Notify::new(), pin: Mutex::new(Some(sender)) });
    {
        let mut slot = ACTIVE.lock().unwrap();
        if slot.is_some() {
            return reject(&emit, &id, "NotAllowedError", "Another passkey request is already open.");
        }
        *slot = Some(active.clone());
    }
    std::thread::spawn(move || {
        let ui = Ui { id: id.clone(), emit: emit.clone(), active: active.clone(), pin: Mutex::new(receiver) };
        let outcome = ceremony(&ui, options);
        {
            let mut slot = ACTIVE.lock().unwrap();
            if slot.as_ref().is_some_and(|a| Arc::ptr_eq(a, &active)) {
                *slot = None;
            }
        }
        if active.cancelled.load(Ordering::SeqCst) {
            return; // The page has already rejected its promise.
        }
        match outcome {
            Ok(credential) => match serde_json::to_value(&credential) {
                Ok(value) => emit(call("resolve", &id, &[value])),
                Err(_) => reject(&emit, &id, "NotAllowedError", "The passkey response could not be prepared."),
            },
            Err(Failure::Security) => reject(&emit, &id, "SecurityError", "The passkey request was refused for this site."),
            Err(Failure::Cancelled) => reject(&emit, &id, "NotAllowedError", "The passkey request was cancelled."),
            Err(Failure::TimedOut) => reject(&emit, &id, "NotAllowedError", "No phone or security key was connected in time."),
            Err(Failure::Other) => reject(&emit, &id, "NotAllowedError", "The passkey sign-in did not complete."),
        }
    });
}

enum Failure {
    Security,
    Cancelled,
    TimedOut,
    Other,
}

type Backend<'a> = Box<dyn AuthenticatorBackendHashedClientData + 'a>;

/// clientDataJSON exactly as a browser serializes it for this origin.
///
/// The crate's own serializer writes the origin as a URL with a trailing
/// slash and adds `"tokenBinding":null`. The relying party hashes the bytes
/// it receives and compares the origin string, so those differences make
/// Microsoft reject an otherwise valid assertion.
fn client_data_json(challenge: &[u8]) -> String {
    let challenge = base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(challenge);
    format!(r#"{{"type":"webauthn.get","challenge":"{challenge}","origin":"{ORIGIN}","crossOrigin":false}}"#)
}

/// Waits for the first USB FIDO2 key; never resolves when USB is unavailable.
async fn usb_key(ui: &Ui) -> Backend<'_> {
    if let Ok(transport) = USBTransport::new().await
        && let Ok(mut tokens) = transport.watch().await
    {
        while let Some(event) = tokens.next().await {
            if let TokenEvent::Added(token) = event
                && let Some(authenticator) = CtapAuthenticator::new(token, ui).await
            {
                return Box::new(authenticator);
            }
        }
    }
    std::future::pending().await
}

fn ceremony(ui: &Ui, options: RequestChallengeResponse) -> Result<webauthn_authenticator_rs::prelude::PublicKeyCredential, Failure> {
    let runtime = tokio::runtime::Builder::new_multi_thread().worker_threads(2).enable_all().build()
        .map_err(|_| Failure::Other)?;
    runtime.block_on(async {
        let mut phone = Box::pin(connect_cable_authenticator(CableRequestType::GetAssertion, ui));
        let mut key = Box::pin(usb_key(ui));
        let mut phone_available = true;
        let deadline = tokio::time::sleep(CONNECT_TIMEOUT);
        tokio::pin!(deadline);
        let mut authenticator: Backend<'_> = loop {
            tokio::select! {
                result = &mut phone, if phone_available => match result {
                    Ok(authenticator) => break Box::new(authenticator),
                    Err(error) => {
                        phone_available = false;
                        let text = if matches!(error, WebauthnCError::PermissionDenied) {
                            "To use your phone, turn on Bluetooth and allow Blockintosh in System Settings → Privacy & Security → Bluetooth, then try again. A security key still works."
                        } else {
                            "Phone sign-in isn't available right now. Check that Bluetooth is on, or insert a security key."
                        };
                        ui.emit(call("noQr", &ui.id, &[json!(text)]));
                    }
                },
                authenticator = &mut key => break authenticator,
                _ = ui.active.cancel.notified() => return Err(Failure::Cancelled),
                _ = &mut deadline => return Err(Failure::TimedOut),
            }
        };
        drop(phone);
        drop(key);
        ui.status("Follow the instructions on your device…", false);
        let options = options.public_key;
        if options.rp_id != RP_ID {
            return Err(Failure::Security);
        }
        let client_data = client_data_json(&options.challenge);
        let hash = Sha256::digest(client_data.as_bytes()).to_vec();
        let timeout = options.timeout.map_or(60_000, |t| t.clamp(1_000, 60_000));
        let mut credential = tokio::task::block_in_place(|| authenticator.perform_auth(hash, options, timeout)).map_err(|error| {
            if ui.active.cancelled.load(Ordering::SeqCst) { Failure::Cancelled }
            else if matches!(error, WebauthnCError::Security) { Failure::Security }
            else { Failure::Other }
        })?;
        credential.response.client_data_json = client_data.into_bytes().into();
        Ok(credential)
    })
}

struct Ui {
    id: String,
    emit: Emit,
    active: Arc<Active>,
    pin: Mutex<Receiver<String>>,
}

impl fmt::Debug for Ui {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Ui").field("id", &self.id).finish_non_exhaustive()
    }
}

impl Ui {
    fn emit(&self, script: String) {
        (self.emit)(script);
    }

    fn status(&self, text: &str, error: bool) {
        self.emit(call("status", &self.id, &[json!(text), json!(error)]));
    }
}

fn qr_svg(url: &str) -> Option<String> {
    let code = qrcode::QrCode::new(url.as_bytes()).ok()?;
    let svg = code.render::<qrcode::render::svg::Color>().min_dimensions(220, 220).quiet_zone(true).build();
    // Keep only the <svg> element; the page inserts it with innerHTML.
    svg.find("<svg").map(|start| svg[start..].to_string())
}

impl UiCallback for Ui {
    fn request_pin(&self) -> Option<String> {
        self.emit(call("pin", &self.id, &[json!("Enter your security key PIN.")]));
        let started = Instant::now();
        let receiver = self.pin.lock().unwrap();
        while started.elapsed() < PIN_TIMEOUT && !self.active.cancelled.load(Ordering::SeqCst) {
            match receiver.recv_timeout(Duration::from_millis(250)) {
                Ok(pin) => return Some(pin),
                Err(RecvTimeoutError::Timeout) => continue,
                Err(RecvTimeoutError::Disconnected) => return None,
            }
        }
        None
    }

    fn request_touch(&self) {
        self.status("Touch your security key.", false);
    }

    fn processing(&self) {
        self.status("Checking…", false);
    }

    fn fingerprint_enrollment_feedback(&self, _remaining: u32, _feedback: Option<EnrollSampleStatus>) {}

    fn cable_qr_code(&self, _request_type: CableRequestType, url: String) {
        match qr_svg(&url) {
            Some(svg) => self.emit(call("qr", &self.id, &[json!(svg)])),
            None => self.emit(call("noQr", &self.id, &[json!("The phone QR code could not be shown. Insert a security key instead.")])),
        }
    }

    fn dismiss_qr_code(&self) {
        self.emit(call("qr", &self.id, &[json!("<p>Phone found. Continue on your phone.</p>")]));
    }

    fn cable_status_update(&self, state: CableState) {
        let text = match state {
            CableState::ConnectingToTunnelServer => "Connecting to your phone…",
            CableState::Handshaking => "Securing the connection…",
            CableState::WaitingForAuthenticatorResponse => "Confirm the sign-in on your phone.",
            CableState::Processing => "Checking…",
            _ => return,
        };
        self.status(text, false);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_microsofts_main_passkey_origin_is_trusted() {
        assert!(trusted_origin("https://login.microsoft.com/consumers/fido/get?mkt=EN-US"));
        for url in ["http://login.microsoft.com/", "https://login.microsoft.com.evil.example/",
                    "https://evil.example/login.microsoft.com", "https://user@login.microsoft.com/",
                    "https://login.microsoft.com:8443/", "https://login.live.com/", "not a url"] {
            assert!(!trusted_origin(url), "{url}");
        }
    }

    #[test]
    fn request_options_are_bound_to_microsofts_rp_id() {
        let page = |rp: Option<&str>| PageRequest { challenge: "AAEC".into(), timeout: Some(600000),
            rp_id: rp.map(str::to_string), allow_credentials: vec![], user_verification: Some("required".into()) };
        assert!(request_options(page(None)).is_ok());
        assert!(request_options(page(Some("login.microsoft.com"))).is_ok());
        assert!(request_options(page(Some("microsoft.com"))).is_err());
        assert!(request_options(page(Some("evil.example"))).is_err());
    }

    #[test]
    fn messages_are_strict() {
        assert!(is_message(r#"{"blockintoshPasskey":1,"op":"cancel","id":"abcdefghijklmnop"}"#));
        assert!(!is_message(r#"{"type":"invoke","blockintoshPasskey":1}"#));
        assert!(serde_json::from_str::<Message>(r#"{"blockintoshPasskey":1,"op":"get","id":"abcdefghijklmnop","extra":1}"#).is_err());
        assert!(valid_id("abcdefghijklmnop") && !valid_id("short") && !valid_id("abcdefghijklmnop\"<"));
    }

    #[test]
    fn client_data_matches_browser_serialization() {
        let text = client_data_json(&[0xfb, 0xff, 0x01]);
        assert_eq!(text, r#"{"type":"webauthn.get","challenge":"-_8B","origin":"https://login.microsoft.com","crossOrigin":false}"#);
        let value: serde_json::Value = serde_json::from_str(&text).unwrap();
        assert_eq!(value["origin"], "https://login.microsoft.com");
    }

    #[test]
    fn script_calls_escape_their_arguments() {
        let text = call("status", "abcdefghijklmnop", &[json!("a\"); alert(1); //"), json!(false)]);
        assert_eq!(text, r#"window.__blockintoshPasskey&&window.__blockintoshPasskey.status("abcdefghijklmnop","a\"); alert(1); //",false)"#);
    }

    #[test]
    fn bridge_script_is_scoped_to_the_passkey_host() {
        assert!(SCRIPT.contains("location.hostname !== 'login.microsoft.com'"));
        assert!(SCRIPT.contains("isConditionalMediationAvailable"));
    }

    #[test]
    fn qr_code_is_an_inline_svg() {
        let svg = qr_svg("FIDO:/0123456789").unwrap();
        assert!(svg.starts_with("<svg"));
    }

    // Keep the response shape the page script decodes in sync with the crate.
    #[test]
    fn credential_json_has_the_fields_the_page_reads() {
        let value = json!({"id": "AQ", "rawId": "AQ", "type": "public-key", "extensions": {},
            "response": {"authenticatorData": "AQ", "clientDataJSON": "AQ", "signature": "AQ", "userHandle": "AQ"}});
        let credential: webauthn_authenticator_rs::prelude::PublicKeyCredential = serde_json::from_value(value).unwrap();
        let back = serde_json::to_value(&credential).unwrap();
        for key in ["authenticatorData", "clientDataJSON", "signature", "userHandle"] {
            assert!(back["response"][key].is_string(), "{key}: {back}");
        }
        assert!(back["rawId"].is_string() && back["id"].is_string());
    }
}
