import { describe, expect, it, vi } from "vitest";
import { restoreGallery } from "../gallery-restore";
import type { RunConfig } from "../types";

function setup() {
  const controller = new AbortController();
  const postMessage = vi.fn();
  const worker = Object.assign(new EventTarget(), { postMessage });
  const request = {
    type: "restore" as const,
    state: new ArrayBuffer(8),
    config: {} as RunConfig,
  };
  const done = restoreGallery(
    worker as unknown as Worker,
    request,
    controller.signal,
  );
  const id = postMessage.mock.calls[0][0].galleryRequest;
  function send(type: string, galleryRequest?: number) {
    worker.dispatchEvent(
      new MessageEvent("message", {
        data: { type, galleryRequest, message: "bad checkpoint" },
      }),
    );
  }
  return { controller, send, done, id, postMessage };
}

describe("gallery worker readiness", () => {
  it("waits for this model even after a slow restore and unrelated replies", async () => {
    vi.useFakeTimers();
    try {
      const { done, send, id, postMessage } = setup();
      const ready = vi.fn();
      const result = done.then(ready);
      send("restored");
      send("error", id + 1);
      await vi.advanceTimersByTimeAsync(3000);
      expect(ready).not.toHaveBeenCalled();
      send("restored", id);
      await result;
      expect(ready).toHaveBeenCalledOnce();
      expect(postMessage).toHaveBeenCalledOnce();
    } finally {
      vi.useRealTimers();
    }
  });
  it("rejects a failed restore", async () => {
    const { done, send, id } = setup();
    send("error", id);
    await expect(done).rejects.toThrow("bad checkpoint");
  });
  it("cancels a superseded model", async () => {
    const { done, controller, send, id } = setup();
    controller.abort();
    send("restored", id);
    await expect(done).rejects.toMatchObject({ name: "AbortError" });
  });
});
