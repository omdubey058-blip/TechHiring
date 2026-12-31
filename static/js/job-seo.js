(() => {
  const box = document.querySelector(".search-proof[data-prefix]");
  const group = document.querySelector(".job-seo");
  if (!box || !group || !document.getElementById("id_seo_title")) return;
  (group.querySelector("details") || group).append(box);
  const value = name => document.getElementById("id_" + name)?.value.trim() || "";
  const field = name => box.querySelector("." + name);
  const brand = field("search-proof-brand").textContent;
  const slugify = text => text.normalize("NFKD").replace(/[^\x00-\x7f]/g, "")
    .toLowerCase().replace(/[^\w\s-]/g, "").replace(/[\s-]+/g, "-").replace(/^[-_]+|[-_]+$/g, "").slice(0,145);
  const count = text => Array.from(text).length;
  function refresh() {
    const role = value("title");
    const company = value("company_name").replace(/\s+/g, " ");
    const title = value("seo_title") || (role || "Job title") + " at " + (company || "Employer") + " | " + brand;
    const summary = value("summary").replace(/\s+/g, " ");
    const description = value("meta_description").replace(/\s+/g, " ") ||
      (count(summary) > 160 ? Array.from(summary).slice(0,159).join("").trimEnd() + "…" : summary);
    const slug = document.getElementById("id_slug")
      ? value("slug") || slugify(company + " " + role) || "job"
      : box.dataset.slug;
    field("search-proof-url").textContent = box.dataset.prefix + slug;
    field("search-proof-title").textContent = title;
    field("search-proof-summary").textContent = description || "Add a summary or meta description to preview it here.";
    field("seo-length").textContent = count(title) + " title characters · " + count(description) + " description characters";
    const phrase = value("focus_keyword").toLowerCase().replace(/\s+/g, " ");
    const feedback = field("seo-match");
    feedback.hidden = !phrase;
    if (phrase) {
      const matches = [["title", title], ["description", description], ["URL", slug.replace(/[-_]+/g, " ")]]
        .filter(([,text]) => text.toLowerCase().includes(phrase)).map(([label]) => label);
      feedback.textContent = matches.length ? "Focus phrase appears in " + matches.join(", ") + "." :
        "No exact phrase match. Use natural wording that describes the job.";
    }
  }
  document.getElementById("job_form").addEventListener("input", refresh);
  refresh();
  box.hidden = false;
})();
