// Only published figures and a canonical URL. Never read the current page,
// selected answer, address bar or clipboard to construct this text.
export const paceSummary = [
  "PostTrainLLM · Sealed V1 routing benchmark (63 synthetic cases)",
  "Pace v8: 36/63 correct (57.1%), 3.8 ms mean warm latency.",
  "Qwen3 4B 4-bit: 59/63 correct (93.7%), 211 ms mean warm latency.",
  "Only Qwen met the exercise targets of 90% accuracy and 250 ms.",
  "https://posttrainllm.com/evaluate-local-llm#pace-v8",
].join("\n");

export function enablePaceShare(panel: HTMLElement) {
  const button = panel.querySelector("button");
  const status = panel.querySelector("span");
  const fallback = panel.querySelector("textarea");
  if (!button || !status || !fallback) return;

  panel.hidden = false;
  button.addEventListener("click", async () => {
    status.textContent = "";
    fallback.hidden = true;
    try {
      await navigator.clipboard.writeText(paceSummary);
      status.textContent = "Results and link copied.";
    } catch {
      status.textContent = "Copy the selected text below.";
      fallback.value = paceSummary;
      fallback.hidden = false;
      fallback.focus();
      fallback.select();
    }
  });
}
