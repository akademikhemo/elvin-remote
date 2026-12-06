# Elvin remote

Local Android remote controller for Samsung Smart TVs, targeting the 2015 J series. No account, advertising, or external control servers. TV addresses and pairing credentials are stored on the phone, never in the repository.

## Installation

The GitHub Actions build publishes a debug-signed ARM64 APK in Releases after unit tests, compilation, and APK signature verification pass. Android 7.0 or later. This alpha must be tested with a physical TV.

## Pairing

Connect the phone and powered-on TV to the same LAN. Discover the TV or enter its local IPv4 address. Select automatic protocol or J-series PIN mode; approve pairing on the TV. A saved encrypted session can be reused. WebSocket port 8001 is an alternative for compatible TVs.

The gesture panel sends directional keys, not mouse coordinates. Direct text entry and mouse control are not implemented. Remote control across networks requires an existing secure VPN to the TV LAN; no Internet-facing ports should be opened. Some models do not support all key codes. Power-on is not supported.

## Build

JDK 17, Python 3.11, Gradle 8.9, Android SDK 35. Run `python -m unittest discover -s tests -v` and `gradle :app:assembleDebug`.

Uses [samsungtvws](https://github.com/xchwarze/samsung-tv-ws-api), [Chaquopy](https://chaquo.com/chaquopy/), aiohttp, cryptography, and websockets; see upstream licenses. No guarantee of model compatibility.
