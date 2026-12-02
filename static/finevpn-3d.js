(() => {
  'use strict';
  const init = () => {
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const finePointer = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;

    if (finePointer && !reduced) {
      const selectors = '.card, .glass-card, .stat, .client-card, .config, .user-row, .server-card, .traffic-card, .usage-card, .summary, .hero, .panel';
      document.querySelectorAll(selectors).forEach((surface) => {
        surface.setAttribute('data-fine-tilt', '');
        let rect = null;
        surface.addEventListener('pointerenter', () => { rect = surface.getBoundingClientRect(); }, { passive: true });
        surface.addEventListener('pointermove', (event) => {
          rect = rect || surface.getBoundingClientRect();
          if (!rect.width || !rect.height) return;
          const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
          const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
          surface.style.setProperty('--fv-rx', `${((0.5 - y) * 3.1).toFixed(2)}deg`);
          surface.style.setProperty('--fv-ry', `${((x - 0.5) * 4.1).toFixed(2)}deg`);
        }, { passive: true });
        surface.addEventListener('pointerleave', () => {
          rect = null;
          surface.style.setProperty('--fv-rx', '0deg');
          surface.style.setProperty('--fv-ry', '0deg');
        }, { passive: true });
      });
    }

    document.querySelectorAll('button, .btn, .btn-add, .client-btn, .quick-import, .btn-save').forEach((control) => {
      control.addEventListener('pointerdown', () => control.classList.add('fine-pressed'), { passive: true });
      ['pointerup', 'pointercancel', 'pointerleave'].forEach((eventName) => {
        control.addEventListener(eventName, () => control.classList.remove('fine-pressed'), { passive: true });
      });
    });

    // The exact owner-provided image remains primary; use bundled SVG only as a fallback.
    document.querySelectorAll('img[src*="copilot-image-1793563203439"]').forEach((logo) => {
      logo.addEventListener('error', () => {
        if (logo.dataset.fineFallback) return;
        logo.dataset.fineFallback = '1';
        logo.src = '/static/finevpn-logo.svg';
      }, { once: true });
    });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
