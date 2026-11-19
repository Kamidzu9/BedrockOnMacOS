import Foundation
import Security
import LocalAuthentication

// This executable owns the experimental account vault. The Store engine never
// accesses Keychain. Requests and secrets travel through private stdin/stdout.
struct Vault: Codable {
    let version: Int
    let store: [String: String]
    let xboxRefresh: String
    let xuid: String
}
struct Request: Decodable {
    let action: String
    let account: String
    let value: Vault?
}
let service = "dev.blockintosh.accounts.v1"
let limit = 1_048_576
func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}
func output(_ value: Any) {
    guard let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
    else { fail("Account response could not be encoded.") }
    FileHandle.standardOutput.write(data)
}
func matches(_ value: String, _ pattern: String) -> Bool {
    value.range(of: pattern, options: .regularExpression) != nil
}
func valid(_ vault: Vault) -> Bool {
    let keys: Set<String> = ["dev_license", "device-tokens", "user-tokens", "user-DA"]
    guard vault.version == 1, Set(vault.store.keys) == keys,
          matches(vault.xuid, "^[0-9]{1,20}$"),
          !vault.xboxRefresh.isEmpty, vault.xboxRefresh.utf8.count < 32768,
          !vault.xboxRefresh.contains("\0") else { return false }
    for value in vault.store.values {
        guard value.utf8.count <= 262144,
              let data = value.data(using: .utf8),
              (try? JSONSerialization.jsonObject(with: data)) is [String: Any]
        else { return false }
    }
    return true
}
var data = Data()
while data.count <= limit {
    let chunk = FileHandle.standardInput.readData(ofLength: min(65536, limit + 1 - data.count))
    if chunk.isEmpty { break }
    data.append(chunk)
}
guard data.count <= limit,
      let request = try? JSONDecoder().decode(Request.self, from: data),
      matches(request.account, "^(default|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})@[0-9a-f]{16}$")
else { fail("Invalid account request.") }
var query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: service,
    kSecAttrAccount as String: request.account,
    kSecAttrSynchronizable as String: false
]
switch request.action {
case "validate":
    // Pure validation used by build checks; this path never touches Keychain.
    guard let vault = request.value, valid(vault) else { fail("Invalid account credentials.") }
    output(["valid": true])
case "status":
    let context = LAContext()
    context.interactionNotAllowed = true
    query[kSecUseAuthenticationContext as String] = context
    query[kSecReturnAttributes as String] = true
    query[kSecMatchLimit as String] = kSecMatchLimitOne
    let status = SecItemCopyMatching(query as CFDictionary, nil)
    output(["saved": status == errSecSuccess,
            "available": status == errSecSuccess || status == errSecItemNotFound])
case "read":
    query[kSecReturnData as String] = true
    query[kSecMatchLimit as String] = kSecMatchLimitOne
    var result: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &result)
    if status == errSecItemNotFound { output(["value": NSNull()]); exit(0) }
    guard status == errSecSuccess, let secret = result as? Data,
          secret.count <= limit, let vault = try? JSONDecoder().decode(Vault.self, from: secret), valid(vault),
          let object = try? JSONSerialization.jsonObject(with: secret)
    else { fail("Account credentials could not be read.") }
    output(["value": object])
case "write":
    guard let vault = request.value, valid(vault),
          let secret = try? JSONEncoder().encode(vault), secret.count <= limit
    else { fail("Invalid account credentials.") }
    let attributes: [String: Any] = [kSecValueData as String: secret]
    var status = SecItemUpdate(query as CFDictionary, attributes as CFDictionary)
    if status == errSecItemNotFound {
        query[kSecValueData as String] = secret
        query[kSecAttrLabel as String] = "Blockintosh Microsoft account"
        query[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        status = SecItemAdd(query as CFDictionary, nil)
    }
    guard status == errSecSuccess else { fail("Account credentials could not be saved.") }
    output([:])
case "delete":
    let status = SecItemDelete(query as CFDictionary)
    guard status == errSecSuccess || status == errSecItemNotFound
    else { fail("Account credentials could not be removed.") }
    output([:])
default:
    fail("Invalid account action.")
}
