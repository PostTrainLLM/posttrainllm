// App Health browser logs. Public, origin-pinned key; nothing here is secret.
// Logs form submits, clicks on [data-log] elements, and client errors to the
// Logs tab at health.sassmaker.com. window.appHealthLog(event, options) is
// available for custom events. Source: app-health/examples/dropin-log-client.
(function () {
  var KEY =
      "ahk_pub_dbdf16dbbb0bf141edf166fb7a314d45760bb0cd061d3d8e0e30c70de1e620e6",
    ENV = "production",
    logEndpoint = "https://ingest.sassmaker.com/v1/logs";
  function id() {
    return crypto.randomUUID();
  }
  function send(event, o) {
    o = o || {};
    var props = {},
      src = o.props || {};
    for (var k in src)
      if (src[k] !== undefined)
        props[k] = typeof src[k] === "string" ? src[k].slice(0, 500) : src[k];
    var body = JSON.stringify({
      public_key: KEY,
      batch_id: id(),
      schema_version: "v1",
      environment: ENV,
      logs: [
        {
          log_id: id(),
          timestamp: Date.now(),
          event: event,
          level: o.level || "info",
          title: o.title,
          description: o.description,
          icon: o.icon,
          props: props,
        },
      ],
    });
    if (document.visibilityState === "hidden" && navigator.sendBeacon) {
      navigator.sendBeacon(
        logEndpoint,
        new Blob([body], { type: "text/plain" }),
      );
      return;
    }
    fetch(logEndpoint, {
      method: "POST",
      headers: { "content-type": "text/plain" },
      body: body,
      keepalive: true,
    }).catch(function () {});
  }
  // Give persistent identity time to commit before leaving this document.
  // The timeout also bounds one fallback flush for older trackers.
  function handoff(e, anchor, tracker) {
    if (
      !anchor ||
      e.cancelable === false ||
      e.button !== 0 ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey ||
      e.defaultPrevented ||
      anchor.hasAttribute("download") ||
      anchor.hasAttribute("referrerpolicy") ||
      anchor.relList?.contains("noreferrer") ||
      (!anchor.target && document.querySelector("base[target]")) ||
      (anchor.target && anchor.target.toLowerCase() !== "_self") ||
      (!tracker.flushForNavigation && !tracker.flush)
    )
      return;
    var destination = new URL(anchor.href, location.href);
    if (
      !["http:", "https:"].includes(destination.protocol) ||
      destination.href.split("#")[0] === location.href.split("#")[0]
    )
      return;
    e.preventDefault();
    var navigated = false;
    var timer = setTimeout(navigate, 200);
    function navigate() {
      if (navigated) return;
      navigated = true;
      clearTimeout(timer);
      location.assign(destination.href);
    }
    async function submit() {
      try {
        if (await tracker.flushForNavigation?.()) return;
      } catch (_) {
        // A refused beacon can still be sent with the same batch ID.
      }
      if (!navigated) await tracker.flush?.();
    }
    submit().then(navigate, navigate);
  }

  // Measure intent once per leaderboard visit. The playground stays local.
  var board = document.getElementById("boardBody");
  if (board && location.pathname === "/leaderboard") {
    var triedModel = false;
    board.addEventListener("click", function (e) {
      if (triedModel || e.defaultPrevented) return;
      var link = e.target.closest?.('a[href^="/playground?gallery="]');
      if (!link || !board.contains(link)) return;
      var tracker = window.appHealth;
      if (typeof tracker?.track !== "function") return;
      triedModel = true;
      try {
        tracker.track("leaderboard_try_clicked");
        handoff(e, link, tracker);
      } catch (_) {
        // Navigation must work without analytics.
      }
    });
  }

  // The generic click logger includes text. Keep answers and evidence URLs
  // out of logs and emit only the first interaction of each kind per page.
  var modelCheck = document.getElementById("model-check");
  var exercise = modelCheck || document.getElementById("pace-v8");
  var evidenceSelector = modelCheck
    ? "a[data-model-evidence][href]"
    : "[data-pace-evidence] a[href]";
  if (
    exercise &&
    location.origin === "https://posttrainllm.com" &&
    document.documentElement.dataset.telemetry === "enabled" &&
    !navigator.webdriver &&
    navigator.doNotTrack !== "1" &&
    !navigator.globalPrivacyControl &&
    !/bot|crawler|spider|headless|lighthouse/i.test(navigator.userAgent) &&
    !new URLSearchParams(location.search).has("qa")
  ) {
    var recorded = new Set();
    function trackExercise(e) {
      if (
        !e.isTrusted ||
        e.defaultPrevented ||
        document.visibilityState !== "visible"
      )
        return;
      var target = e.target;
      if (!target || !target.closest) return;
      var name;
      if (target.closest("details:not([open]) > summary")) {
        name = modelCheck
          ? "model_decision_first_choice"
          : "pace_router_first_choice";
      } else if (target.closest(evidenceSelector)) {
        name = modelCheck
          ? "model_decision_evidence_opened"
          : "pace_router_evidence_opened";
      } else if (
        !modelCheck &&
        target.closest('a[download][href="/examples/router-budget.py"]')
      ) {
        name = "pace_router_download_clicked";
      } else return;
      if (recorded.has(name) || !window.appHealth) return;
      recorded.add(name);
      try {
        window.appHealth.track(name);
        if (
          name === "pace_router_evidence_opened" ||
          name === "model_decision_evidence_opened"
        )
          handoff(e, target.closest(evidenceSelector), window.appHealth);
      } catch (_) {
        // Analytics must never change disclosure or navigation behavior.
      }
    }
    exercise.addEventListener("click", trackExercise);
  }
  window.appHealthLog = send;
  document.addEventListener(
    "submit",
    function (e) {
      var f = e.target;
      if (!f || f.tagName !== "FORM") return;
      send("form.submitted", {
        title:
          f.id || f.getAttribute("name") || f.getAttribute("action") || "form",
        props: { page: location.pathname },
      });
    },
    true,
  );
  document.addEventListener(
    "click",
    function (e) {
      if (e.defaultPrevented) return;
      var t =
        e.target && e.target.closest ? e.target.closest("[data-log]") : null;
      var name = t && t.getAttribute("data-log");
      if (name) {
        send(name, {
          title: (t.textContent || "").trim().slice(0, 120) || name,
          props: { page: location.pathname },
        });
        var appHealth = window.appHealth;
        try {
          if (appHealth && typeof appHealth.track === "function") {
            appHealth.track(name);
            handoff(e, t.closest("a[href]"), appHealth);
          }
        } catch (_) {}
      }
    },
    false,
  );
  window.addEventListener("error", function (e) {
    send("client.error", {
      level: "error",
      title: String(e.message || "error").slice(0, 200),
      props: { page: location.pathname },
    });
  });
  window.addEventListener("unhandledrejection", function (e) {
    var r = e.reason && e.reason.message ? e.reason.message : String(e.reason);
    send("client.error", {
      level: "error",
      title: r.slice(0, 200),
      props: { page: location.pathname, kind: "rejection" },
    });
  });
})();
