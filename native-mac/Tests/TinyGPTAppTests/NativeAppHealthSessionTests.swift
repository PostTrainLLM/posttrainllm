import Foundation
import Testing
@testable import TinyGPTApp

@Suite("Mac App Health sessions")
struct NativeAppHealthSessionTests {
    @Test(.timeLimit(.minutes(1)))
    @MainActor
    func sendsSessionTransitionsOnlyWithConsentInForeground() async {
        let (events, observer) = AsyncStream<Bool>.makeStream()
        let session = NativeAppHealthSession { _ = observer.yield($0) }
        var observed = events.makeAsyncIterator()

        session.update(sharingEnabled: false, foreground: true)
        session.update(sharingEnabled: true, foreground: false)
        session.update(sharingEnabled: true, foreground: true)
        session.update(sharingEnabled: true, foreground: true)
        session.update(sharingEnabled: true, foreground: false)
        session.update(sharingEnabled: true, foreground: true)
        session.update(sharingEnabled: false, foreground: true)
        session.update(sharingEnabled: false, foreground: false)

        var transitions: [Bool] = []
        for _ in 0..<4 {
            if let next = await observed.next() { transitions.append(next) }
        }
        #expect(transitions == [true, false, true, false])
    }

    @Test
    @MainActor
    func missingBundleConfigurationLeavesSessionsDisabled() {
        #expect(NativeAppHealthSession.configured(bundle: Bundle(for: BundleWithoutPublicKey.self)) == nil)
    }
}

private final class BundleWithoutPublicKey: NSObject {}
