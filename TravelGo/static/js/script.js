/**
 * TravelGo - Client-Side Interactions
 * Team: Pathbreakers
 */

document.addEventListener("DOMContentLoaded", () => {
  // --------------------------------------------------------------------------
  // 1. Homepage Tabbed Search Widget
  // --------------------------------------------------------------------------
  const tabButtons = document.querySelectorAll(".search-tab-btn");
  const tabPanels = document.querySelectorAll(".search-tab-panel");
  if (tabButtons.length > 0) {
    tabButtons.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        tabButtons.forEach((b) => b.classList.toggle("active", b === btn));
        tabPanels.forEach((panel) => {
          panel.classList.toggle("d-none", panel.dataset.panel !== target);
        });
      });
    });
  }

  // --------------------------------------------------------------------------
  // 2. Swap Source & Destination Button
  // --------------------------------------------------------------------------
  document.querySelectorAll("[data-swap-from]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const fromInput = document.getElementById(btn.dataset.swapFrom);
      const toInput = document.getElementById(btn.dataset.swapTo);
      if (fromInput && toInput) {
        const tmp = fromInput.value;
        fromInput.value = toInput.value;
        toInput.value = tmp;
      }
    });
  });

  // --------------------------------------------------------------------------
  // 3. Password Show / Hide Toggle
  // --------------------------------------------------------------------------
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.dataset.togglePassword);
      if (!input) return;
      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      btn.innerHTML = isPassword
        ? '<i class="bi bi-eye-slash"></i>'
        : '<i class="bi bi-eye"></i>';
    });
  });

  // --------------------------------------------------------------------------
  // 4. Interactive Bus Seat Selection (works on both Buses page & Checkout)
  // --------------------------------------------------------------------------
  document.querySelectorAll("[data-seat-map]").forEach((mapContainer) => {
    const unitPrice = parseFloat(mapContainer.dataset.unitPrice || "0");
    const maxSeats = parseInt(mapContainer.dataset.maxSeats || "6", 10);
    const hiddenInput = document.getElementById(mapContainer.dataset.targetInput || "");
    const countInput = document.getElementById(mapContainer.dataset.countInput || "");
    const labelEl = document.getElementById(mapContainer.dataset.labelId || "");
    const fareEl = document.getElementById(mapContainer.dataset.fareId || "");
    const continueBtn = document.getElementById(mapContainer.dataset.continueBtn || "");
    const taxRate = 0.05;

    const getSelectedSeats = () =>
      Array.from(mapContainer.querySelectorAll(".seat-btn.selected")).map(
        (b) => b.dataset.seat
      );

    const formatINR = (num) =>
      "₹" + Number(num).toLocaleString("en-IN", { maximumFractionDigits: 2 });

    const syncUI = () => {
      const selected = getSelectedSeats();
      if (hiddenInput) hiddenInput.value = selected.join(",");
      if (countInput && selected.length > 0) countInput.value = selected.length;
      if (labelEl) {
        labelEl.textContent = selected.length ? selected.join(", ") : "None selected";
      }
      if (fareEl) {
        const subtotal = selected.length * unitPrice;
        fareEl.textContent = formatINR(subtotal);
      }

      // Optional live breakdown on checkout page
      const summaryQty = document.getElementById("summary-qty");
      const summarySub = document.getElementById("summary-subtotal");
      const summaryTax = document.getElementById("summary-taxes");
      const summaryTotal = document.getElementById("summary-total");
      if (summaryQty && summarySub && summaryTax && summaryTotal) {
        const qty = selected.length;
        const sub = qty * unitPrice;
        const tax = Math.round(sub * taxRate * 100) / 100;
        const total = Math.round((sub + tax) * 100) / 100;
        summaryQty.textContent = qty;
        summarySub.textContent = formatINR(sub);
        summaryTax.textContent = formatINR(tax);
        summaryTotal.textContent = formatINR(total);
      }

      if (continueBtn) {
        continueBtn.disabled = selected.length === 0;
      }
    };

    mapContainer.querySelectorAll(".seat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.disabled) return;
        if (!btn.classList.contains("selected")) {
          if (getSelectedSeats().length >= maxSeats) {
            alert(`You can select up to ${maxSeats} seats per demo booking.`);
            return;
          }
          btn.classList.add("selected");
        } else {
          btn.classList.remove("selected");
        }
        syncUI();
      });
    });

    syncUI();
  });

  // --------------------------------------------------------------------------
  // 5. Dynamic Checkout Fare Recalculation (Flight, Train, Hotel)
  // --------------------------------------------------------------------------
  const checkoutForm = document.getElementById("checkout-form");
  if (checkoutForm && checkoutForm.dataset.category !== "bus") {
    const category = checkoutForm.dataset.category;
    const basePrice = parseFloat(checkoutForm.dataset.basePrice || "0");
    const nights = parseInt(checkoutForm.dataset.nights || "1", 10);
    const paxInput = document.getElementById("pax-count-input");
    const roomsInput = document.getElementById("rooms-count-input");
    const cabinSelect = document.getElementById("cabin-class-select");
    const trainSelect = document.getElementById("train-class-select");

    const unitEl = document.getElementById("summary-unit-price");
    const qtyEl = document.getElementById("summary-qty");
    const subEl = document.getElementById("summary-subtotal");
    const taxEl = document.getElementById("summary-taxes");
    const totalEl = document.getElementById("summary-total");

    const formatINR = (num) =>
      "₹" + Number(num).toLocaleString("en-IN", { maximumFractionDigits: 2 });

    const recalc = () => {
      let unit = basePrice;
      let multiplier = 1;

      if (category === "flight") {
        const factors = { Economy: 1.0, "Premium Economy": 1.35, Business: 2.1 };
        const cabin = cabinSelect ? cabinSelect.value : "Economy";
        unit = Math.round(basePrice * (factors[cabin] || 1.0));
        multiplier = Math.max(1, parseInt(paxInput?.value || "1", 10));
      } else if (category === "train") {
        if (trainSelect) {
          const opt = trainSelect.options[trainSelect.selectedIndex];
          if (opt && opt.dataset.price) unit = parseFloat(opt.dataset.price);
        }
        multiplier = Math.max(1, parseInt(paxInput?.value || "1", 10));
      } else if (category === "hotel") {
        const rooms = Math.max(1, parseInt(roomsInput?.value || "1", 10));
        multiplier = rooms * Math.max(1, nights);
      }

      const sub = unit * multiplier;
      const tax = Math.round(sub * 0.05 * 100) / 100;
      const total = Math.round((sub + tax) * 100) / 100;

      if (unitEl) unitEl.textContent = formatINR(unit);
      if (qtyEl) {
        qtyEl.textContent =
          category === "hotel"
            ? `${roomsInput?.value || 1} room(s) × ${nights} night(s)`
            : `${multiplier}`;
      }
      if (subEl) subEl.textContent = formatINR(sub);
      if (taxEl) taxEl.textContent = formatINR(tax);
      if (totalEl) totalEl.textContent = formatINR(total);
    };

    [paxInput, roomsInput, cabinSelect, trainSelect].forEach((el) => {
      if (el) el.addEventListener("change", recalc);
    });
  }

  // --------------------------------------------------------------------------
  // 6. Registration Confirm Password Live Check
  // --------------------------------------------------------------------------
  const regForm = document.getElementById("register-form");
  if (regForm) {
    const pw = document.getElementById("reg-password");
    const cpw = document.getElementById("reg-confirm-password");
    const msg = document.getElementById("pw-match-feedback");
    const checkMatch = () => {
      if (!cpw.value) {
        msg.textContent = "";
        cpw.classList.remove("is-valid", "is-invalid");
        return;
      }
      if (pw.value === cpw.value) {
        msg.textContent = "Passwords match.";
        msg.className = "form-text text-success";
        cpw.classList.add("is-valid");
        cpw.classList.remove("is-invalid");
      } else {
        msg.textContent = "Passwords do not match yet.";
        msg.className = "form-text text-danger";
        cpw.classList.add("is-invalid");
        cpw.classList.remove("is-valid");
      }
    };
    pw?.addEventListener("input", checkMatch);
    cpw?.addEventListener("input", checkMatch);
  }
});
