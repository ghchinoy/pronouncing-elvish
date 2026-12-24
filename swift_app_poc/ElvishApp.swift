import SwiftUI

extension Notification.Name {
    static let triggerPronounce = Notification.Name("ElvishApp.triggerPronounce")
    static let toggleAudioPlayback = Notification.Name("ElvishApp.toggleAudioPlayback")
}

@main
struct ElvishApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
                #if os(macOS)
                .frame(minWidth: 480, minHeight: 640)
                #endif
        }
        #if os(macOS)
        .windowStyle(.hiddenTitleBar)
        .commands {
            CommandMenu("Pronunciation") {
                Button("Pronounce & Speak") {
                    NotificationCenter.default.post(name: .triggerPronounce, object: nil)
                }
                .keyboardShortcut(.return, modifiers: .command)

                Button("Play / Pause Audio") {
                    NotificationCenter.default.post(name: .toggleAudioPlayback, object: nil)
                }
                .keyboardShortcut("p", modifiers: [.command, .shift])
            }
        }
        #endif
    }
}
