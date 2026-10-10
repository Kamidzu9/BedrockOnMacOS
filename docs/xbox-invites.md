# Xbox game invite research — 2026-10-09

## Result

The notification registration failure was caused by requesting an incompatible
title identity with the current authentication chain. Blockintosh signs in with
OAuth client `0000000048183522`, the Minecraft Android identity. The original
worker requested Windows release title `896928775` (or Preview `1904044383`).
With the same cached credentials, Xbox accepted registration for Android title
`1739947436` and rejected registration for Windows release with HTTP 400 and
`{"errorCode":5}`. This is an observed resolution for this account/authentication
chain, not an authoritative definition of notification error code 5.

`scripts/launcher_notifications.py` now uses `1739947436` for the notification
transport. The installed game's edition remains separate from that transport
identity. The running worker successfully registered its endpoint, confirmed both
RTA subscriptions, emitted `connected`, and deleted its endpoint on stop. No
invitations were sent, accepted or joined during this investigation.

Actual invitation delivery across devices remains unverified. A successful
registration establishes the receiving channel; it does not prove every sender
platform will route to this title identity. Preview delivery is unsupported by
this release identity, so Preview retains friend request updates and reports the
invite limitation explicitly.

## Sources and protocol

### Receiving a notification

Microsoft's current SDK uses two steps, both required:

1. Subscribe over `wss://rta.xboxlive.com/connect` using protocol
   `rta.xboxlive.com.V2` to
   `https://notify.xboxlive.com/users/xuid({xuid})/deviceId/current/titleId/{titleId}`.
2. POST `/system/notifications/endpoints` on `notify.xboxlive.com` with the same
   resource as `endpointUri`, a generated `systemId`, `platform: "Win32"`,
   `transport: "RTA"`, locale, the authenticated title ID as a string, and
   multiplayer filters `{source: 6, type: 1}` and `{source: 6, type: 8}`.
   Delete the returned endpoint when stopping.

