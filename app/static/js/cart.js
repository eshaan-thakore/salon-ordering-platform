async function refreshCartCount() {
  try {
    const res = await fetch("/cart/count");
    const data = await res.json();
    const el = document.getElementById("cart-count");
    if (el) el.textContent = data.count;
  } catch (_) {}
}

document.addEventListener("DOMContentLoaded", refreshCartCount);
