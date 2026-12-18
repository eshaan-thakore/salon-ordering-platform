document.addEventListener("DOMContentLoaded", () => {
  const search = document.getElementById("search");
  if (!search) return;

  search.addEventListener("input", () => {
    const term = search.value.toLowerCase();
    document.querySelectorAll(".product-row").forEach(row => {
      const name = row.querySelector("td").textContent.toLowerCase();
      row.style.display = name.includes(term) ? "" : "none";
    });
  });
});
