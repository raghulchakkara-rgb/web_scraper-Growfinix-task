(() => {
  const form = document.getElementById("scrape-form");
  const urlInput = document.getElementById("url-input");
  const fetchBtn = document.getElementById("fetch-btn");
  const sampleBtn = document.getElementById("sample-btn");
  const advancedToggle = document.getElementById("advanced-toggle");
  const advancedDrawer = document.getElementById("advanced-drawer");
  const selectorsGrid = document.getElementById("selectors-grid");
  const modeRadios = document.querySelectorAll('input[name="parse-mode"]');

  const statusBanner = document.getElementById("status-banner");
  const resultsSection = document.getElementById("results-section");
  const onboardingSection = document.getElementById("onboarding-section");

  const metricTotal = document.getElementById("metric-total");
  const metricAvg = document.getElementById("metric-avg");
  const metricLocations = document.getElementById("metric-locations");
  const metricCleaned = document.getElementById("metric-cleaned");

  const filterInput = document.getElementById("filter-input");
  const sortSelect = document.getElementById("sort-select");
  const viewTableBtn = document.getElementById("view-table-btn");
  const viewCardsBtn = document.getElementById("view-cards-btn");
  const tableContainer = document.getElementById("table-container");
  const cardsContainer = document.getElementById("cards-container");
  const resultsTbody = document.getElementById("results-tbody");
  const noFilterMatches = document.getElementById("no-filter-matches");

  const previewCsvBtn = document.getElementById("preview-csv-btn");
  const downloadCsvBtn = document.getElementById("download-csv-btn");
  const csvModal = document.getElementById("csv-modal");
  const csvPreviewCode = document.getElementById("csv-preview-code");
  const closeModalBtn = document.getElementById("close-modal-btn");
  const copyCsvBtn = document.getElementById("copy-csv-btn");
  const modalDownloadBtn = document.getElementById("modal-download-btn");

  let allListings = [];
  let currentCsv = "";
  let currentDownloadUrl = "/api/download-csv";
  let currentView = "table";

  function showStatus(message, type = "success") {
    statusBanner.textContent = message;
    statusBanner.className = `status-banner is-${type}`;
    statusBanner.hidden = false;
  }

  function hideStatus() {
    statusBanner.hidden = true;
  }

  function setLoading(isLoading) {
    fetchBtn.disabled = isLoading;
    sampleBtn.disabled = isLoading;
    fetchBtn.classList.toggle("is-loading", isLoading);
    fetchBtn.querySelector(".btn-label").textContent = isLoading
      ? "Fetching…"
      : "Fetch Listings";
  }

  function getSelectedMode() {
    const checked = document.querySelector('input[name="parse-mode"]:checked');
    return checked ? checked.value : "auto";
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatSafeHref(href) {
    if (!href) return "";
    if (href.startsWith("http://") || href.startsWith("https://") || href.startsWith("/")) {
      return href;
    }
    return "";
  }

  function computeAveragePrice(rows) {
    const nums = rows
      .map((row) => Number(row.Price_Numeric))
      .filter((n) => Number.isFinite(n) && n > 0);
    if (!nums.length) return "—";
    const avg = Math.round(nums.reduce((sum, n) => sum + n, 0) / nums.length);
    return avg.toLocaleString("en-IN");
  }

  function getFilteredAndSortedListings() {
    const query = filterInput.value.trim().toLowerCase();
    const sortBy = sortSelect.value;

    let rows = allListings.filter((item) => {
      if (!query) return true;
      return (
        item.Title.toLowerCase().includes(query) ||
        item.Location.toLowerCase().includes(query) ||
        item.Price_Display.toLowerCase().includes(query)
      );
    });

    if (sortBy === "price-asc") {
      rows = [...rows].sort((a, b) => {
        const na = a.Price_Numeric === "" ? Infinity : Number(a.Price_Numeric);
        const nb = b.Price_Numeric === "" ? Infinity : Number(b.Price_Numeric);
        return na - nb;
      });
    } else if (sortBy === "price-desc") {
      rows = [...rows].sort((a, b) => {
        const na = a.Price_Numeric === "" ? -Infinity : Number(a.Price_Numeric);
        const nb = b.Price_Numeric === "" ? -Infinity : Number(b.Price_Numeric);
        return nb - na;
      });
    } else if (sortBy === "title-asc") {
      rows = [...rows].sort((a, b) => a.Title.localeCompare(b.Title));
    }

    return rows;
  }

  function renderListings() {
    const rows = getFilteredAndSortedListings();
    const hasMatches = rows.length > 0;
    noFilterMatches.hidden = hasMatches;

    // Render Table
    resultsTbody.innerHTML = rows
      .map((item, idx) => {
        const safeHref = formatSafeHref(item.Link);
        const numericDisplay =
          item.Price_Numeric !== "" && item.Price_Numeric !== null
            ? Number(item.Price_Numeric).toLocaleString("en-IN")
            : "—";
        const linkCell = safeHref
          ? `<a class="link-anchor" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener">Open ↗</a>`
          : `<span style="color:var(--ink-muted)">—</span>`;
        return `
          <tr>
            <td class="num-col">${idx + 1}</td>
            <td class="title-cell">${escapeHtml(item.Title)}</td>
            <td class="price-cell">${escapeHtml(item.Price_Display)}</td>
            <td class="numeric-cell">${escapeHtml(numericDisplay)}</td>
            <td class="location-cell">${escapeHtml(item.Location)}</td>
            <td>${linkCell}</td>
          </tr>
        `;
      })
      .join("");

    // Render Cards
    cardsContainer.innerHTML = rows
      .map((item) => {
        const safeHref = formatSafeHref(item.Link);
        const numericDisplay =
          item.Price_Numeric !== "" && item.Price_Numeric !== null
            ? `Numeric: ${Number(item.Price_Numeric).toLocaleString("en-IN")}`
            : "No numeric price";
        const linkHtml = safeHref
          ? `<a class="link-anchor" href="${escapeHtml(safeHref)}" target="_blank" rel="noopener">View ↗</a>`
          : "";
        return `
          <article class="property-card">
            <div class="card-price">${escapeHtml(item.Price_Display)}</div>
            <h3 class="card-title">${escapeHtml(item.Title)}</h3>
            <div class="card-location">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path>
                <circle cx="12" cy="10" r="3"></circle>
              </svg>
              <span>${escapeHtml(item.Location)}</span>
            </div>
            <div class="card-footer">
              <span>${escapeHtml(numericDisplay)}</span>
              ${linkHtml}
            </div>
          </article>
        `;
      })
      .join("");

    tableContainer.hidden = !hasMatches || currentView !== "table";
    cardsContainer.hidden = !hasMatches || currentView !== "cards";
  }

  function updateMetrics(stats) {
    const uniqueLocations = new Set(
      allListings
        .map((r) => r.Location.trim().toLowerCase())
        .filter((l) => l && l !== "not specified")
    ).size;

    const totalRemoved = (stats.skipped_incomplete || 0) + (stats.duplicates || 0);
    metricTotal.textContent = String(stats.total || allListings.length);
    metricAvg.textContent = computeAveragePrice(allListings);
    metricLocations.textContent = String(uniqueLocations);
    metricCleaned.textContent =
      totalRemoved === 1 ? "1 removed" : `${totalRemoved} removed`;
  }

  async function runScrape({ useSample = false } = {}) {
    hideStatus();
    const url = urlInput.value.trim();
    if (!useSample && !url) {
      showStatus("Please enter a website URL or click 'Try Sample Page'.", "error");
      urlInput.focus();
      return;
    }

    const payload = {
      url,
      use_sample: useSample,
      mode: getSelectedMode(),
      pages: Number(document.getElementById("pages-input").value) || 1,
      delay: Number(document.getElementById("delay-input").value) || 1.5,
      selectors: {
        card: document.getElementById("sel-card").value.trim(),
        title: document.getElementById("sel-title").value.trim(),
        price: document.getElementById("sel-price").value.trim(),
        location: document.getElementById("sel-location").value.trim(),
        link: document.getElementById("sel-link").value.trim(),
      },
    };

    setLoading(true);
    try {
      const response = await fetch("/api/scrape", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json();

      if (!response.ok) {
        showStatus(data.error || "Failed to fetch listings.", "error");
        return;
      }

      if (data.warning) {
        allListings = [];
        currentCsv = "";
        resultsSection.hidden = true;
        onboardingSection.hidden = false;
        showStatus(data.warning, "warning");
        return;
      }

      allListings = data.listings || [];
      currentCsv = data.csv_preview || "";
      currentDownloadUrl = data.download_url || "/api/download-csv";
      downloadCsvBtn.href = currentDownloadUrl;
      modalDownloadBtn.href = currentDownloadUrl;
      filterInput.value = "";
      sortSelect.value = "default";

      updateMetrics(data.stats || {});
      renderListings();

      onboardingSection.hidden = true;
      resultsSection.hidden = false;

      const s = data.stats || {};
      showStatus(
        `Extracted ${s.total} clean listings from ${s.source} using ${s.strategy}. ` +
          `(Skipped incomplete: ${s.skipped_incomplete}, Removed duplicates: ${s.duplicates})`,
        "success"
      );
    } catch (err) {
      showStatus(`Network error while contacting the backend: ${err.message}`, "error");
    } finally {
      setLoading(false);
    }
  }

  function buildCsvPreview(rows) {
    const headers = ["Title", "Price_Display", "Price_Numeric", "Location", "Link"];
    const escapeCell = (val) => {
      const str = String(val ?? "");
      if (/[",\r\n]/.test(str)) {
        return `"${str.replace(/"/g, '""')}"`;
      }
      return str;
    };
    const lines = [headers.join(",")];
    for (const row of rows) {
      lines.push(headers.map((key) => escapeCell(row[key])).join(","));
    }
    return lines.join("\n");
  }

  function handleDownloadClick(event) {
    const rows = getFilteredAndSortedListings();
    if (!rows.length) {
      event.preventDefault();
      showStatus("No listings available to download. Clear your filter or fetch listings first.", "warning");
      return;
    }

    const isFilteredOrSorted =
      filterInput.value.trim() !== "" || sortSelect.value !== "default";

    if (isFilteredOrSorted) {
      // Native form POST returns Content-Disposition: attachment without navigating away
      event.preventDefault();
      const exportForm = document.getElementById("csv-export-form");
      const exportInput = document.getElementById("csv-export-input");
      exportInput.value = JSON.stringify(rows);
      exportForm.submit();
      showStatus(`Downloading filtered properties.csv (${rows.length} rows)…`, "success");
      return;
    }

    // Unfiltered: allow the native <a href="/api/download-csv/..." download="properties.csv">
    showStatus(`Downloading properties.csv (${rows.length} rows)…`, "success");
  }

  async function copyTextSafely(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return;
      } catch {
        // Fall through to execCommand fallback below
      }
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    if (!ok) {
      throw new Error("Clipboard unavailable");
    }
  }

  // Event listeners
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    runScrape({ useSample: false });
  });

  sampleBtn.addEventListener("click", () => {
    urlInput.value = `${window.location.origin}/sample`;
    runScrape({ useSample: true });
  });

  advancedToggle.addEventListener("click", () => {
    const expanded = advancedToggle.getAttribute("aria-expanded") === "true";
    advancedToggle.setAttribute("aria-expanded", String(!expanded));
    advancedDrawer.hidden = expanded;
  });

  modeRadios.forEach((radio) => {
    radio.addEventListener("change", () => {
      selectorsGrid.classList.toggle("is-disabled", getSelectedMode() !== "custom");
    });
  });

  filterInput.addEventListener("input", renderListings);
  sortSelect.addEventListener("change", renderListings);

  viewTableBtn.addEventListener("click", () => {
    currentView = "table";
    viewTableBtn.classList.add("is-active");
    viewCardsBtn.classList.remove("is-active");
    renderListings();
  });

  viewCardsBtn.addEventListener("click", () => {
    currentView = "cards";
    viewCardsBtn.classList.add("is-active");
    viewTableBtn.classList.remove("is-active");
    renderListings();
  });

  previewCsvBtn.addEventListener("click", () => {
    const rows = getFilteredAndSortedListings();
    currentCsv = rows.length ? buildCsvPreview(rows) : "";
    csvPreviewCode.textContent = currentCsv || "(No matching rows)";
    csvModal.hidden = false;
  });

  closeModalBtn.addEventListener("click", () => {
    csvModal.hidden = true;
  });

  csvModal.addEventListener("click", (event) => {
    if (event.target === csvModal) {
      csvModal.hidden = true;
    }
  });

  copyCsvBtn.addEventListener("click", async () => {
    try {
      await copyTextSafely(currentCsv);
      copyCsvBtn.textContent = "Copied!";
      setTimeout(() => {
        copyCsvBtn.textContent = "Copy CSV";
      }, 1500);
    } catch {
      copyCsvBtn.textContent = "Copy failed";
    }
  });

  downloadCsvBtn.addEventListener("click", handleDownloadClick);
  modalDownloadBtn.addEventListener("click", handleDownloadClick);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !csvModal.hidden) {
      csvModal.hidden = true;
    }
  });
})();
