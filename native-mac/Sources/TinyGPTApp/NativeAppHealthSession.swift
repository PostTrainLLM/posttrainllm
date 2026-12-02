import AppHealth
import Foundation

@MainActor
final class NativeAppHealthSession {
    static let preferenceKey = "shareAppHealthSessions"
    static let bundleKey = "PostTrainLLMAppHealthNativePublicKey"

    private let updates: AsyncStream<Bool>.Continuation
    private var isActive = false

    init(apply: @escaping @Sendable (Bool) async -> Void) {
        let (states, updates) = AsyncStream<Bool>.makeStream()
        self.updates = updates
        Task {
            for await isActive in states {
                await apply(isActive)
            }
        }
    }

    static func configured(bundle: Bundle = .main) -> NativeAppHealthSession? {
        guard
            let publicKey = bundle.object(forInfoDictionaryKey: bundleKey) as? String,
            let endpoint = URL(string: "https://ingest.sassmaker.com"),
            let client = try? AppHealthClient(endpoint: endpoint, publicKey: publicKey)
        else { return nil }
        return NativeAppHealthSession { isActive in
            await client.setActive(isActive)
        }
    }

    func update(sharingEnabled: Bool, foreground: Bool) {
        let next = sharingEnabled && foreground
        guard next != isActive else { return }
        isActive = next
        updates.yield(next)
    }

    deinit {
        updates.finish()
    }
}
