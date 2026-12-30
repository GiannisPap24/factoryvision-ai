// Streamlit 1.66 exposes no upload action label or scroll-container tab order.
// Keep native buttons, file inputs, tables and keyboard handling intact.
(() => {
  const main = document.querySelector('[data-testid="stMain"]');
  if (!main) return;

  // A language change can remount this script while keeping the same widgets.
  window.fvWidgetAccessibility?.();
  const greek = document.documentElement.lang === "el";
  const uploadLabel = "Μεταφόρτωση";
  const dropzone = '.st-key-fv-shell [data-testid="stFileUploaderDropzone"]';

  function nameUploads() {
    for (const zone of main.querySelectorAll(dropzone)) {
      // Streamlit supplies a translated group label but a presentation role.
      if (zone.matches('[role="presentation"][aria-label]')) {
        zone.setAttribute("role", "group");
      }
      // Group the file name and size with Remove. A generic div cannot
      // carry the native label. Preserve it without another tab stop.
      const genericChip = 'div[data-testid="stFileChip"][aria-label]:not([role])';
      for (const chip of zone.querySelectorAll(genericChip)) {
        chip.setAttribute("role", "group");
      }
      for (const button of zone.querySelectorAll('button[data-testid="stBaseButton-secondary"]')) {
        // Preserve separately named actions such as Add files and Remove.
        if (greek && !button.hasAttribute("aria-label")) {
          button.setAttribute("aria-label", uploadLabel);
        } else if (!greek && button.getAttribute("aria-label") === uploadLabel) {
          button.removeAttribute("aria-label");
        }
      }
    }
  }

  const tables = [
    [".st-key-fv-table-registry_metrics", greek ? "Μετρικές πειράματος" : "Experiment metrics"],
    [".st-key-fv-table-catalog", greek ? "Σύνοψη μητρώου" : "Registry summary"],
  ];

  function updateScrollers() {
    for (const [container, label] of tables) {
      const table = main.querySelector(container + ' [data-testid="stTable"] table');
      if (!table) continue;
      const viewport = table.parentElement;
      const overflow = viewport.scrollWidth > viewport.clientWidth &&
        ["auto", "scroll"].includes(getComputedStyle(viewport).overflowX);
      const managed = viewport.hasAttribute("data-fv-scroll");
      if (overflow) {
        if (!managed) {
          if (viewport.matches("[tabindex], [role], [aria-label]")) continue;
          viewport.setAttribute("data-fv-scroll", "");
          viewport.setAttribute("role", "region");
          viewport.tabIndex = 0;
        }
        if (viewport.getAttribute("aria-label") !== label) {
          viewport.setAttribute("aria-label", label);
        }
      } else if (managed) {
        for (const attr of ["data-fv-scroll", "tabindex", "role", "aria-label"]) {
          viewport.removeAttribute(attr);
        }
      }
    }
  }

  // Resize also covers opening the registry disclosure, font changes and zoom.
  const sizes = new ResizeObserver(updateScrollers);
  function refresh() {
    nameUploads();
    sizes.disconnect();
    for (const [container] of tables) {
      const table = main.querySelector(container + ' [data-testid="stTable"] table');
      if (table) {
        sizes.observe(table);
        sizes.observe(table.parentElement);
      }
    }
    updateScrollers();
  }

  // A reused upload button can change from Add files back to Upload
  // without a remount. Only react to attribute changes in upload zones.
  const mounts = new MutationObserver(records => {
    if (records.some(record => record.type === "childList")) {
      refresh();
    } else if (records.some(record => record.target.closest(dropzone))) {
      nameUploads();
    }
  });
  mounts.observe(main, {
    childList: true, subtree: true, attributeFilter: ["role", "aria-label"]
  });
  window.fvWidgetAccessibility = () => {
    mounts.disconnect();
    sizes.disconnect();
  };
  refresh();
})();
