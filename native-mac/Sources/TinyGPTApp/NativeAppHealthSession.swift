import AppHealth
import Foundation

@MainActor
final class NativeAppHealthSession {
    static let preferenceKey = "shareAppHealthSessions"
    static let bundleKey = "PostTrainLLMAppHealthNativePublicKey"

    private let updates: AsyncStream<Bool>.Continuation
    private let transport: NativeAppHealthTransport

    init(
        transport: NativeAppHealthTransport,
        apply: @escaping @Sendable (Bool) async -> Void
    ) {
        let (states, updates) = AsyncStream<Bool>.makeStream(bufferingPolicy: .bufferingNewest(1))
        self.transport = transport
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
            let endpoint = URL(string: "https://ingest.sassmaker.com")
        else { return nil }
        let transport = NativeAppHealthTransport()
        guard let client = try? AppHealthClient(endpoint: endpoint, publicKey: publicKey, transport: transport)
        else { return nil }
        return NativeAppHealthSession(transport: transport) { isActive in
            await client.setActive(isActive)
        }
    }

    func update(sharingEnabled: Bool, foreground: Bool) {
        let next = sharingEnabled && foreground
        guard next != transport.isActive else { return }
        transport.isActive = next
        updates.yield(next)
    }

    deinit {
        updates.finish()
    }
}

@MainActor
final class NativeAppHealthTransport: AppHealthTransport {
    private let underlying: any AppHealthTransport
    private var pending: [UUID: Task<AppHealthResponse, Error>] = [:]
    var isActive = false {
        didSet {
            if !isActive {
                for task in pending.values { task.cancel() }
            }
        }
    }

    init(underlying: any AppHealthTransport = AppHealthURLSessionTransport()) {
        self.underlying = underlying
    }

    func send(_ request: URLRequest) async throws -> AppHealthResponse {
        // The SDK retries serialized requests, so recheck consent on every send.
        guard isActive else { return AppHealthResponse(statusCode: 403) }
        let id = UUID()
        let task = Task { [underlying] in
            try Task.checkCancellation()
            return try await underlying.send(request)
        }
        pending[id] = task
        defer { pending[id] = nil }
        let result = await withTaskCancellationHandler {
            await task.result
        } onCancel: {
            task.cancel()
        }
        // A revoked request must not become an SDK retry after re-enabling.
        guard !task.isCancelled else { return AppHealthResponse(statusCode: 403) }
        return try result.get()
    }
}
