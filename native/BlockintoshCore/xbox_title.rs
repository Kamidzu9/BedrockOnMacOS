//! Windows-title Xbox tokens for Minecraft for Windows, minted as Windows does it.
//!
//! The running game is the Windows GDK title (MicrosoftGame.Config: MSAAppId
//! 0000000040159362, TitleId 35760C07 = 896928775), and its events carry that
//! title's SCID. This asks the Live token broker for the Store device's ticket
//! and a silent user ticket for that app (Xodus `auth::do_sisu`, the WAM-style
//! route), authorizes with SISU as a Win32 device, then mints one XSTS token
//! per relying party the game needs.
//!
//! Another Microsoft game the launcher runs (Minecraft Dungeons II's Xbox PC build) names its own app and title in
//! BLOCKINTOSH_XBOX_TITLE=<MSA app ID>:<decimal title ID>, so its tokens vouch for that game; Minecraft's services
//! refuse a session minted for another title.
//!
//! Output is one JSON object on stdout for the Blockintosh broker only: it
//! holds tokens and the device proof key Microsoft bound them to, so the game's
//! runtime can sign its own requests with the same key. The broker reads it over
//! a pipe and never logs it; failures print only a reason, never a response.

use std::process::ExitCode;

use base64::Engine;
use xodus::tokens::TokenManager;

pub const CLIENT_ID: &str = "0000000040159362";
pub const TITLE_ID: i64 = 896928775;

/// The app and title to sign in as: BLOCKINTOSH_XBOX_TITLE when it is well formed, else Minecraft for Windows.
fn title() -> Result<(String, i64), &'static str> {
    let Ok(value) = std::env::var("BLOCKINTOSH_XBOX_TITLE") else {
        return Ok((CLIENT_ID.to_owned(), TITLE_ID));
    };
    let (client, title) = value.split_once(':').ok_or("BLOCKINTOSH_XBOX_TITLE is not <app ID>:<title ID>")?;
    if client.len() != 16 || !client.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err("BLOCKINTOSH_XBOX_TITLE names an invalid app ID");
    }
    let title = title.parse::<i64>().ok().filter(|t| *t > 0 && *t <= u32::MAX as i64)
        .ok_or("BLOCKINTOSH_XBOX_TITLE names an invalid title ID")?;
    Ok((client.to_ascii_uppercase(), title))
}

fn token(value: &impl serde::Serialize) -> serde_json::Value {
    serde_json::to_value(value).unwrap_or(serde_json::Value::Null)
}

pub async fn run(client: &reqwest::Client, tokens: &TokenManager, relying_parties: Vec<String>) -> ExitCode {
    if relying_parties.is_empty() || relying_parties.len() > 16 {
        eprintln!("name between 1 and 16 relying parties");
        return ExitCode::FAILURE;
    }
    let (client_id, title_id) = match title() {
        Ok(value) => value,
        Err(reason) => {
            eprintln!("{reason}");
            return ExitCode::FAILURE;
        }
    };
    // do_sisu panics on a refused SISU call; contain it so only a reason leaves the engine.
    let attempt = tokio::spawn({
        let client = client.clone();
        let tokens = tokens.clone();
        let client_id = client_id.clone();
        async move {
            xodus::auth::do_sisu(&client, &tokens, &client_id, title_id)
                .await
                .map_err(|error| error.to_string().chars().take(160).collect::<String>())
        }
    })
    .await;
    let (mut auth, sisu, device) = match attempt {
        Ok(Ok(value)) => value,
        Ok(Err(reason)) => {
            eprintln!("Windows-title sign-in failed: {reason}");
            return ExitCode::FAILURE;
        }
        Err(_) => {
            eprintln!("Windows-title sign-in was refused by Xbox Live (SISU)");
            return ExitCode::FAILURE;
        }
    };
    let mut xsts = serde_json::Map::new();
    for relying_party in &relying_parties {
        match auth
            .get_xsts_token(Some(&device), Some(&sisu.title_token), Some(&sisu.user_token), relying_party)
            .await
        {
            Ok(value) => {
                xsts.insert(relying_party.clone(), token(&value));
            }
            Err(_) => {
                // A relying party this title is not allowed is reported, not fatal.
                xsts.insert(relying_party.clone(), serde_json::Value::Null);
            }
        }
    }
    let signer = auth.request_signer();
    let key = signer.keypair;
    let engine = base64::engine::general_purpose::STANDARD;
    println!(
        "{}",
        serde_json::json!({
            "protocol": 1,
            "clientId": client_id,
            "titleId": title_id,
            "deviceType": "Win32",
            // The id the device token was issued for, as WineGDK stores it: "{UUID}".
            "deviceId": format!("{{{}}}", auth.device_id()).to_uppercase(),
            "secretProofKey": {
                "curve": "P-256",
                "d": engine.encode(key.to_bytes()),
                "publicSec1": engine.encode(key.public_key().to_sec1_bytes()),
            },
            "secretDeviceToken": token(&device),
            "secretTitleToken": token(&sisu.title_token),
            "secretUserToken": token(&sisu.user_token),
            "secretAuthorizationToken": token(&sisu.authorization_token),
            "secretXsts": xsts,
        })
    );
    ExitCode::SUCCESS
}
