"use strict";

function initArchive(root, {useLocation = true} = {}) {
  const searchBox = root.querySelector(".search");
  const search = searchBox.querySelector("input");
  const status = searchBox.querySelector("[role=status]");
  const switcher = root.querySelector(".publication-switch");
  const panels = [...root.querySelectorAll("[data-publication-panel]")];
  const tabs = [...root.querySelectorAll("[data-publication-tab]")];
  const normalize = value => value.normalize("NFKC").toLocaleLowerCase();
  const groups = [...root.querySelectorAll(".result-group")].map(section => {
    const category = section.querySelector("h2").textContent + " " + (section.dataset.category || "");
    return {
      section,
      panel: section.closest("[data-publication-panel]"),
      link: root.querySelector(`.category-links a[href="#${section.id}"]`),
      entries: [...section.querySelectorAll("[data-item]")].map(node => {
        const fields = [...node.querySelectorAll("h3,dt,dd,p")].map(el => el.textContent);
        return {node, text: normalize(category + " " + (fields.join(" ") || node.textContent))};
      })
    };
  });
  let selected = panels[0]?.dataset.publicationPanel;

  function filterResults() {
    const terms = normalize(search.value).trim().split(/\s+/).filter(Boolean);
    const searching = terms.length > 0;
    const matchedPanels = new Set();
    let total = 0;
    for (const {section, panel, link, entries} of groups) {
      let visible = 0;
      for (const {node, text} of entries) {
        const match = terms.every(term => text.includes(term));
        node.hidden = !match;
        if (match) visible++;
      }
      section.hidden = visible === 0;
      if (link) link.hidden = visible === 0;
      if (visible) matchedPanels.add(panel);
      total += visible;
    }
    for (const tab of tabs) {
      if (!searching && tab.dataset.publicationTab === selected) tab.setAttribute("aria-current", "true");
      else tab.removeAttribute("aria-current");
    }
    for (const panel of panels) {
      panel.hidden = searching ? !matchedPanels.has(panel) : panel.dataset.publicationPanel !== selected;
      panel.querySelector(".collection-name").hidden = !searching;
    }
    if (switcher) switcher.hidden = searching;
    if (!searching) status.textContent = "";
    else if (root.lang === "en") status.textContent = total ? `${total} ${total === 1 ? "result" : "results"}` : "No results found.";
    else status.textContent = total ? `검색 결과 ${total}건` : "검색 결과가 없습니다.";
  }

  function readLocation() {
    const target = document.getElementById(location.hash.slice(1));
    const panel = target?.closest("[data-publication-panel]");
    if (panel && root.contains(panel)) {
      selected = panel.dataset.publicationPanel;
      filterResults();
      if (target !== panel && !target.hidden) target.scrollIntoView();
    } else if (panels.length && !location.hash) {
      selected = panels[0].dataset.publicationPanel;
      filterResults();
    }
  }

  for (const tab of tabs) {
    tab.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      event.stopPropagation();
      selected = tab.dataset.publicationTab;
      if (useLocation && location.hash !== tab.hash) history.pushState(null, "", tab.hash);
      filterResults();
    });
  }
  searchBox.hidden = false;
  search.addEventListener("input", filterResults);
  filterResults();
  if (useLocation && panels.length) {
    readLocation();
    window.addEventListener("hashchange", readLocation);
  }
}

document.querySelectorAll('main.archive').forEach(root => initArchive(root));
