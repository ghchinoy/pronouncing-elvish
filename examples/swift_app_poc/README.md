# SwiftUI Client Proof of Concept (`examples/swift_app_poc/`)

> **Status:** Experimental proof-of-concept (not compiled in CI and not part of the Python/Docker release).

This directory contains three SwiftUI source files demonstrating a minimal macOS/iOS desktop client talking to the local `g2p_service.py` FastAPI microservice (`http://127.0.0.1:8080`):

- `ElvishApp.swift` — App entry point and macOS Menu Bar keyboard shortcuts (`⌘↩` Pronounce & Speak, `⇧⌘P` Play/Pause).
- `ContentView.swift` — Interactive phrase input, syllable stress highlighting, IPA copy, and audio playback controls.
- `ElvishG2PService.swift` — `ObservableObject` HTTP client calling `POST /api/g2p` and `GET /api/audio/{filename}`.

## Trying It Locally

1. Start the local backend from the repository root:
   ```bash
   uvicorn g2p_service:app --host 127.0.0.1 --port 8080
   ```
2. Create a new SwiftUI App target in Xcode (macOS 13+ or iOS 16+) and drop the three `.swift` files into the target.
