"use strict";

(() => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "back-to-top";
  button.setAttribute("aria-label", "Back to top");
  button.title = "Back to top";
  button.hidden = true;
  document.body.append(button);

  function updateVisibility() {
    button.hidden = window.scrollY <= 48;
  }

  button.addEventListener("click", () => {
    document.querySelector(".site-header .brand").focus({preventScroll: true});
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({top: 0, behavior: reducedMotion ? "instant" : "smooth"});
  });
  window.addEventListener("scroll", updateVisibility, {passive: true});
  window.addEventListener("pageshow", updateVisibility);
  updateVisibility();
})();
