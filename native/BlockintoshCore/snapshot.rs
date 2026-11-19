//! The engine receives Store credentials from its owning Blockintosh process.
//! It has no Keychain access and cannot fall back to Xodus's credential store.
use std::collections::HashMap;
use std::fs::File;
use std::io::{self, Read, Write};
use std::os::fd::{BorrowedFd, FromRawFd};
use std::sync::Mutex;
use xodus::tokens::store::{TokenBackend, TokenStoreError};

const LIMIT: u64 = 1_048_576;
const KEYS: &[&str] = &["dev_license", "device-tokens", "user-tokens", "user-DA"];

pub struct SnapshotBackend {
    entries: Mutex<HashMap<String, String>>,
    output: Mutex<File>,
}

fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, "Invalid private credential transport")
}

fn descriptor(name: &str) -> io::Result<i32> {
    let fd: i32 = std::env::var(name).map_err(|_| invalid())?.parse().map_err(|_| invalid())?;
    if fd <= 2 { return Err(invalid()); }
    // SAFETY: this is a temporary borrow used only to check the descriptor.
    rustix::io::fcntl_getfd(unsafe { BorrowedFd::borrow_raw(fd) }).map_err(|_| invalid())?;
    // Wine and other children must not inherit a reusable credential pipe.
    rustix::io::fcntl_setfd(unsafe { BorrowedFd::borrow_raw(fd) }, rustix::io::FdFlags::CLOEXEC)
        .map_err(|_| invalid())?;
    Ok(fd)
}

impl SnapshotBackend {
    pub fn inherited() -> Result<Self, TokenStoreError> {
        let input_fd = descriptor("BLOCKINTOSH_STORE_INPUT_FD")?;
        let output_fd = descriptor("BLOCKINTOSH_STORE_OUTPUT_FD")?;
        if input_fd == output_fd { return Err(invalid().into()); }
        // SAFETY: distinct, validated descriptors are exclusively transferred
        // to this process by the broker. No other engine code owns them.
        let input = unsafe { File::from_raw_fd(input_fd) };
        let output = unsafe { File::from_raw_fd(output_fd) };
        let mut raw = Vec::new();
        input.take(LIMIT + 1).read_to_end(&mut raw)?;
        if raw.len() as u64 > LIMIT { return Err(invalid().into()); }
        let entries: HashMap<String, String> = serde_json::from_slice(&raw)?;
        if entries.iter().any(|(key, value)|
            !KEYS.contains(&key.as_str()) || value.len() > 262144 ||
            !serde_json::from_str::<serde_json::Value>(value).is_ok_and(|v| v.is_object())) {
            return Err(invalid().into());
        }
        Ok(Self { entries: Mutex::new(entries), output: Mutex::new(output) })
    }

    pub fn publish(&self) -> Result<(), TokenStoreError> {
        let raw = serde_json::to_vec(&*self.entries.lock().unwrap())?;
        if raw.len() as u64 > LIMIT { return Err(invalid().into()); }
        let mut out = self.output.lock().unwrap();
        out.write_all(&raw)?;
        out.flush()?;
        Ok(())
    }
}

impl TokenBackend for SnapshotBackend {
    fn get(&self, key: &str) -> Result<Option<Vec<u8>>, TokenStoreError> {
        if !KEYS.contains(&key) { return Err(invalid().into()); }
        Ok(self.entries.lock().unwrap().get(key).map(|v| v.as_bytes().to_vec()))
    }
    fn set(&self, key: &str, value: &[u8]) -> Result<(), TokenStoreError> {
        if !KEYS.contains(&key) || value.len() > 262144 { return Err(invalid().into()); }
        let text = std::str::from_utf8(value).map_err(|_| invalid())?;
        let object: serde_json::Value = serde_json::from_str(text)?;
        if !object.is_object() { return Err(invalid().into()); }
        self.entries.lock().unwrap().insert(key.into(), text.into());
        Ok(())
    }
    fn remove(&self, key: &str) -> Result<(), TokenStoreError> {
        if !KEYS.contains(&key) { return Err(invalid().into()); }
        self.entries.lock().unwrap().remove(key);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn backend() -> SnapshotBackend {
        SnapshotBackend { entries: Mutex::new(HashMap::new()), output: Mutex::new(tempfile::tempfile().unwrap()) }
    }
    #[test]
    fn credentials_are_isolated_and_removable() {
        let first = backend(); let second = backend();
        first.set("user-DA", br#"{"puid":"1"}"#).unwrap();
        assert!(second.get("user-DA").unwrap().is_none());
        assert_eq!(first.get("user-DA").unwrap().unwrap(), br#"{"puid":"1"}"#);
        first.remove("user-DA").unwrap();
        assert!(first.get("user-DA").unwrap().is_none());
    }
    #[test]
    fn malformed_or_unrecognized_secrets_are_rejected() {
        let store = backend();
        assert!(store.set("unknown", b"{}").is_err());
        assert!(store.set("user-DA", b"not json").is_err());
        assert!(store.set("user-DA", b"[]").is_err());
        assert!(store.get("unknown").is_err());
    }
}
