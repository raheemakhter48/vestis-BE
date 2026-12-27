(() => {
  function mount() {
    const root = document.querySelector("[data-vestis-embed]");
    if (!root || root.dataset.mounted) return;
    if (document.querySelector('script[data-product][src$="/widget.js"][data-store]')) return;
    const { store, product, variant } = root.dataset;
    const main = document.querySelector("main") || document.body;
    const form = [...main.querySelectorAll('form[action*="/cart/add"]')]
      .find(f => f.getClientRects().length && f.querySelector('[name="id"]'));
    const dialog = root.querySelector("dialog");
    const frame = root.querySelector("iframe");
    const button = root.querySelector("button");
    if (form) form.after(root);
    else root.style.cssText = "position:fixed;bottom:16px;right:16px;z-index:1000;padding:0 12px;background:white;color:black";
    button.addEventListener("click", () => {
      const params = new URLSearchParams({ product });
      const selected = form?.elements.namedItem("id")?.value ||
        new URL(location.href).searchParams.get("variant") || variant;
      if (/^\d+$/.test(selected)) params.set("variantId", selected);
      frame.src = "https://vestis-lime.vercel.app/embed/" + encodeURIComponent(store) + "?" + params;
      dialog.showModal();
    });
    dialog.querySelector("button").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => frame.removeAttribute("src"));
    root.dataset.mounted = "true";
    root.hidden = false;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
  document.addEventListener("shopify:section:load", mount);
})();
