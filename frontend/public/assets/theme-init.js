// Applies the saved colour theme before the app renders (external file: the CSP forbids inline scripts).
(function () {
  try {
    var t = localStorage.getItem("animeverse.theme");
    if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
  } catch (e) {
    /* storage unavailable: follow the system theme */
  }
})();
