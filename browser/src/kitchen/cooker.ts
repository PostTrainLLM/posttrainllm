/** Cook and serve the SAME isolated trainer model; never overwrite Web Lab OPFS.
 * Guide: docs/learn/llm-kitchen.md.
 */
import { preparedBatch } from "./article";
import { cookingCorpus, kitchenConfig, kitchenModelFile } from "./cook-model";
import type { FromWorker, ToWorker } from "../types";

type KitchenEvent =
  | "cook_completed"
  | "table_generated"
  | "checkpoint_exported"
  | "kitchen_completed";

function trackKitchenEvent(event: KitchenEvent) {
  const { appHealth } = window as Window & {
    appHealth?: { track: (event: KitchenEvent) => void };
  };
  appHealth?.track(event);
}
const el = <T extends HTMLElement>(id: string) =>
  document.getElementById(id) as T;
const button = (id: string) => el<HTMLButtonElement>(id);
let worker: Worker | null = null;
let phase: "empty" | "training" | "ready" | "generating" | "restoring" =
  "empty";
let checkpoint: ArrayBuffer | null = null;
let cookedBatch = "";
let corpus = "";
let canContinue = false;
let kitchenOutcomeRecorded = false;
let keyboardCook = false;
let output: HTMLElement | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
let killTimer: ReturnType<typeof setTimeout> | undefined;
let points: { step: number; loss: number }[] = [];
function trainedStepCount() {
  return checkpoint && checkpoint.byteLength >= 4
    ? new DataView(checkpoint).getInt32(0, true)
    : 0;
}

function trackKitchenOutcome(event: "table_generated" | "checkpoint_exported") {
  if (trainedStepCount() <= 0) return;
  trackKitchenEvent(event);
  if (!kitchenOutcomeRecorded) {
    kitchenOutcomeRecorded = true;
    trackKitchenEvent("kitchen_completed");
  }
}

function timersOff() {
  clearTimeout(timer);
  clearTimeout(killTimer);
}
function updateButtons(busy: boolean) {
  const canTry =
    phase === "ready" &&
    trainedStepCount() > 0 &&
    cookedBatch === preparedBatch();
  el("try-cooked").hidden = !canTry;
  el("stove-title").textContent = canTry
    ? "Your model is ready."
    : "Turn on the heat.";
  button("stop-cook").hidden = canTry;
  button("cook-step").classList.toggle("primary", !canTry);
  button("cook-step").classList.toggle("secondary", canTry);
  button("cook-step").disabled = busy || !preparedBatch();
  button("cook-step").textContent = checkpoint
    ? "Cook a fresh model →"
    : "Cook my model →";
  button("reset-cook").disabled =
    phase !== "ready" || !canContinue || cookedBatch !== preparedBatch();
  button("stop-cook").disabled = phase !== "training";
  button("send-chat").disabled = phase !== "ready";
  button("try-dinner").disabled = phase !== "ready";
  el<HTMLTextAreaElement>("chat-prompt").disabled = phase !== "ready";
  button("stop-chat").disabled = phase !== "generating";
  button("download-cooked").disabled = !checkpoint || busy;
  button("clear-chat").disabled = phase === "generating";
}
function update() {
  const busy =
    phase === "training" || phase === "generating" || phase === "restoring";
  updateButtons(busy);
  el("chat-engine").textContent = {
    empty: "Not cooked yet",
    training: "Cooking · WASM",
    ready: "Your weights · WASM",
    generating: "Predicting next bytes",
    restoring: "Restoring your weights",
  }[phase];
  el("cook-corpus").textContent = preparedBatch() || "No prepared batch yet.";
  el("base-recipe").classList.toggle("model-cooking", phase === "training");
  const activeBefore = el("chat").classList.contains("chat-active");
  el("chat").classList.toggle("chat-active", !!checkpoint);
  if (
    checkpoint &&
    !activeBefore &&
    window.matchMedia("(max-width: 600px)").matches
  ) {
    const context =
      el("chat").querySelector<HTMLDetailsElement>(".chat-context");
    if (context) context.open = false;
  }
  el("chat-form").hidden = !checkpoint || phase === "empty";
  if (phase === "ready" && checkpoint && cookedBatch !== preparedBatch()) {
    el("chat-status").textContent =
      "This model learned your previous batch. Return to the stove to cook the new ingredients.";
  }
}
function send(message: ToWorker) {
  worker?.postMessage(message);
}
function failure(message: string) {
  timersOff();
  worker?.terminate();
  worker = null;
  phase = "empty";
  canContinue = false;
  el("cook-status").textContent = message;
  el("chat-status").textContent = checkpoint
    ? "The runtime stopped. Your checkpoint is safe: download it, or cook again at the stove."
    : "No model ready. Return to the stove and try again.";
  update();
}
function trainingProgress(data: Extract<FromWorker, { type: "progress" }>) {
  const p = data.progress;
  if (!Number.isFinite(p.trainLoss)) {
    failure(
      "Prediction loss was not finite. The run was stopped; try a fresh model.",
    );
    return;
  }
  points.push({ step: p.step, loss: p.trainLoss });
  if (points.length > 512)
    points = points.filter((_, index) => index % 2 === 0);
  el("cook-counter").textContent = `${p.step} / ${p.maxSteps}`;
  el("cook-loss").textContent = p.trainLoss.toFixed(3);
  el<HTMLProgressElement>("cook-progress").max = p.maxSteps;
  el<HTMLProgressElement>("cook-progress").value = p.step;
  const ymax = Math.max(6, ...points.map((p) => p.loss));
  document
    .getElementById("cook-curve")!
    .setAttribute(
      "points",
      points
        .map(
          (p) =>
            `${(p.step / data.progress.maxSteps) * 320},${70 - (p.loss / ymax) * 64}`,
        )
        .join(" "),
    );
  el("cook-status").textContent = p.step
    ? `Heat on · ${p.step} real optimizer steps · ${Math.round(p.tokensPerSecond).toLocaleString()} tokens/s. Weights are changing.`
    : "Fresh random weights. Predict → compare → update, using your batch.";
}
function finishedCooking(data: Extract<FromWorker, { type: "done" }>) {
  timersOff();
  if (!checkpoint || checkpoint.byteLength < 4) {
    failure("Cooking ended without a checkpoint. Try again.");
    return;
  }
  const step = trainedStepCount();
  phase = "ready";
  canContinue = true;
  el("cook-status").textContent =
    step === 0
      ? "No training steps yet. Keep cooking to train these weights."
      : `${data.reason === "stopped" ? "Heat off" : "Cooked"} · ${step} optimizer steps. Try a sentence with these weights.`;
  el("chat-status").textContent =
    step === 0
      ? "No update ran yet: these weights are still random. Keep cooking at the stove to train them."
      : "Your cooked weights are ready. Start with words from your batch; this is a tiny text generator.";
  el("chat-log").replaceChildren();
  update();
  // Disabling the cook button removes keyboard focus while the worker runs.
  if (
    keyboardCook &&
    document.activeElement === document.body &&
    location.hash === "#base-recipe" &&
    !el("try-cooked").hidden
  )
    el("try-cooked").focus();
  if (data.reason === "finished" && step > 0)
    trackKitchenEvent("cook_completed");
}
function finishedGenerating(text: string) {
  if (phase !== "generating") return;
  timersOff();
  if (output) output.textContent = text || "[No continuation produced.]";
  phase = "ready";
  el("chat-status").textContent =
    "Actual output from your cooked model. Its weights did not change during generation.";
  update();
  const log = el("chat-log");
  log.scrollTop = log.scrollHeight;
  if (text) trackKitchenOutcome("table_generated");
}

