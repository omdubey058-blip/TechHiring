// A hover opens a preview. A click pins it so the mouse can leave the menu.
(() => {
  const dock = document.querySelector("#social-dock");
  if (!dock) return;
  const toggle = dock.querySelector("summary");
  const links = dock.querySelector(".social-options");
  let leaveTimer;
  function show(preview) {
    clearTimeout(leaveTimer);
    dock.classList.toggle("hover-open", preview);
    dock.classList.add("discovered");
    dock.open = true;
  }
  function close() {
    clearTimeout(leaveTimer);
    dock.open = false;
    dock.classList.remove("hover-open");
    schedulePosition();
  }
  toggle.addEventListener("pointerenter", event => {
    if (event.pointerType === "mouse" && !dock.open) show(true);
  });
  dock.addEventListener("pointerenter", () => clearTimeout(leaveTimer));
  dock.addEventListener("pointerleave", () => {
    if (dock.classList.contains("hover-open") && !links.contains(document.activeElement)) {
      leaveTimer = setTimeout(close, 230);
    }
  });
  toggle.addEventListener("click", event => {
    event.preventDefault();
    if (!dock.open || dock.classList.contains("hover-open")) show(false);
    else close();
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && dock.open) {
      const restore = dock.contains(document.activeElement);
      close();
      if (restore) toggle.focus({preventScroll:true});
    }
  });
  function outside(event) {
    if (dock.open && !dock.contains(event.target)) close();
  }
  document.addEventListener("pointerdown", outside);
  document.addEventListener("focusin", outside);
  links.addEventListener("click", event => {
    if (event.target.closest("a")) close();
  });

  // Lift the collapsed button when it would cover an action near the right edge.
  let frame = 0, lift = 0;
  function position() {
    frame = 0;
    if (dock.open || !dock.offsetWidth) return;
    const rect = toggle.getBoundingClientRect();
    const bottom = rect.bottom + lift;
    const top = rect.top + lift;
    let delta = 0;
    const actions = document.querySelectorAll(
      ".primary,.cardfoot a,.bookmark,.channel-links a,.share-job a,.footlinks a,.footlinks button,.actions a,#showfilters"
    );
    const near = Array.from(actions, el => el.getBoundingClientRect())
      .filter(r => r.right > rect.left - 6 && r.left < rect.right + 6 && r.width)
      .sort((a, b) => b.bottom - a.bottom);
    for (const r of near) {
      if (r.bottom > top - delta - 6 && r.top < bottom - delta + 6) {
        delta = bottom - r.top + 10;
      }
    }
    // Preserve room to expand on compact landscape screens.
    lift = Math.min(delta, Math.max(0, top - 306));
    dock.style.setProperty("--lift", lift + "px");
  }
  function schedulePosition() {
    if (!frame) frame = requestAnimationFrame(position);
  }
  window.addEventListener("scroll", schedulePosition, {passive:true});
  window.addEventListener("resize", schedulePosition);
  window.addEventListener("pageshow", close);
  if (window.ResizeObserver) new ResizeObserver(schedulePosition).observe(document.body);
  schedulePosition();
})();
