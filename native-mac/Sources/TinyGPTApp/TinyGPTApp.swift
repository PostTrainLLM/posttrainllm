import SwiftUI
import SaaSMakerUI
import AppKit

@main
struct TinyGPTApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @AppStorage(NativeAppHealthSession.preferenceKey) private var shareHealthSessions = false

    var body: some Scene {
        Window("posttrainllm", id: "main") {
            ContentView()
                .smTheme(Theme.palette)
                .frame(minWidth: 920, minHeight: 600)
                .preferredColorScheme(.dark)
        }
        .windowStyle(.titleBar)
        .windowResizability(.contentSize)
        .commands {
            if delegate.hasHealthSessionConfiguration {
                CommandGroup(after: .appInfo) {
                    Toggle(
                        "Share Anonymous Session Counts",
                        isOn: Binding(
                            get: { shareHealthSessions },
                            set: { enabled in
                                shareHealthSessions = enabled
                                delegate.updateHealthConsent(enabled)
                            }
                        )
                    )
                }
            }
            // Drop the default "New" item — posttrainllm has no document model
            // to create a new instance of, so File→New would be a dead
            // entry. Everything else (Cmd-Q, window minimize/zoom, etc.)
            // stays at SwiftUI defaults.
            CommandGroup(replacing: .newItem) {}
        }
    }
}

/// Force the app to the foreground on launch. Without this, the unsigned
/// .app bundle stays in the background when launched via `open` from CLI;
/// SwiftPM-built apps don't get the activation that LaunchServices does
/// for properly-codesigned ones.
@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    private let healthSession = NativeAppHealthSession.configured()

    var hasHealthSessionConfiguration: Bool { healthSession != nil }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        let enabled = UserDefaults.standard.bool(forKey: NativeAppHealthSession.preferenceKey)
        healthSession?.update(sharingEnabled: enabled, foreground: true)
    }

    func applicationDidResignActive(_ notification: Notification) {
        healthSession?.update(sharingEnabled: false, foreground: false)
    }

    func applicationWillTerminate(_ notification: Notification) {
        healthSession?.update(sharingEnabled: false, foreground: false)
    }

    func updateHealthConsent(_ enabled: Bool) {
        healthSession?.update(sharingEnabled: enabled, foreground: NSApp.isActive)
    }
}