Sources: Microsoft's
[RTA notification service](https://github.com/microsoft/xbox-live-api/blob/main/Source/Services/Notification/RTA/notification_service_rta.cpp),
[registration serializer](https://github.com/microsoft/xbox-live-api/blob/main/Source/Services/Notification/notification_service.cpp), and
[notification subscription/parser](https://github.com/microsoft/xbox-live-api/blob/main/Source/Services/Notification/RTA/notification_subscription.cpp).
The published
[endpoint metadata](https://title.mgt.xboxlive.com/titles/default/endpoints?type=1)
assigns `https://*.xboxlive.com` the `http://xboxlive.com` relying party and
signature policy version 1, ES256, up to 8192 body bytes. The launcher uses its
cached P-256 device proof key to sign the method, path, authorization and body.

Platform identity references:
[Prismarine Auth's OAuth title enum](https://github.com/PrismarineJS/prismarine-auth/blob/master/index.d.ts)
identifies our client as Android;
[Gophertunnel's authentication configuration](https://github.com/Sandertv/gophertunnel/blob/master/minecraft/auth/xbox.go)
also distinguishes Android and Windows clients. These are third-party project
implementations, not Microsoft guarantees. The successful registration with the
existing credentials is the direct evidence for the transport choice here.

### Two invite formats

Microsoft's notification parser supports:

| Format | Payload | Data needed for acceptance |
| --- | --- | --- |
| MPSD | `inviteHandle` | Invite UUID, invited/sender XUIDs, expiration, `inviteProtocol`, optional context, session reference |
| MPA | `notificationData` | Invited user, sender, expiration, opaque `connectionString` |

MPSD invitations are handles to sessions, not server IP addresses. The
[Bedrock Portal implementation](https://github.com/LucienHH/bedrock-portal/blob/main/src/rest.ts)
sends Minecraft invites through MPSD `/handles`, using the release
`MinecraftLobby` template and SCID `4fc10100-5f7a-4470-899b-280835760c07` from its
[configuration](https://github.com/LucienHH/bedrock-portal/blob/main/src/common/constants.ts).
This is useful Minecraft-specific evidence, but does not establish that every
current Minecraft mode uses MPSD.

MPA connection strings are defined by the title and must remain opaque. MPA
also has an `allowCrossPlatformJoin` setting: a sender can restrict delivery to
its platform. See Microsoft's
[MPA invite concepts](https://learn.microsoft.com/en-us/gaming/gdk/docs/services/multiplayer/mpa/concepts/live-mpa-invites)
and [MPA example code](https://learn.microsoft.com/en-us/gaming/gdk/docs/services/multiplayer/mpa/how-to/live-mpa-client-how-to).
Registration alone cannot override sender restrictions.

The current normalizer validates the recipient, expiry and known Bedrock
release title family, and checks an MPSD release SCID when present. It exports
only display metadata plus a hashed deduplication ID. Handles, session details
and connection strings are not written to the Swift inbox or Activity log.

### Accepting an invitation

Displaying an invitation and accepting it require separate implementations.
Microsoft's [receiving invites guide](https://learn.microsoft.com/en-us/gaming/gdk/docs/services/multiplayer/invites/how-to/live-invites-receive)
describes protocol activation and an accepted-invite callback. Current GDK uses
`XGameActivationRegisterForEvent`; `XGameInviteRegisterForEvent` is deprecated.
The pinned game's actual runtime ABI must determine which interface we provide.

For MPSD, the accepted-invite URI is:

```text
ms-xbl-multiplayer://inviteHandleAccept?handle={uuid}&invitedXuid={recipient}&senderXuid={sender}&context={encoded-context}
```

Joining an advertised activity uses an `activityHandleJoin` URI. MPA instead
passes a connection string through the multiplayer activity activation flow.
Minecraft must receive the appropriate callback and perform its own session,
version and network connection work. Opening a macOS URL does not implement the
missing Wine-side callback.

Locally, the pinned `upstream/WineGDK/dlls/xgameruntime/GDKComponent/System/XServiceBroker.c`
has `E_NOINTERFACE` gateways for XGameInvite, XGameInvite2, XGameProtocol and
XGameProtocol2, with no implemented invite delivery service found in that tree.
This is the remaining runtime work for a real Accept/Join action. The launcher
currently directs users to Minecraft's Friends tab.

### Joining from Friends

Presence saying “Playing Minecraft” does not establish joinability. Query a
real activity handle and inspect the service's access restrictions before
offering Join. Microsoft's
[GetActivitiesForUsers](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/live/xsapi-c/multiplayer_c/functions/xblmultiplayergetactivitiesforusersasync)
uses MPSD activity handles; the corresponding REST API is
[POST /handles/query](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/live/rest/uri/sessiondirectory/uri-handlesquerypost).
MPA has a separate
[GetActivity API](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/live/xsapi-c/multiplayer_activity_c/functions/xblmultiplayeractivitygetactivityasync).
An online friend can be in menus, in a private world, on an incompatible
version, or in a full session.

## Diagnostic evidence

| Check | Observed result |
| --- | --- |
| Windows release RTA subscription | Accepted; insufficient by itself |
| Windows notification POST, signed, exact SDK fields | HTTP 400, error code 5 |
| Legacy numeric `titleId` body | Same rejection |
| Subscription using our explicit local device GUID | Rejected with RTA status 3 |
| Fresh device-bound XSTS token plus Windows notification title | Same HTTP 400 rejection |
| SISU `deviceToken` vs `DeviceToken` spelling | Both accepted by SISU; not the cause here |
| Cached token plus Android notification title | Registration accepted |
| Corrected production worker, release | Both subscriptions and registration completed; state `connected` |
| Worker shutdown | Endpoint DELETE completed |
| Real incoming invite / accepted join | Not exercised |

Only sanitized statuses and field names were printed. Newly requested diagnostic
tokens remained in memory and did not replace saved credentials. The live
endpoint registrations were deleted after the checks.

## Remaining implementation sequence

1. Capture a real invite from a cooperating friend while the corrected release
   worker is connected. Inspect only sanitized format/field-presence diagnostics
   to confirm routing to this transport identity and the parser's assumptions.
2. Trace Minecraft's actual invite/protocol registration in the pinned runtime.
   Implement that service and queue callbacks using its real ABI; support both
   an already-running game and an invitation accepted before launch/sign-in.
3. Retain validated invitation activation data in a private, expiring backend
   registry. The UI should reference it by an opaque action ID. Today's hashed
   notification ID alone cannot reconstruct an invite handle for acceptance.
4. Wire an explicit Accept action through account/profile/edition checks to the
   runtime bridge. Revalidate recipient and expiry, wait until Minecraft is ready,
   and report actual delivery/join failure. Do not fabricate an activity or claim
   success merely because a callback was queued.
5. Query authoritative friend activities, apply access restrictions, then use the
   same runtime bridge for a Join action. Preview needs an appropriate verified
   authentication/routing identity before advertising invite support.

End-to-end coverage should include Windows, mobile and console senders; public
and invited private worlds; cold/warm game startup; expiry, full worlds and
version mismatch; account changes; duplicate events; reconnects; and platform
restrictions. The existing pure-parser tests are not evidence of successful
invite delivery or joining a real world.
