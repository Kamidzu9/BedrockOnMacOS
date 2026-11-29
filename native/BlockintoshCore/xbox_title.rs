//! Windows-title Xbox tokens for Minecraft for Windows, minted as Windows does it.
//!
//! The running game is the Windows GDK title (MicrosoftGame.Config: MSAAppId
//! 0000000040159362, TitleId 35760C07 = 896928775), and its events carry that
//! title's SCID. This asks the Live token broker for the Store device's ticket
//! and a silent user ticket for that app (Xodus `auth::do_sisu`, the WAM-style
//! route), authorizes with SISU as a Win32 device, then mints one XSTS token
//! per relying party the game needs.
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

fn token(value: &impl serde::Serialize) -> serde_json::Value {
    serde_json::to_value(value).unwrap_or(serde_json::Value::Null)
}

pub async fn run(client: &reqwest::Client, tokens: &TokenManager, relying_parties: Vec<String>) -> ExitCode {
    if relying_parties.is_empty() || relying_parties.len() > 16 {
        eprintln!("name between 1 and 16 relying parties");
        return ExitCode::FAILURE;
    }
    // do_sisu panics on a refused SISU call; contain it so only a reason leaves the engine.
    let attempt = tokio::spawn({
        let client = client.clone();
        let tokens = tokens.clone();
        async move {
            xodus::auth::do_sisu(&client, &tokens, CLIENT_ID, TITLE_ID)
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
            "clientId": CLIENT_ID,
            "titleId": TITLE_ID,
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
