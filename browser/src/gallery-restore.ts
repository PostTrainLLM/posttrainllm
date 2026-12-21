import type { FromWorker, ToWorker } from "./types";

let nextRequest = 0;

// A startup restore can finish while the selected checkpoint is loading.
// Only the selected checkpoint can dismiss the gallery and focus Generate.
export async function restoreGallery(
  worker: Worker,
  request: Extract<ToWorker, { type: "restore" }>,
  signal: AbortSignal,
): Promise<void> {
  signal.throwIfAborted();
  const galleryRequest = ++nextRequest;
  const listeners = new AbortController();
  const options = { signal: listeners.signal };
  try {
    await new Promise<void>((resolve, reject) => {
      worker.addEventListener(
        "message",
        ({ data }: MessageEvent<FromWorker>) => {
          if (data.type !== "restored" && data.type !== "error") return;
          if (data.galleryRequest !== galleryRequest) return;
          if (data.type === "error") reject(new Error(data.message));
          else resolve();
        },
        options,
      );
      worker.addEventListener(
        "error",
        (e) => reject(new Error(e.message)),
        options,
      );
      signal.addEventListener("abort", () => reject(signal.reason), options);
      worker.postMessage({ ...request, galleryRequest }, [request.state]);
    });
  } finally {
    listeners.abort();
  }
}
