type KitchenEvent =
  | "cook_completed"
  | "table_generated"
  | "checkpoint_exported"
  | "kitchen_completed";

export function trackKitchenEvent(event: KitchenEvent) {
  const query = new URLSearchParams(window.location.search);
  if (
    window.navigator.webdriver ||
    ["fleet_qa", "fleet_internal"].some((flag) =>
      query.getAll(flag).includes("1"),
    )
  )
    return;
  const { appHealth } = window as Window & {
    appHealth?: { track: (event: KitchenEvent) => void };
  };
  try {
    appHealth?.track(event);
  } catch {
    // Optional analytics should never interrupt a completed training run.
  }
}
