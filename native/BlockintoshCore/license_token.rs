//! Microsoft Store licence tokens for a running game (XStoreQueryLicenseTokenAsync).
//!
//! A GDK game asks the Store for a signed token that lists which of its products the signed-in account is entitled
//! to, tied to a string of its own (Minecraft Dungeons II passes its Minecraft services user ID), and hands it to its
//! services. WineGDK has no Store; it asks the launcher (patches/gdk/0013), and the launcher runs this with the
//! profile's Store sign-in: the same Microsoft device and user tickets a content licence uses, then
//! licensing.mp.microsoft.com/v8.0/licenseToken. Microsoft decides what the token lists.
//!
//! Output is one JSON object on stdout for the Blockintosh broker only ({"licenseToken": ...}); it is a credential.
//! Failures print only a reason, never a response.

use std::process::ExitCode;

use xodus::models::live::ExchangeUserTokenOutcome;
use xodus::models::secrets::Token;
use xodus::models::soap;
use xodus::tokens::TokenManager;

fn valid_product(id: &str) -> bool {
    id.len() == 12 && id.chars().all(|c| c.is_ascii_alphanumeric())
}

async fn token(
    client: &reqwest::Client,
    tokens: &TokenManager,
    parent: String,
    products: Vec<String>,
    custom: String,
) -> Result<String, String> {
    let Token::Legacy(device) = tokens.get_device_sts_token().map_err(|_| "not logged in: no device session")? else {
        return Err("unsupported device token".into());
    };
    let user = tokens.get_user().map_err(|_| "not logged in: no Microsoft account")?;
    let Token::Legacy(legacy) = tokens.get_user_sts_token().map_err(|_| "not logged in: no account session")? else {
        return Err("unsupported user token".into());
    };
    let device_token = xodus::api::live::exchange_device_token(
        client,
        device.clone(),
        "{d6d5a677-0872-4ab0-9442-bb792fce85c5}".to_string(),
        "www.microsoft.com".to_owned(),
        Some(soap::PolicyReference::mbi_ssl()),
    )
    .await
    .map_err(|_| "the Microsoft device ticket was refused")?;
    let user_token = xodus::api::live::exchange_user_token(
        client,
        legacy,
        user.username,
        device,
        None,
        Some("Silent".to_string()),
        "{d6d5a677-0872-4ab0-9442-bb792fce85c5}".to_string(),
        &[("www.microsoft.com".to_owned(), Some(soap::PolicyReference::mbi_ssl()))],
    )
    .await
    .map_err(|_| "the Microsoft account ticket was refused")?;
    let Token::Compact(device_token) = Token::from(device_token) else {
        return Err("unsupported device ticket".into());
    };
    let user_token: Token = match user_token {
        ExchangeUserTokenOutcome::Issued(soap::BodyContent::RequestSecurityTokenResponseCollection(mut collection))
            if !collection.security_tokens.is_empty() =>
        {
            collection.security_tokens.remove(0).into()
        }
        ExchangeUserTokenOutcome::Issued(soap::BodyContent::RequestSecurityTokenResponse(token)) => (*token).into(),
        _ => return Err("not logged in: Failed to get exchange MS token".into()),
    };
    let Token::Compact(user_token) = user_token else {
        return Err("unsupported account ticket".into());
    };
    xodus::licensing::content::get_license_token(
        client, device_token, user_token, user.puid, parent, products, custom,
    )
    .await
    .map_err(|_| "the licensing service refused the licence token".into())
}

pub async fn run(
    client: &reqwest::Client,
    tokens: &TokenManager,
    parent: String,
    products: Vec<String>,
    custom: String,
) -> ExitCode {
    if !valid_product(&parent) || products.is_empty() || products.len() > 32 || !products.iter().all(|p| valid_product(p))
        || custom.len() > 1024
    {
        eprintln!("name a parent Store product, 1 to 32 Store products and a custom string of at most 1024 bytes");
        return ExitCode::FAILURE;
    }
    match token(client, tokens, parent, products, custom).await {
        Ok(value) if !value.is_empty() => {
            println!("{}", serde_json::json!({"protocol": 1, "licenseToken": value}));
            ExitCode::SUCCESS
        }
        Ok(_) => {
            eprintln!("the licensing service returned no licence token");
            ExitCode::FAILURE
        }
        Err(reason) => {
            eprintln!("Licence token failed: {reason}");
            ExitCode::FAILURE
        }
    }
}
