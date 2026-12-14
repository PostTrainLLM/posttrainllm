// App Health browser logs. Public, origin-pinned key; nothing here is secret.
// Logs form submits, clicks on [data-log] elements, and client errors to the
// Logs tab at health.sassmaker.com. window.appHealthLog(event, options) is
// available for custom events. Source: app-health/examples/dropin-log-client.
(function () {
  var KEY =
      "ahk_pub_dbdf16dbbb0bf141edf166fb7a314d45760bb0cd061d3d8e0e30c70de1e620e6",
    ENV = "production",
    URL = "https://ingest.sassmaker.com/v1/logs";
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
      navigator.sendBeacon(URL, new Blob([body], { type: "text/plain" }));
      return;
    }
    fetch(URL, {
      method: "POST",
      headers: { "content-type": "text/plain" },
      body: body,
      keepalive: true,
    }).catch(function () {});
  }
  // The generic click logger includes text. Keep answers and evidence URLs
  // out of logs and emit only the first interaction of each kind per page.
  var exercise = document.getElementById("pace-v8");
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
        name = "pace_router_first_choice";
      } else if (target.closest("[data-pace-evidence] a[href]")) {
        name = "pace_router_evidence_opened";
      } else if (
        target.closest('a[download][href="/examples/router-budget.py"]')
      ) {
        name = "pace_router_download_clicked";
      } else return;
      if (recorded.has(name) || !window.appHealth) return;
      recorded.add(name);
      try {
        window.appHealth.track(name);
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
            var anchor = t.closest("a[href]");
            var destination = anchor && new URL(anchor.href, location.href);
            var sameTabNavigation =
              anchor &&
              e.button === 0 &&
              !e.metaKey &&
              !e.ctrlKey &&
              !e.shiftKey &&
              !e.altKey &&
              !e.defaultPrevented &&
              !anchor.hasAttribute("download") &&
              (!anchor.target || anchor.target.toLowerCase() === "_self") &&
              destination &&
              destination.origin === location.origin;

            if (sameTabNavigation && typeof appHealth.flush === "function") {
              e.preventDefault();
              var navigated = false;
              var retry;
              var timeout = setTimeout(navigate, 3000);
              function navigate() {
                if (navigated) return;
                navigated = true;
                clearTimeout(timeout);
                clearTimeout(retry);
                location.assign(destination.href);
              }
              function flushUntilDrained() {
                try {
                  Promise.resolve(appHealth.flush()).then(function () {
                    var queued =
                      typeof appHealth.diagnostics === "function"
                        ? appHealth.diagnostics().queued
                        : 0;
                    if (queued === 0 || navigated) navigate();
                    else retry = setTimeout(flushUntilDrained, 50);
                  }, navigate);
                } catch (_) {
                  navigate();
                }
              }
              flushUntilDrained();
            }
          }
        } catch (_) {}
      }
    },
    true,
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
