// Enhance the server review page with a dialog. Only its confirm button posts
// to the final endpoint. Cancel keeps filters, selections and unsaved edits.
(() => {
  if (typeof HTMLDialogElement === "undefined" || !HTMLDialogElement.prototype.showModal) return;
  let pending = false;
  async function review(url, options, fallback) {
    if (pending) return;
    pending = true;
    try {
      const response = await fetch(url, options);
      const doc = new DOMParser().parseFromString(await response.text(), "text/html");
      const card = doc.getElementById("job-removal-review");
      if (!response.ok || !card) {
        if (response.redirected) location.assign(response.url);
        else fallback();
        return;
      }
      const modal = document.createElement("dialog");
      modal.className = "removal-dialog";
      modal.setAttribute("aria-labelledby", "removal-heading");
      modal.setAttribute("aria-describedby", "removal-warning");
      modal.append(document.importNode(card, true));
      modal.querySelector(".removal-cancel").addEventListener("click", event => {
        event.preventDefault();
        modal.close();
      });
      modal.addEventListener("close", () => modal.remove(), {once:true});
      document.body.append(modal);
      modal.showModal();
      modal.querySelector(".removal-cancel").focus();
    } catch {
      fallback();
    } finally {
      pending = false;
    }
  }
  document.addEventListener("click", event => {
    const link = event.target.closest("a.job-delete-link");
    if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    review(link.href, {}, () => location.assign(link.href));
  });
  document.addEventListener("submit", event => {
    const form = event.target;
    if (form.id !== "changelist-form" || event.defaultPrevented) return;
    const action = event.submitter?.closest(".actions")?.querySelector("select[name=action]");
    if (action?.value !== "delete_selected" || !form.querySelector(".action-select:checked")) return;
    const data = new FormData(form);
    data.set("index", event.submitter.value);
    event.preventDefault();
    review(form.getAttribute("action") || location.href, {method:"POST",body:data}, () => HTMLFormElement.prototype.submit.call(form));
  });
})();