function createWorker() {
  worker?.terminate();
  const current = new Worker(new URL("../worker.ts", import.meta.url), {
    type: "module",
  });
  worker = current;
  current.onerror = () => {
    if (worker === current)
      failure(
        "The trainer could not start. Your batch is intact; try cooking again.",
      );
  };
  current.onmessage = ({ data }: MessageEvent<FromWorker>) => {
    if (worker !== current) return;
    if (data.type === "progress") {
      trainingProgress(data);
    } else if (data.type === "status" && phase === "training") {
      el("cook-status").textContent = data.message;
    } else if (data.type === "checkpoint") {
      checkpoint = data.state;
      if (checkpoint.byteLength >= 4) {
        const step = new DataView(checkpoint).getInt32(0, true);
        const max = el<HTMLProgressElement>("cook-progress").max;
        el("cook-counter").textContent = `${step} / ${max}`;
        el<HTMLProgressElement>("cook-progress").value = step;
      }
    } else if (data.type === "done") {
      finishedCooking(data);
    } else if (data.type === "restored") {
      timersOff();
      phase = "ready";
      canContinue = true;
      el("chat-status").textContent =
        "Generation stopped. Your trained weights are restored; try a shorter opening.";
      update();
    } else if (data.type === "sample_done" || data.type === "sample") {
      finishedGenerating(data.text);
    } else if (data.type === "error")
      failure(
        `Cooking failed: ${data.message}. Your ingredients are still available.`,
      );
  };
}
function train(continuing: boolean, keyboard: boolean) {
  if (phase === "training" || phase === "generating" || phase === "restoring")
    return;
  if (
    continuing &&
    (phase !== "ready" || !canContinue || cookedBatch !== preparedBatch())
  )
    return;
  if (!preparedBatch()) {
    el("cook-status").textContent =
      "Prepare your ingredients at the sink first.";
    return;
  }
  try {
    if (!continuing) {
      cookedBatch = preparedBatch();
      corpus = cookingCorpus(cookedBatch);
      points = [];
      checkpoint = null;
      kitchenOutcomeRecorded = false;
      canContinue = false;
      createWorker();
    }
    keyboardCook = keyboard;
    phase = "training";
    update();
    el("cook-status").textContent =
      "Heating the stove. Training stays in this browser.";
    send(
      continuing
        ? { type: "continue", extraSteps: kitchenConfig.maxSteps }
        : { type: "train", text: corpus, config: kitchenConfig },
    );
    timer = setTimeout(stopTraining, 30000);
  } catch {
    failure(
      "The trainer could not start. Try a current browser and cook again.",
    );
  }
}
function stopTraining() {
  if (phase !== "training") return;
  clearTimeout(timer);
  clearTimeout(killTimer);
  button("stop-cook").disabled = true;
  send({ type: "stop" });
  el("cook-status").textContent =
    "Turning off the heat and saving the weights…";
  killTimer = setTimeout(
    () =>
      failure(
        "The trainer did not stop in time and was released. Cook again to start a new model.",
      ),
    3000,
  );
}
button("cook-step").addEventListener("click", (event) =>
  train(false, event.detail === 0),
);
button("reset-cook").addEventListener("click", (event) =>
  train(true, event.detail === 0),
);
button("stop-cook").addEventListener("click", stopTraining);
el<HTMLFormElement>("chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const prompt = el<HTMLTextAreaElement>("chat-prompt").value.trim();
  if (!prompt || phase !== "ready") return;
  el("chat-log").querySelector(".chat-empty")?.remove();
  const row = document.createElement("p");
  row.className = "chat-message";
  row.dataset.role = "assistant";
  const label = document.createElement("strong");
  label.textContent = `Your opening: ${prompt}`;
  output = document.createElement("span");
  output.textContent = "Computing your model’s continuation…";
  row.append(label, output);
  el("chat-log").append(row);
  while (el("chat-log").children.length > 6)
    el("chat-log").firstElementChild?.remove();
  phase = "generating";
  update();
  send({
    type: "sample",
    prompt: prompt.slice(0, 128),
    tokens: 48,
    temperature: 0.7,
  });
  timer = setTimeout(stopGeneration, 10000);
});
function stopGeneration() {
  if (phase !== "generating" || !checkpoint) return;
  timersOff();
  if (output) output.textContent = "[Generation stopped.]";
  const state = checkpoint.slice(0);
  try {
    createWorker();
    phase = "restoring";
    update();
    send({ type: "restore", state, config: kitchenConfig, corpus });
    timer = setTimeout(
      () =>
        failure(
          "Could not restore the cooked model. Your downloaded checkpoint can still be opened in Web Lab.",
        ),
      10000,
    );
  } catch {
    failure("Could not restore the cooked model. Return to the stove.");
  }
}
button("stop-chat").addEventListener("click", stopGeneration);
function batchOpening() {
  return cookedBatch.split(/\s+/).slice(0, 3).join(" ");
}
el("try-cooked").addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const prompt = el<HTMLTextAreaElement>("chat-prompt");
  if (!prompt.value.trim()) prompt.value = batchOpening();
});
button("try-dinner").addEventListener("click", () => {
  el<HTMLTextAreaElement>("chat-prompt").value = batchOpening();
  el("chat-prompt").focus();
});
el("chat-prompt").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    el<HTMLFormElement>("chat-form").requestSubmit();
  }
});
button("clear-chat").addEventListener("click", () =>
  el("chat-log").replaceChildren(),
);
button("download-cooked").addEventListener("click", () => {
  if (!checkpoint) return;
  const url = URL.createObjectURL(
    kitchenModelFile(kitchenConfig, checkpoint, corpus),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = "my-kitchen-model.tinygpt";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  trackKitchenOutcome("checkpoint_exported");
});
window.addEventListener("pagehide", () => {
  timersOff();
  worker?.terminate();
  worker = null;
  phase = "empty";
  canContinue = false;
  el("chat-status").textContent = checkpoint
    ? "Model released when you left the page. Download the checkpoint or return to the stove."
    : "Cook your batch first, then try the model here.";
  update();
});
// Keep trained weights alive between scenes; cancel active work when leaving.
window.addEventListener("kitchen-scene-changed", () => {
  if (phase === "training" && location.hash !== "#base-recipe") stopTraining();
  if (phase === "generating" && location.hash !== "#chat") stopGeneration();
});
window.addEventListener("kitchen-leave-chat", stopGeneration);
document
  .querySelectorAll("[data-ingredient]")
  .forEach((input) => input.addEventListener("change", update));
button("prepare-batch").addEventListener("click", () => {
  update();
  if (phase !== "training")
    el("cook-status").textContent = preparedBatch()
      ? "Ingredients ready. Turn on the heat to train your own model."
      : "No usable batch. Return to the garden.";
});
update();
