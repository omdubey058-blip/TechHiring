// One consent decision and one loader per page, with a queue entry per unit.
(() => {
  const boxes = [...document.querySelectorAll(".adbox[data-slot]")];
  let started = false;
  function update(allowed) {
    if (started) {
      if (allowed !== true) location.reload();
      return;
    }
    if (allowed !== true || !boxes.length) return;
    started = true;
    const script = document.createElement("script");
    script.async = true;
    script.crossOrigin = "anonymous";
    script.src = "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" +
      encodeURIComponent(boxes[0].dataset.client);
    script.onerror = () => boxes.forEach(box => { box.hidden = true; });

    for (const box of boxes) {
      const {client, slot, position, layoutKey} = box.dataset;
      const unit = document.createElement("ins");
      unit.className = "adsbygoogle";
      unit.style.display = "block";
      Object.assign(unit.dataset, {adClient: client, adSlot: slot});
      if (position === "feed") {
        if (!layoutKey) continue;
        Object.assign(unit.dataset, {adFormat: "fluid", adLayoutKey: layoutKey});
      } else if (position === "article") {
        unit.style.textAlign = "center";
        Object.assign(unit.dataset, {adFormat: "fluid", adLayout: "in-article"});
      } else {
        Object.assign(unit.dataset, {
          adFormat: position === "banner" ? "horizontal" : "auto",
          fullWidthResponsive: "true"
        });
      }
      box.querySelector("div").append(unit);
      box.hidden = false;
      try {
        (window.adsbygoogle = window.adsbygoogle || []).push({});
      } catch {
        box.hidden = true;
      }
    }
    document.head.append(script);
  }
  const provider = document.getElementById("Cookiebot") ? {
    subscribe(fn) {
      const sync = () => fn(window.Cookiebot?.consent?.marketing === true);
      ["CookiebotOnConsentReady", "CookiebotOnAccept", "CookiebotOnDecline"]
        .forEach(event => window.addEventListener(event, sync));
      if (window.Cookiebot?.hasResponse) sync();
    },
    openSettings() {
      if (window.Cookiebot?.renew) window.Cookiebot.renew();
      else document.querySelector("#toast").textContent = "Privacy settings are unavailable. Ads are disabled.";
    }
  } : window.TechHiringCMP;
  if (provider?.subscribe && provider?.openSettings) provider.subscribe(update);
  document.querySelector("[data-privacy]")?.addEventListener("click", () => {
    if (provider?.openSettings) provider.openSettings();
    else document.querySelector("#toast").textContent = "Consent service unavailable. Ads are disabled.";
  });
})();
