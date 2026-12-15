import AppHealth
import Foundation
import Testing
@testable import TinyGPTApp

@Suite("Mac App Health sessions")
struct NativeAppHealthSessionTests {
    @Test(.timeLimit(.minutes(1)))
    @MainActor
    func sendsSessionTransitionsOnlyWithConsentInForeground() async {
        let (events, observer) = AsyncStream<Bool>.makeStream()
        let session = NativeAppHealthSession(transport: NativeAppHealthTransport()) { _ = observer.yield($0) }
        var observed = events.makeAsyncIterator()

        session.update(sharingEnabled: false, foreground: true)
        session.update(sharingEnabled: true, foreground: false)
        session.update(sharingEnabled: true, foreground: true)
        let first = await observed.next()
        session.update(sharingEnabled: true, foreground: true)
        session.update(sharingEnabled: true, foreground: false)
        let background = await observed.next()
        session.update(sharingEnabled: true, foreground: true)
        let foreground = await observed.next()
        session.update(sharingEnabled: false, foreground: true)
        session.update(sharingEnabled: false, foreground: false)
        let revoked = await observed.next()

        #expect([first, background, foreground, revoked] == [true, false, true, false])
    }

    @Test(.timeLimit(.minutes(1)))
    @MainActor
    func discardsAnActivationSupersededByOptOut() async {
        let (events, observer) = AsyncStream<Bool>.makeStream()
        let session = NativeAppHealthSession(transport: NativeAppHealthTransport()) { _ = observer.yield($0) }
        var observed = events.makeAsyncIterator()

        session.update(sharingEnabled: true, foreground: true)
        session.update(sharingEnabled: false, foreground: true)

        let applied = await observed.next()
        #expect(applied == false)
    }

    @Test(.timeLimit(.minutes(1)))
    @MainActor
    func revocationCancelsTheInFlightSessionWithoutRetry() async throws {
        let (requests, requestStarted) = AsyncStream<Void>.makeStream()
        let (responses, allowResponse) = AsyncStream<Void>.makeStream()
        let upstream = FirstRequestFailsTransport(requestStarted: requestStarted, responses: responses)
        let transport = NativeAppHealthTransport(underlying: upstream)
        let endpoint = try #require(URL(string: "https://app-health-fixture.invalid"))
        let client = try AppHealthClient(
            endpoint: endpoint,
            publicKey: "ahk_native_" + String(repeating: "a", count: 64),
            transport: transport
        )
        let session = NativeAppHealthSession(transport: transport) { await client.setActive($0) }
        var observed = requests.makeAsyncIterator()

        session.update(sharingEnabled: true, foreground: true)
        _ = await observed.next()
        session.update(sharingEnabled: false, foreground: true)
        allowResponse.yield(())
        await client.flush()

        let attempts = await upstream.attempts
        let diagnostics = await client.diagnostics()
        #expect(attempts == 1)
        #expect(diagnostics.retries == 0)
        #expect(await upstream.cancelled)
        await client.close()
    }

    @Test
    @MainActor
    func missingBundleConfigurationLeavesSessionsDisabled() {
        #expect(NativeAppHealthSession.configured(bundle: Bundle(for: BundleWithoutPublicKey.self)) == nil)
    }
}

private actor FirstRequestFailsTransport: AppHealthTransport {
    private let requestStarted: AsyncStream<Void>.Continuation
    private let responses: AsyncStream<Void>
    private(set) var attempts = 0
    private(set) var cancelled = false

    init(requestStarted: AsyncStream<Void>.Continuation, responses: AsyncStream<Void>) {
        self.requestStarted = requestStarted
        self.responses = responses
    }

    func send(_ request: URLRequest) async -> AppHealthResponse {
        attempts += 1
        guard attempts == 1 else { return AppHealthResponse(statusCode: 200) }
        requestStarted.yield(())
        var pending = responses.makeAsyncIterator()
        _ = await pending.next()
        cancelled = Task.isCancelled
        return AppHealthResponse(statusCode: 500)
    }
}

private final class BundleWithoutPublicKey: NSObject {}
