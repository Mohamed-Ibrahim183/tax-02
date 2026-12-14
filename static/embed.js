/* TAX-02 embeddable widget: <script src="https://YOUR-HOST/embed.js" defer><\/script>
   Adds a floating button that opens the assistant in an iframe. No dependencies. */
(function () {
  var base = (document.currentScript && document.currentScript.src ? new URL(document.currentScript.src).origin : "");
  var open = false;
  var btn = document.createElement("button");
  btn.setAttribute("aria-label", "Yousr (يُسْر) — Taxes have become easier / الضرائب أصبحت أسهل");
  btn.textContent = "⚖";
  btn.style.cssText = "position:fixed;bottom:20px;inset-inline-end:20px;width:58px;height:58px;border-radius:50%;border:0;background:#0b5d5e;color:#fff;font-size:26px;cursor:pointer;box-shadow:0 4px 16px rgba(0,0,0,.3);z-index:2147483646";
  var frame = document.createElement("iframe");
  frame.title = "Yousr (يُسْر)";
  frame.style.cssText = "position:fixed;bottom:90px;inset-inline-end:20px;width:min(420px,calc(100vw - 24px));height:min(680px,calc(100vh - 110px));border:1px solid #dfe6e8;border-radius:14px;background:#fff;box-shadow:0 8px 30px rgba(0,0,0,.25);z-index:2147483646;display:none";
  btn.onclick = function () {
    open = !open;
    if (open && !frame.src) frame.src = base + "/?embed=1";
    frame.style.display = open ? "block" : "none";
  };
  document.body.appendChild(frame);
  document.body.appendChild(btn);
})();
