// Keep the existing production worker, but never register it on preview surfaces.
(function () {
  const host = window.location.hostname.toLowerCase();
  const previewZone = /\.(lovable\.app|gpt-eng\.com|gptengineer\.run)$/.test(host);
  const blinkPreview = /(^|\.)blinkusercontent\.com$/.test(host);
  const previewLabel = /^(?:id-preview|preview)(?:-[a-z0-9]+)?--.+$/.test(host.split('.')[0]);
  const devProject = /^project--[a-f0-9-]+-dev\.(lovable\.app|gpt-eng\.com|gptengineer\.run)$/.test(host);
  const internal = /(^|\.)(lovableproject\.com|lovableproject-dev\.com|beta\.lovable\.dev)$/.test(host);
  const disabled = window.parent !== window || host === 'localhost' || host === '127.0.0.1' ||
    blinkPreview || (previewZone && previewLabel) || devProject || internal ||
    new URLSearchParams(window.location.search).get('sw') === 'off';
  window.fayoWorkerAllowed = !disabled;
  if (disabled && 'serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistrations().then(function (registrations) {
      registrations.forEach(function (registration) {
        const worker = registration.active || registration.waiting || registration.installing;
        const expected = new URL('./sw.js', window.location.href).href;
        if (worker && worker.scriptURL === expected) registration.unregister();
      });
    }).catch(function () {});
  }
})();